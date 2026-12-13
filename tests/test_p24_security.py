"""P24 audit fixes: security regressions (startup guard, approvals scope, uploads, files, sessions)."""
from app.core.startup_checks import problems, seed_password_problem

STRONG = "x" * 48
HOOKS = {"TEAMS_CLIENT_STATE": "y" * 32, "BLOOM_WEBHOOK_SECRET": "z" * 32}


def test_sec_b1_seed_password_must_be_set_and_not_default_outside_demo():
    assert seed_password_problem("", demo_login=True)
    assert seed_password_problem("   ", demo_login=False)
    assert seed_password_problem("short", demo_login=True)
    assert seed_password_problem("JBElite!2026", demo_login=False)
    assert not seed_password_problem("JBElite!2026", demo_login=True)
    assert not seed_password_problem("a-real-long-password", demo_login=False)


def test_sec_b2_demo_login_does_not_switch_the_guard_off_on_hosted_envs():
    assert not problems(jwt_secret="", demo_login=True, env={}), "local demo stays unaffected"
    assert not problems(jwt_secret="", demo_login=True, env={"APP_ENV": "local"})
    assert problems(jwt_secret="", demo_login=True, env={"APP_ENV": "staging"}), "staging demo still needs a real JWT secret"
    assert not problems(jwt_secret=STRONG, demo_login=True, env={"APP_ENV": "staging", **HOOKS})
    prod = problems(jwt_secret=STRONG, demo_login=True, env={"APP_ENV": "production", **HOOKS})
    assert prod and "DEMO_LOGIN" in prod[0]


# --- approvals scope (SEC-B-3, SEC-B-7, SEC-B-25); needs the live backend ---
import requests  # noqa: E402

from conftest import BASE, headers_for  # noqa: E402


def _expense_approval(h, company):
    r = requests.post(f"{BASE}/approvals", headers=h, json={"doc_type": "expense", "title": "P24 scope check",
                                                             "amount_minor": 2_500_000, "reason": "test", "company_id": company})
    assert r.status_code == 200, r.text
    return r.json()


def test_sec_b3_approver_outside_the_company_cannot_decide():
    th = _expense_approval(headers_for("rep.th@jbelite.demo"), "JBE-TH")
    assert th["steps"][0]["role"] == "sales_manager"
    ph_mgr = headers_for("salesmgr@jbelite.demo")  # sales manager scoped to JBE-PH only
    r = requests.post(f"{BASE}/approvals/{th['id']}/decide", headers=ph_mgr, json={"approve": True})
    assert r.status_code == 404, r.text


def test_sec_b7_uninvolved_staff_cannot_read_an_approval():
    a = _expense_approval(headers_for("rep.ph@jbelite.demo"), "JBE-PH")
    assert requests.get(f"{BASE}/approvals/{a['id']}", headers=headers_for("qa@jbelite.demo")).status_code == 404
    assert requests.get(f"{BASE}/approvals/{a['id']}", headers=headers_for("rep.ph@jbelite.demo")).status_code == 200
    assert requests.get(f"{BASE}/approvals/{a['id']}", headers=headers_for("salesmgr@jbelite.demo")).status_code == 200


def test_sec_b25_request_for_another_company_refused():
    r = requests.post(f"{BASE}/approvals", headers=headers_for("qa@jbelite.demo"),
                      json={"doc_type": "expense", "title": "x", "amount_minor": 100, "company_id": "JBE-TH"})
    assert r.status_code == 403


# --- files (SEC-B-4, SEC-B-6, SEC-B-18) ---
def test_sec_b4_uploads_never_serve_as_html():
    from app.core.files import serve_headers
    media, hdr = serve_headers('x"; evil=1.html', "text/html")
    assert media == "application/octet-stream" and hdr["Content-Disposition"].startswith("attachment;")
    assert '"' not in hdr["Content-Disposition"] and "sandbox" in hdr["Content-Security-Policy"]
    media, hdr = serve_headers("r.png", "image/png")
    assert media == "image/png" and hdr["Content-Disposition"].startswith("inline;")


def test_sec_b6_colleague_cannot_open_someone_elses_receipt():
    from test_expenses import scan
    r = scan("qa", "P24 private receipt")
    fid = (r.get("file") or r.get("receipt", {}).get("file") or {}).get("id")
    assert fid, r
    assert requests.get(f"{BASE}/files/{fid}", headers=headers_for("qa@jbelite.demo")).status_code == 200
    assert requests.get(f"{BASE}/files/{fid}", headers=headers_for("rep.ph@jbelite.demo")).status_code == 403
    assert requests.get(f"{BASE}/files/{fid}", headers=headers_for("finance@jbelite.demo")).status_code == 200


def test_sec_b5_staff_cannot_queue_forged_ai_reviews():
    r = requests.post(f"{BASE}/ai/decide", headers=headers_for("qa@jbelite.demo"),
                      json={"action": "collection_reminder", "confidence": 0.1, "proposed": {"to": "x@example.com"}})
    assert r.status_code == 403


def test_sec_c2_logout_ends_the_session_on_the_server():
    from conftest import login
    tok = login("qa@jbelite.demo")["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert requests.get(f"{BASE}/auth/me", headers=h).status_code == 200
    assert requests.post(f"{BASE}/auth/logout", headers=h).status_code == 200
    assert requests.get(f"{BASE}/auth/me", headers=h).status_code == 401, "a copied token stops working after sign-out"


def test_sec_b10_urls_take_only_the_short_media_token():
    from conftest import login
    access = login("qa@jbelite.demo")["access_token"]
    h = {"Authorization": f"Bearer {access}"}
    assert requests.get(f"{BASE}/export/approvals", params={"token": access}).status_code == 401
    media = requests.post(f"{BASE}/auth/media-token", headers=h).json()["token"]
    # the media token opens the file paths only by GET, and never the API through the header
    assert requests.get(f"{BASE}/activity/avatars/usr_qa", params={"token": media}).status_code in (200, 404)
    assert requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {media}"}).status_code == 401
    assert requests.get(f"{BASE}/auth/me", params={"token": media}).status_code == 401
    # signing out the device ends its media token too
    requests.post(f"{BASE}/auth/logout", headers=h)
    assert requests.get(f"{BASE}/activity/avatars/usr_qa", params={"token": media}).status_code == 401
