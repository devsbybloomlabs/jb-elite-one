"""P24 audit fixes: security regressions (startup guard, approvals scope, uploads, files, sessions)."""
from app.core.startup_checks import problems, seed_password_problem

STRONG = "x" * 48
HOOKS = {"TEAMS_CLIENT_STATE": "y" * 32, "BLOOM_WEBHOOK_SECRET": "z" * 32, "CORS_ORIGINS": "https://app.example.com"}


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
    # P28 (FLOW4-1): no sales manager covers JBE-TH, so that tier is skipped (or kept as no_holder) rather than left to
    # a person from another company; whoever holds the first step, the PH-scoped sales manager is never it
    assert th["steps"][0]["role"] != "sales_manager" or th["steps"][0].get("no_holder")
    ph_mgr = headers_for("salesmgr@jbelite.demo")  # sales manager scoped to JBE-PH only
    r = requests.post(f"{BASE}/approvals/{th['id']}/decide", headers=ph_mgr, json={"approve": True})
    assert r.status_code == 404, r.text
    # the CEO fallback never lets the requester decide their own request
    own = requests.post(f"{BASE}/approvals/{th['id']}/decide", headers=headers_for("rep.th@jbelite.demo"), json={"approve": True})
    assert own.status_code in (403, 404), own.text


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


def test_sec_b11_mfa_cannot_be_swapped_and_codes_work_once():
    from conftest import login, totp
    h = {"Authorization": f"Bearer {login('qa@jbelite.demo')['access_token']}"}
    setup = requests.post(f"{BASE}/auth/mfa/setup", headers=h).json()
    assert requests.post(f"{BASE}/auth/mfa/enable", headers=h, json={"code": totp(setup["secret"])}).status_code == 200
    try:
        assert requests.post(f"{BASE}/auth/mfa/setup", headers=h).status_code == 409, "a session alone can't re-enrol"
        code = totp(setup["secret"])
        first = requests.post(f"{BASE}/auth/mfa/verify", json={"mfa_token": login("qa@jbelite.demo")["mfa_token"], "code": code})
        assert first.status_code == 200
        again = requests.post(f"{BASE}/auth/mfa/verify", json={"mfa_token": login("qa@jbelite.demo")["mfa_token"], "code": code})
        assert again.status_code == 401, "a used code is refused"
        h = {"Authorization": f"Bearer {first.json()['access_token']}"}
    finally:
        assert requests.post(f"{BASE}/auth/mfa/disable", headers=h, json={"code": totp(setup["secret"])}).status_code == 200


def test_sec_b13_ip_throttle_and_one_client_ip_helper():
    from starlette.requests import Request
    from app.core.auth import _ip_counted, client_ip
    req = Request({"type": "http", "headers": [(b"x-forwarded-for", b"1.2.3.4, 10.0.0.9")], "client": ("127.0.0.1", 1)})
    assert client_ip(req) == "10.0.0.9", "the right-most entry is the one the proxy added"
    assert _ip_counted("203.0.113.9")


def test_sec_b15_temporary_passwords_expire_and_clear_on_change():
    from datetime import timedelta
    from app.core.ids import now
    from app.modules.auth.router import _temp_password_expired
    assert not _temp_password_expired({"must_change_password": True, "temp_password_at": now()})
    assert _temp_password_expired({"must_change_password": True, "temp_password_at": now() - timedelta(hours=73)})
    assert not _temp_password_expired({"temp_password_at": now() - timedelta(days=30)}), "changed already"


def test_sec_b16_only_super_admins_grant_super_admin_or_full_access(run):
    import pytest
    from fastapi import HTTPException
    from app.modules.admin.users import _guard_grant, _guard_perms
    editor, root = {"role_ids": ["ceo"]}, {"role_ids": ["super_admin"]}
    with pytest.raises(HTTPException):
        run(_guard_grant(editor, ["staff", "super_admin"], ["staff"]))
    run(_guard_grant(editor, ["staff", "super_admin"], ["super_admin"]))  # already had it: keeping it is fine
    run(_guard_grant(root, ["super_admin"], []))
    with pytest.raises(HTTPException):
        _guard_perms(editor, {"*": ["*"]})
    with pytest.raises(HTTPException):
        _guard_perms(editor, {"admin": ["*"]})
    _guard_perms(editor, {"sales": ["view", "edit"]})


