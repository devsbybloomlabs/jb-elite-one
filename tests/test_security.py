"""PLT-08 security checks: route inventory, headers, lockout, uploads, token kinds, IDOR spot checks, startup guard.

The route inventory runs in-process (imports create_app, never starts it); the rest runs against the live backend.
"""

import io
import uuid

import pytest
import requests
from fastapi.routing import APIRoute

from conftest import BASE, headers_for
from p1_helpers import h, ok

P = f"{BASE}/portal"

# Routes that answer without a signed-in user, and why. Anything else under /api must depend on
# current_user / require(...) (staff) or portal_user (customer portal). Add here only with a reason.
PUBLIC_ROUTES = {
    ("GET", "/api/health"): "load balancer probe; returns status and release label only",
    ("POST", "/api/auth/login"): "sign-in (lockout after 5 failures)",
    ("POST", "/api/auth/mfa/verify"): "second step; needs the short-lived mfa_pending token",
    ("GET", "/api/auth/demo-users"): "empty unless DEMO_LOGIN=true",
    ("POST", "/api/auth/demo-login"): "404s unless DEMO_LOGIN=true",
    ("GET", "/api/meta/branding"): "logo and colours for the sign-in page",
    ("POST", "/api/support/teams/webhook"): "Microsoft Graph; proven by clientState (TEAMS_CLIENT_STATE)",
    ("POST", "/api/marketing/bloom/webhook"): "Bloom; HMAC-SHA256 signature (BLOOM_WEBHOOK_SECRET)",
    ("POST", "/api/portal/request-access"): "customer asks for portal access; staff approve",
    ("POST", "/api/portal/invite/check"): "checks a single-use invite token",
    ("POST", "/api/portal/set-password"): "needs a single-use invite token",
    ("POST", "/api/portal/login"): "customer sign-in",
    ("GET", "/api/portal/demo-users"): "empty unless DEMO_LOGIN=true",
    ("POST", "/api/portal/demo-login"): "404s unless DEMO_LOGIN=true",
    ("POST", "/api/public/inquiry"): "website contact form; rate limited per IP and email",
    ("POST", "/api/auth/forgot"): "P24 forgot password; same answer for any address, 3 links an hour per account",
    ("POST", "/api/auth/reset"): "P24 needs a single-use, one-hour reset token",
    ("POST", "/api/portal/forgot"): "P24 portal forgot password; same answer for any address, 3 links an hour",
    ("GET", "/api/auth/microsoft/config"): "P26D whether the login page shows Sign in with Microsoft; a boolean only",
    ("GET", "/api/auth/microsoft/start"): "P26D redirects to Microsoft with a single-use state, nonce and PKCE challenge; 404 unless switched on",
    ("GET", "/api/auth/microsoft/mock-authorize"): "P26D stand-in Microsoft page; 404 unless mock mode on a DEMO_LOGIN server",
    ("GET", "/api/auth/microsoft/callback"): "P26D Microsoft's redirect; needs a live single-use state, id token checked against the tenant keys",
    ("POST", "/api/auth/microsoft/exchange"): "P26D trades a single-use two-minute code for the normal sign-in (MFA, lockout apply)",
    ("POST", "/api/auth/microsoft/teams"): "P26D Teams SSO token checked against the tenant keys; the person must be linked",
    ("POST", "/api/m365/teams/bot/messages"): "P26D Bot Framework; signed JWT verified in graph mode, unsigned only on a DEMO_LOGIN mock server",
    ("POST", "/api/mcp"): "P26C MCP server; checks a hashed personal access token itself (401 without one), then runs as its owner",
    ("GET", "/api/mcp"): "P26C answers 405 (no server-to-client stream); nothing served",
    ("POST", "/api/connect/webhook"): "P26B Bloom Connect; v1 HMAC-SHA256 signature over timestamp and body, 5-minute window",
}


def _calls(dep):
    yield dep.call
    for sub in dep.dependencies:
        yield from _calls(sub)