def test_sec_b9_web_push_only_to_browser_push_services():
    from app.modules.devices.router import push_endpoint_ok
    assert push_endpoint_ok("https://fcm.googleapis.com/fcm/send/abc")
    assert push_endpoint_ok("https://wns2-par02p.notify.windows.com/w/?token=x")
    assert push_endpoint_ok("https://web.push.apple.com/QGx")
    for bad in ("https://internal-admin.local/x", "https://169.254.169.254/latest", "https://fcm.googleapis.com:8443/x",
                "http://fcm.googleapis.com/x", "https://evilgoogleapis.com/x"):
        assert not push_endpoint_ok(bad), bad


def test_sec_b19_hosted_start_refuses_wildcard_cors_and_warns_about_mfa_and_key():
    from app.core.startup_checks import hosted_warnings
    assert any("CORS_ORIGINS" in p for p in problems(jwt_secret=STRONG, demo_login=False, env={**HOOKS, "CORS_ORIGINS": "*"}))
    assert not problems(jwt_secret=STRONG, demo_login=False, env=HOOKS)
    w = hosted_warnings({})
    assert any("FIELD_ENCRYPTION_KEY" in x for x in w) and any("MFA_ENFORCE" in x for x in w)
    assert not hosted_warnings({"FIELD_ENCRYPTION_KEY": "k", "MFA_ENFORCE": "true"})


def test_sec_b17_admin_search_escapes_regex():
    r = requests.get(f"{BASE}/admin/users", headers=headers_for("admin@jbelite.demo"), params={"q": "(a+)+$"})
    assert r.status_code == 200
    r = requests.get(f"{BASE}/admin/audit", headers=headers_for("admin@jbelite.demo"), params={"action": "auth.["})
    assert r.status_code == 200


def test_sec_b23_companies_list_is_scoped():
    ids = {c["id"] for c in requests.get(f"{BASE}/meta/companies", headers=headers_for("rep.th@jbelite.demo")).json()["items"]}
    assert ids == {"JBE-TH"}
    assert len(requests.get(f"{BASE}/meta/companies", headers=headers_for("ceo@jbelite.demo")).json()["items"]) > 1


def test_sec_b22_teams_webhook_rejects_malformed_bodies():
    assert requests.post(f"{BASE}/support/teams/webhook", json=["x"]).status_code == 400
    assert requests.post(f"{BASE}/support/teams/webhook", json={"value": "x"}).status_code == 400
    r = requests.post(f"{BASE}/support/teams/webhook", json={"value": [1, {"clientState": 5}]})
    assert r.status_code in (200, 202)


def test_sec_c5_inquiry_ack_carries_no_caller_text():
    import inspect
    from app.modules.public import router as public
    src = inspect.getsource(public.inquiry)
    assert "Hello {d['name']}" not in src and "max_total" in inspect.getsource(public._over_limit)


def test_sec_b24_admin_urls_must_be_public():
    import asyncio
    from app.core.netguard import public_url
    assert not asyncio.run(public_url("http://localhost:8001/api/health"))
    assert not asyncio.run(public_url("http://169.254.169.254/latest/meta-data"))
    assert not asyncio.run(public_url("file:///etc/passwd"))