def test_plt08_every_api_route_is_authenticated_or_allow_listed():
    from app.main import create_app
    from app.core import auth as deps

    auth = {deps.current_user_allow_setup, deps.portal_user}  # current_user and require(...) both resolve to the first
    open_routes = set()
    seen = set()
    for r in create_app().routes:
        if not isinstance(r, APIRoute):
            continue
        assert r.path.startswith("/api/"), f"route outside /api: {r.path}"
        for m in r.methods:
            seen.add((m, r.path))
            if not any(c in auth for c in _calls(r.dependant)):
                open_routes.add((m, r.path))
    unexpected = open_routes - set(PUBLIC_ROUTES)
    assert not unexpected, f"routes without an auth dependency: {sorted(unexpected)}"
    stale = set(PUBLIC_ROUTES) - seen
    assert not stale, f"allow-list names routes that no longer exist: {sorted(stale)}"
    assert len(seen) > 400  # the inventory really walked the app


def test_plt08_security_headers_on_success_and_error():
    for r in (requests.get(f"{BASE}/health", timeout=10), requests.get(f"{BASE}/auth/me", timeout=10)):
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert r.headers["X-Frame-Options"] == "DENY"
        assert "max-age=" in r.headers["Strict-Transport-Security"]
        assert r.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert r.headers["Cache-Control"] == "no-store"
    # bearer tokens only: CORS never allows credentials
    pre = requests.options(f"{BASE}/auth/me", timeout=10, headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert pre.headers.get("Access-Control-Allow-Credentials") != "true"


def test_plt08_login_lockout_after_five_failures():
    email = f"lockout-{uuid.uuid4().hex[:8]}@jbelite.demo"
    temp = ok(requests.post(f"{BASE}/admin/users", headers=h("admin"),
                            json={"email": email, "name": "Lockout Test"}))["temporary_password"]
    uid = None
    try:
        for _ in range(5):
            assert requests.post(f"{BASE}/auth/login", json={"email": email, "password": "wrong"}, timeout=10
                                 ).status_code == 401
        r = requests.post(f"{BASE}/auth/login", json={"email": email, "password": temp}, timeout=10)
        assert r.status_code == 429, "the right password must not work while the account is locked"
        # unknown emails lock the same way, so lockout does not reveal which accounts exist
        ghost = f"ghost-{uuid.uuid4().hex[:8]}@jbelite.demo"
        codes = [requests.post(f"{BASE}/auth/login", json={"email": ghost, "password": "x"}, timeout=10).status_code
                 for _ in range(6)]
        assert codes == [401] * 5 + [429]
    finally:
        users = requests.get(f"{BASE}/admin/users", headers=h("admin"), params={"q": email}, timeout=10).json()
        for u in users.get("items", users if isinstance(users, list) else []):
            if u.get("email") == email:
                uid = u["id"]
        if uid:
            requests.patch(f"{BASE}/admin/users/{uid}", headers=h("admin"), json={"active": False, "reason": "test"})


def _upload(name: str, data: bytes, ctype: str):
    return requests.post(f"{BASE}/expenses/receipts", headers=h("qa"), files={"file": (name, data, ctype)}, timeout=60)


def test_plt08_upload_type_and_size_refused():
    assert _upload("tool.exe", b"MZ\x90\x00" + b"\x00" * 64, "application/x-msdownload").status_code == 415
    assert _upload("page.html", b"<script>alert(1)</script>", "text/html").status_code == 415
    # a renamed file can't pass as a photo
    assert _upload("photo.png", b"<?php echo 1; ?>" * 10, "image/png").status_code == 415
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (16 * 1024 * 1024)
    assert _upload("huge.png", big, "image/png").status_code == 413


def _portal(role: str = "purchasing") -> dict:
    r = ok(requests.post(f"{P}/demo-login", json={"email": f"portal.{role}@cus-0003.example"}))
    return {"Authorization": f"Bearer {r['access_token']}"}


def test_plt08_staff_and_portal_tokens_do_not_cross():
    staff, portal = h("salesmgr"), _portal()
    assert requests.get(f"{P}/me", headers=staff, timeout=10).status_code == 401
    assert requests.get(f"{P}/orders", headers=staff, timeout=10).status_code == 401
    assert requests.get(f"{BASE}/auth/me", headers=portal, timeout=10).status_code == 401
    assert requests.get(f"{BASE}/customers", headers=portal, timeout=10).status_code == 401
    assert requests.get(f"{BASE}/notifications/unread-count", headers=portal, timeout=10).status_code == 401
    # a forged token signed with another key is refused
    forged = {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c3JfYWRtaW4iLCJ0eXAiOiJhY2Nlc3MifQ.x"}
    assert requests.get(f"{BASE}/auth/me", headers=forged, timeout=10).status_code == 401
    # alg=none is refused
    none_tok = {"Authorization": "Bearer eyJhbGciOiJub25lIn0.eyJzdWIiOiJ1c3JfYWRtaW4iLCJ0eXAiOiJhY2Nlc3MifQ."}
    assert requests.get(f"{BASE}/auth/me", headers=none_tok, timeout=10).status_code == 401


def test_plt08_idor_rep_cannot_read_another_reps_visit():
    visits = ok(requests.get(f"{BASE}/field/visits", headers=h("salesmgr"), params={"limit": 500}))["items"]
    me = ok(requests.get(f"{BASE}/auth/me", headers=h("rep.ph")))["user"]["id"]
    other = next((v for v in visits if v["rep"]["id"] != me), None)
    if not other:
        pytest.skip("no visit by another rep in the dev DB")
    assert requests.get(f"{BASE}/field/visits/{other['id']}", headers=h("rep.ph")).status_code == 404
    mine = ok(requests.get(f"{BASE}/field/visits", headers=h("rep.ph"), params={"limit": 500}))["items"]
    assert all(v["rep"]["id"] == me for v in mine)


def test_plt08_idor_engineer_cannot_read_another_engineers_work_order():
    wos = ok(requests.get(f"{BASE}/service/work-orders", headers=h("service"), params={"limit": 1000}))["items"]
    me = ok(requests.get(f"{BASE}/auth/me", headers=h("fse.ph")))["user"]["id"]
    other = next((w for w in wos if (w.get("engineer") or {}).get("id") not in (None, me)), None)
    if not other:
        pytest.skip("no work order for another engineer in the dev DB")
    assert requests.get(f"{BASE}/service/work-orders/{other['id']}", headers=h("fse.ph")).status_code in (403, 404)
    mine = ok(requests.get(f"{BASE}/service/work-orders", headers=h("fse.ph"), params={"limit": 1000}))["items"]
    assert all((w.get("engineer") or {}).get("id") == me for w in mine)


def test_plt08_idor_portal_user_cannot_read_another_customers_order():
    orders = ok(requests.get(f"{BASE}/logistics/orders", headers=h("admin"), params={"limit": 1000}))["items"]
    other = next((o for o in orders if o.get("customer_code") not in (None, "CUS-0003")), None)
    assert other, "expected seeded orders for other customers"
    portal = _portal()
    assert requests.get(f"{P}/orders/{other['id']}", headers=portal).status_code == 404
    listed = ok(requests.get(f"{P}/orders", headers=portal))["items"]
    assert other["id"] not in {o["id"] for o in listed}


def test_plt08_startup_guard_refuses_weak_jwt_secret_outside_demo():
    from app.core.startup_checks import problems

    weak = ["", "dev-insecure-change-me", "short-secret"]
    for s in weak:
        assert problems(jwt_secret=s, demo_login=False, env={}), f"weak secret {s!r} must block start"
        assert not problems(jwt_secret=s, demo_login=True, env={}), "local demo/dev stays unaffected"
    strong = "x" * 48
    hooks = {"TEAMS_CLIENT_STATE": "y" * 32, "BLOOM_WEBHOOK_SECRET": "z" * 32, "CORS_ORIGINS": "https://app.example.com"}
    assert not problems(jwt_secret=strong, demo_login=False, env=hooks)
    # no integration may run on the public dev webhook secrets, live or mock
    assert problems(jwt_secret=strong, demo_login=False, env={"M365_MODE": "graph"})
    assert not problems(jwt_secret=strong, demo_login=False, env={"M365_MODE": "graph", **hooks})
    assert problems(jwt_secret=strong, demo_login=False, env={"BLOOM_MODE": "live"})
    assert not problems(jwt_secret=strong, demo_login=False, env={"BLOOM_MODE": "live", **hooks})