# --- flows (P24 phase E) ---
def test_flow2_lost_quote_withdraws_its_pending_discount_approval():
    rep, mgr = headers_for("rep.ph@jbelite.demo"), headers_for("salesmgr@jbelite.demo")
    q = requests.post(f"{BASE}/quotations", headers=rep, json={"customer_code": "CUS-0003",
                                                               "lines": [{"sku": "SPR-BELT-TH", "qty": 1, "discount_pct": 4}]}).json()
    q = requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=rep).json()
    assert q["status"] == "pending_approval"
    assert [a for a in requests.get(f"{BASE}/approvals/inbox", headers=mgr).json()["items"] if a["doc_id"] == q["id"]]
    assert requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=rep, json={"reason": "Customer went elsewhere"}).status_code == 200
    assert not [a for a in requests.get(f"{BASE}/approvals/inbox", headers=mgr).json()["items"] if a["doc_id"] == q["id"]]


def test_flow3_purchase_request_says_who_can_decide():
    buyer, purmgr, ceo = (headers_for(e) for e in ("buyer@jbelite.demo", "purchasing@jbelite.demo", "ceo@jbelite.demo"))
    sku = "SPR-BELT-TH"
    pr = requests.post(f"{BASE}/purchasing/requests", headers=buyer, json={"company_id": "JBE-PH", "lines": [{"sku": sku, "qty": 1}]})
    assert pr.status_code == 200, pr.text
    rid = pr.json()["id"]
    got = {who: requests.get(f"{BASE}/purchasing/requests/{rid}", headers=h).json() for who, h in (("mgr", purmgr), ("ceo", ceo))}
    if got["mgr"]["status"] == "submitted":
        assert got["mgr"]["can_decide"] is True
        assert got["ceo"]["can_decide"] is False, "the step needs a purchasing manager"


def test_flow5_home_marks_tasks_a_tick_cannot_finish():
    from datetime import datetime, timedelta, timezone
    rep = headers_for("rep.ph@jbelite.demo")
    due = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    t = requests.post(f"{BASE}/comms/tasks", headers=rep, json={"title": "P24 tick check", "due_at": due,
                                                                "requirements": ["Check the socket"], "needs_photo": True}).json()
    rows = requests.get(f"{BASE}/activity/home", headers=rep).json()["itinerary"]
    row = next((r for r in rows if r["id"] == t["id"]), None)
    if row:  # due today in the company's timezone
        assert row["needs_more"] is True and row["link"] == f"/comms/tasks?task={t['id']}"


def test_flow6_submitted_claim_can_be_withdrawn_and_resubmitted():
    from test_expenses import new_claim, submit, tag
    c = new_claim("qa", f"P24 withdraw {tag()}", 15_000)
    submit("qa", c["id"])
    qa = headers_for("qa@jbelite.demo")
    r = requests.post(f"{BASE}/expenses/claims/{c['id']}/withdraw", headers=qa)
    assert r.status_code == 200 and r.json()["status"] == "draft", r.text
    admin = headers_for("admin@jbelite.demo")
    assert not [a for a in requests.get(f"{BASE}/approvals/all", headers=admin).json()["items"] if a["doc_id"] == c["id"]]
    assert requests.post(f"{BASE}/expenses/claims/{c['id']}/withdraw", headers=qa).status_code == 409
    assert requests.post(f"{BASE}/expenses/claims/{c['id']}/withdraw", headers=headers_for("rep.ph@jbelite.demo")).status_code == 404
    again = submit("qa", c["id"])
    assert again["status"] in ("submitted", "approved")


def test_flow9_me_says_who_is_a_service_manager():
    assert requests.get(f"{BASE}/auth/me", headers=headers_for("service@jbelite.demo")).json()["user"]["service_manager"] is True
    assert requests.get(f"{BASE}/auth/me", headers=headers_for("fse.ph@jbelite.demo")).json()["user"]["service_manager"] is False


def test_flow7_staff_forgot_password_link_works_once_and_signs_out_everywhere():
    import uuid
    admin = headers_for("admin@jbelite.demo")
    email = f"p24-reset-{uuid.uuid4().hex[:6]}@jbelite.demo"
    made = requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email, "name": "Reset Test", "role_ids": ["staff"]}).json()
    temp = made["temporary_password"]
    old = requests.post(f"{BASE}/auth/login", json={"email": email, "password": temp}).json()["access_token"]
    assert requests.post(f"{BASE}/auth/forgot", json={"email": email}).status_code == 202
    assert requests.post(f"{BASE}/auth/forgot", json={"email": "nobody@nowhere.example"}).status_code == 202
    link = requests.get(f"{BASE}/auth/mock/reset-mail", headers=admin, params={"email": email}).json()["link"]
    token = link.split("token=")[1]
    assert requests.post(f"{BASE}/auth/reset", json={"token": token, "new_password": "short"}).status_code == 400
    assert requests.post(f"{BASE}/auth/reset", json={"token": token, "new_password": "a-brand-new-password"}).status_code == 200
    assert requests.post(f"{BASE}/auth/reset", json={"token": token, "new_password": "another-new-password"}).status_code == 400
    assert requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401
    assert requests.post(f"{BASE}/auth/login", json={"email": email, "password": "a-brand-new-password"}).status_code == 200


def test_flow7_portal_forgot_and_change_password():
    assert requests.post(f"{BASE}/portal/forgot", json={"email": "nobody@nowhere.example"}).status_code == 202
    from conftest import PASSWORD
    who = "portal.engineer@cus-0003.example"
    s = requests.post(f"{BASE}/portal/login", json={"email": who, "password": PASSWORD})
    if s.status_code != 200:
        return  # seeded portal user missing in this database
    h = {"Authorization": f"Bearer {s.json()['access_token']}"}
    assert requests.post(f"{BASE}/portal/me/password", headers=h, json={"current_password": "wrong", "new_password": "x" * 12}).status_code == 400
    r = requests.post(f"{BASE}/portal/me/password", headers=h, json={"current_password": PASSWORD, "new_password": "temp-portal-pass-1"})
    assert r.status_code == 200
    h2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    back = requests.post(f"{BASE}/portal/me/password", headers=h2, json={"current_password": "temp-portal-pass-1", "new_password": PASSWORD})
    assert back.status_code == 200, "restored for the other tests"


def test_flow7_portal_customer_sends_a_po_number_for_a_sent_quote():
    from conftest import PASSWORD
    rep = headers_for("rep.ph@jbelite.demo")
    q = requests.post(f"{BASE}/quotations", headers=rep, json={"customer_code": "CUS-0003", "lines": [{"sku": "SPR-BELT-TH", "qty": 1}]}).json()
    assert requests.post(f"{BASE}/quotations/{q['id']}/send", headers=rep).status_code == 200
    s = requests.post(f"{BASE}/portal/login", json={"email": "portal.purchasing@cus-0003.example", "password": PASSWORD})
    if s.status_code != 200:
        return
    ph = {"Authorization": f"Bearer {s.json()['access_token']}"}
    r = requests.post(f"{BASE}/portal/quotes/{q['id']}/po", headers=ph, json={"number": "PO-P24-1"})
    assert r.status_code == 200 and r.json()["po_sent"]["number"] == "PO-P24-1", r.text
    staff = requests.get(f"{BASE}/quotations/{q['id']}", headers=rep).json()
    assert staff["portal_po"]["number"] == "PO-P24-1" and staff["status"] == "sent", "staff still record it"


def test_flow17_message_can_be_handed_to_a_colleague():
    admin = headers_for("admin@jbelite.demo")
    msgs = requests.get(f"{BASE}/comms/messages", headers=admin, params={"limit": 5}).json()
    items = msgs.get("items") if isinstance(msgs, dict) else msgs
    if not items:
        return
    mid = items[0]["id"]
    people = requests.get(f"{BASE}/comms/messages/{mid}/assignees", headers=admin).json()["items"]
    assert people and all({"id", "name"} <= set(p) for p in people)
    r = requests.post(f"{BASE}/comms/messages/{mid}/reassign", headers=admin, json={"user_id": people[0]["id"]})
    assert r.status_code == 200 and r.json()["assigned_to"]["id"] == people[0]["id"]
