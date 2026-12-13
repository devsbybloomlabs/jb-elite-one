"""P28 fourth audit: security regressions (docs/qa/p28-security-audit.md)."""
import uuid

import pytest
import requests

from conftest import BASE, headers_for


@pytest.fixture(autouse=True, scope="module")
def _clean_up_roles_and_people(run):
    """The tests make throwaway roles and users; leave none behind (the RBAC suite wants a demo user for every role)."""
    yield
    from app.core.db import db
    run(db.users.delete_many({"email": {"$regex": "^p28-"}}))
    run(db.auth_sessions.delete_many({"user_id": {"$regex": "^usr_quota"}}))
    run(db.roles.delete_many({"_id": {"$regex": "^p28"}}))


def _admin():
    return headers_for("admin@jbelite.demo")


def _delegated(perms=None, companies=None):
    """A fresh non-super user whose custom role holds `perms` (default Control Room view and edit)."""
    admin = _admin()
    rid = f"p28_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/admin/roles", headers=admin, json={"id": rid, "name": "P28 role",
                                                                   "permissions": perms or {"admin": ["view", "edit"]}})
    assert r.status_code == 200, r.text
    email = f"p28-{uuid.uuid4().hex[:6]}@jbelite.demo"
    body = {"email": email, "name": "P28 Person", "role_ids": [rid]}
    if companies:
        body["company_ids"] = companies
    made = requests.post(f"{BASE}/admin/users", headers=admin, json=body)
    assert made.status_code == 200, made.text
    tok = requests.post(f"{BASE}/auth/login", json={"email": email, "password": made.json()["temporary_password"]}).json()
    return {"Authorization": f"Bearer {tok['access_token']}"}, made.json()["user"]["id"], rid


def test_sec4_1_delegated_admin_cannot_make_anyone_ceo():
    me, my_id, _ = _delegated()
    r = requests.patch(f"{BASE}/admin/users/{my_id}", headers=me, json={"role_ids": ["ceo"], "company_ids": ["*"]})
    assert r.status_code == 403, r.text
    other = _delegated({"sales": ["view"]})[1]
    r = requests.patch(f"{BASE}/admin/users/{other}", headers=me, json={"role_ids": ["ceo"]})
    assert r.status_code == 403, r.text
    r = requests.patch(f"{BASE}/admin/users/{other}", headers=me, json={"company_ids": ["*"]})
    assert r.status_code == 403, r.text


def test_sec4_1_cannot_reset_or_edit_the_ceo_or_a_delegated_admin():
    me, _, _ = _delegated()
    users = requests.get(f"{BASE}/admin/users", headers=_admin(), params={"role": "ceo"}).json()["items"]
    ceo = users[0]["id"]
    assert requests.post(f"{BASE}/admin/users/{ceo}/reset-password", headers=me).status_code == 403
    assert requests.post(f"{BASE}/admin/users/{ceo}/reset-mfa", headers=me).status_code == 403
    assert requests.patch(f"{BASE}/admin/users/{ceo}", headers=me, json={"name": "x"}).status_code == 403
    # another holder of Control Room edit is privileged too
    _, peer, _ = _delegated()
    assert requests.post(f"{BASE}/admin/users/{peer}/reset-password", headers=me).status_code == 403


def test_sec4_1_cannot_write_a_role_with_approve_or_every_action():
    me, _, _ = _delegated()
    every = {m: ["view", "create", "edit", "approve", "delete", "export"] for m in ("sales", "finance", "approvals")}
    r = requests.post(f"{BASE}/admin/roles", headers=me, json={"id": f"p28x_{uuid.uuid4().hex[:5]}", "name": "x", "permissions": every})
    assert r.status_code == 403, r.text
    r = requests.post(f"{BASE}/admin/roles", headers=me, json={"id": f"p28y_{uuid.uuid4().hex[:5]}", "name": "x",
                                                                "permissions": {"sales": ["approve"]}})
    assert r.status_code == 403, r.text
    # an existing privileged role can't be edited either
    assert requests.patch(f"{BASE}/admin/roles/ceo", headers=me, json={"mfa_required": False}).status_code == 403


def test_sec4_1_grants_stay_inside_the_granters_own_access():
    # holder of Control Room edit plus sales view: still privileged (admin), so cannot grant at all beyond subset
    me, _, _ = _delegated({"admin": ["view", "edit"], "sales": ["view"]})
    low = requests.post(f"{BASE}/admin/roles", headers=_admin(), json={"id": f"p28f_{uuid.uuid4().hex[:5]}", "name": "fin",
                                                                        "permissions": {"finance": ["view"]}}).json()["id"]
    email = f"p28-{uuid.uuid4().hex[:6]}@jbelite.demo"
    r = requests.post(f"{BASE}/admin/users", headers=me, json={"email": email, "name": "n", "role_ids": [low]})
    assert r.status_code == 403, r.text  # finance view is not something the granter holds
    r = requests.post(f"{BASE}/admin/users", headers=me, json={"email": email, "name": "n", "role_ids": ["staff"],
                                                              "company_ids": ["*"]})
    assert r.status_code == 403, r.text  # the granter is scoped to one company, not all


def test_sec4_1_super_admin_still_works():
    admin = _admin()
    _, uid, _ = _delegated({"sales": ["view"]})
    assert requests.patch(f"{BASE}/admin/users/{uid}", headers=admin, json={"role_ids": ["ceo"]}).status_code == 200
    assert requests.patch(f"{BASE}/admin/users/{uid}", headers=admin, json={"role_ids": ["staff"], "active": False}).status_code == 200


def test_sec4_2_rules_are_super_only_unless_listed():
    from app.modules.admin.router import DELEGATED_RULES
    me, _, _ = _delegated()
    admin = _admin()
    keys = {r["id"] if "id" in r else r["key"] for r in requests.get(f"{BASE}/admin/rules", headers=admin).json().get("items", [])}
    assert DELEGATED_RULES <= keys, DELEGATED_RULES - keys  # a typo or a removed rule shows up here
    for key in ("quote_discount_free_pct", "purchasing_steps", "expense_routing", "payroll_config", "offline_sync"):
        r = requests.put(f"{BASE}/admin/rules/{key}", headers=me, json={"value": 100, "reason": "x"})
        assert r.status_code == 403, (key, r.text)
    cur = requests.get(f"{BASE}/admin/rules/branding", headers=admin).json()
    r = requests.put(f"{BASE}/admin/rules/branding", headers=me, json={"value": cur.get("value"), "reason": "same value"})
    assert r.status_code == 200, r.text


def test_sec4_3_demo_and_mock_mail_routes_are_dead_on_hosted(monkeypatch, run):
    from fastapi import HTTPException
    from app.core import config
    from app.modules.auth import router as auth_router
    from app.modules.portal import access as portal_access
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setenv("APP_ENV", "staging")
    assert run(auth_router.demo_users()) == {"items": []}
    assert run(portal_access.demo_users()) == {"items": []}
    with pytest.raises(HTTPException) as e:
        auth_router._demo_enabled()
    assert e.value.status_code == 404
    with pytest.raises(HTTPException) as e:
        run(portal_access.demo_login(portal_access.DemoIn(email="portal.purchasing@cus-0003.example")))
    assert e.value.status_code == 404
    for fn, args in ((portal_access.mock_invite_mail, {"email": "x@y.z", "user": {"role_ids": ["super_admin"], "company_ids": ["*"]}}),
                     (auth_router.mock_reset_mail, {"email": "x@y.z", "user": {"role_ids": ["super_admin"]}})):
        with pytest.raises(HTTPException) as e:
            run(fn(**args))
        assert e.value.status_code == 404
    monkeypatch.setenv("APP_ENV", "local")
    assert run(auth_router.demo_users())["items"]


def test_sec4_3_invite_mail_is_scoped_to_the_reps_companies():
    rep = headers_for("rep.ph@jbelite.demo")
    r = requests.get(f"{BASE}/portal/admin/mock/invite-mail", headers=rep, params={"email": "nobody@nowhere.example"})
    assert r.status_code == 404


def test_sec4_4_sender_authentication_header_is_read():
    from app.integrations.m365.graph import sender_authenticated as ok
    hdr = lambda v: [{"name": "Authentication-Results", "value": v}]  # noqa: E731
    assert ok(hdr("mx.example; spf=pass smtp.mailfrom=a.com; dkim=pass; dmarc=pass"))
    assert ok(hdr("spf=none; dkim=pass header.d=a.com"))
    assert not ok(hdr("spf=fail; dkim=none; dmarc=fail"))
    assert not ok(hdr("spf=pass; dkim=pass; dmarc=fail"))
    assert not ok([])
    assert not ok(None)


def test_sec4_4_unauthenticated_email_from_a_known_contact_is_an_unknown_sender(run):
    from app.core.db import db
    from app.modules.comms import inbox
    con = run(db.contacts.find_one({"email": {"$regex": "@"}, "active": {"$ne": False}}))
    raw = {"message_id": f"p28-{uuid.uuid4().hex[:8]}", "from_email": con["email"], "from_name": "Forged",
           "subject": "RFQ", "body": "Please quote 10 pcs SKT-QFN-55", "auth_ok": False}
    msg, _ = run(inbox.ingest(raw))
    assert msg["sender"]["type"] == "unknown" and msg["sender"]["unverified_from"] is True
    raw2 = {**raw, "message_id": f"p28-{uuid.uuid4().hex[:8]}", "auth_ok": True}
    msg2, _ = run(inbox.ingest(raw2))
    assert msg2["sender"]["type"] == "customer"


def test_sec4_4_large_quantity_is_not_drafted_and_reserved_by_the_ai():
    from test_comms import contact, inbound
    con = contact()
    msg = inbound(from_email=con["email"], subject=f"RFQ {uuid.uuid4().hex[:6]}",
                  body="Hello, please quote 99999 pcs SKT-QFN-55. Thank you")
    act = next(a for a in msg["actions"] if a["kind"] == "draft_quotation")
    assert act["outcome"] == "review" and "larger than the AI" in act["reason"]
    assert not msg["links"].get("quotation_id")


def test_sec4_5_per_person_quota_refuses_after_the_limit(monkeypatch, run):
    from fastapi import HTTPException
    from app.core import quota
    user = {"_id": f"usr_quota_{uuid.uuid4().hex[:6]}"}
    monkeypatch.setattr(quota, "_mock", lambda: False)
    for _ in range(3):
        run(quota.hit(user, "t", 3, model=True))
    with pytest.raises(HTTPException) as e:
        run(quota.hit(user, "t", 3, model=True))
    assert e.value.status_code == 429
    # another person is not affected, and the offline mock provider is not counted at all
    run(quota.hit({"_id": user["_id"] + "x"}, "t", 3, model=True))
    monkeypatch.setattr(quota, "_mock", lambda: True)
    for _ in range(10):
        run(quota.hit(user, "t2", 1, model=True))


def test_sec4_5_company_wide_daily_model_ceiling(monkeypatch, run):
    from fastapi import HTTPException
    from app.core import quota
    monkeypatch.setattr(quota, "_mock", lambda: False)
    monkeypatch.setenv("AI_DAILY_CEILING", "0")
    with pytest.raises(HTTPException) as e:
        run(quota.hit({"_id": f"usr_c_{uuid.uuid4().hex[:6]}"}, "t", 100, model=True))
    assert e.value.status_code == 429 and "daily" in e.value.detail


def test_sec4_5_event_streams_are_capped_per_account():
    _, _, rid = _delegated({"sales": ["view"]})
    email = f"p28-s-{uuid.uuid4().hex[:6]}@jbelite.demo"
    made = requests.post(f"{BASE}/admin/users", headers=_admin(), json={"email": email, "name": "S", "role_ids": [rid]}).json()
    tok = requests.post(f"{BASE}/auth/login", json={"email": email, "password": made["temporary_password"]}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    open_ = []
    try:
        for _ in range(5):
            r = requests.get(f"{BASE}/events/stream", headers=h, stream=True, timeout=10)
            assert r.status_code == 200
            open_.append(r)
        sixth = requests.get(f"{BASE}/events/stream", headers=h, stream=True, timeout=10)
        assert sixth.status_code == 429
    finally:
        for r in open_:
            r.close()


def test_sec4_6_cost_is_hidden_from_sales_and_engineers():
    for who in ("rep.ph", "fse.ph"):
        r = requests.get(f"{BASE}/inventory/items", headers=headers_for(f"{who}@jbelite.demo"), params={"limit": 5})
        if r.status_code == 403:
            continue  # a role without inventory view sees nothing, which is fine too
        assert r.status_code == 200 and r.json()["items"]
        assert all("unit_cost" not in it and "currency" not in it for it in r.json()["items"]), who
    # purchasing (and the super admin) still see cost
    for who in ("purchasing", "admin"):
        r = requests.get(f"{BASE}/inventory/items", headers=headers_for(f"{who}@jbelite.demo"), params={"limit": 5})
        assert r.status_code == 200 and any("unit_cost" in it for it in r.json()["items"]), who


def test_sec4_6_engineers_cannot_read_service_contracts():
    eng = headers_for("fse.ph@jbelite.demo")
    assert requests.get(f"{BASE}/service/contracts", headers=eng).status_code == 403
    admin = _admin()
    rows = requests.get(f"{BASE}/service/contracts", headers=admin, params={"limit": 1}).json()["items"]
    assert rows
    assert requests.get(f"{BASE}/service/contracts/{rows[0]['id']}", headers=eng).status_code == 403
    assert requests.get(f"{BASE}/service/contracts/{rows[0]['id']}", headers=admin).status_code == 200


def test_sec4_7_transfer_needs_access_to_the_destination_company_and_adjust_is_bounded(run):
    admin = _admin()
    locs = requests.get(f"{BASE}/inventory/locations", headers=admin).json()["items"]
    by_co = {}
    for loc in locs:
        by_co.setdefault(loc["company_id"], loc)
    assert len(by_co) >= 2
    (c1, l1), (c2, l2) = list(by_co.items())[:2]
    items = requests.get(f"{BASE}/inventory/items", headers=admin, params={"location": l1["id"], "limit": 1}).json()["items"]
    assert items
    sku = items[0]["sku"]
    # a user scoped to c1 with inventory edit
    _, uid, rid = _delegated({"inventory": ["view", "edit"]}, companies=[c1])
    email = requests.get(f"{BASE}/admin/users", headers=admin, params={"q": "p28-"}).json()["items"]
    mine = next(u for u in email if u["id"] == uid)["email"]
    tmp = requests.post(f"{BASE}/admin/users/{uid}/reset-password", headers=admin).json()["temporary_password"]
    tok = requests.post(f"{BASE}/auth/login", json={"email": mine, "password": tmp}).json()["access_token"]
    me = {"Authorization": f"Bearer {tok}"}
    r = requests.post(f"{BASE}/inventory/transfer", headers=me, json={"sku": sku, "from_location": l1["id"], "to_location": l2["id"], "qty": 1})
    assert r.status_code == 403, r.text
    # bounds on adjustments
    r = requests.post(f"{BASE}/inventory/adjust", headers=admin, json={"sku": sku, "location": l1["id"], "qty": 10**19, "reason": "bound"})
    assert r.status_code == 422, r.text
    r = requests.post(f"{BASE}/inventory/adjust", headers=me, json={"sku": sku, "location": l1["id"], "qty": 5000, "reason": "too big"})
    assert r.status_code == 403, r.text


def test_sec4_8_inbox_is_limited_to_my_messages_and_department_unless_manager():
    admin = _admin()
    allm = requests.get(f"{BASE}/comms/messages", headers=admin, params={"limit": 500}).json()
    acct = headers_for("accountant@jbelite.demo")
    mine = requests.get(f"{BASE}/comms/messages", headers=acct, params={"limit": 500}).json()
    assert mine["total"] < allm["total"]
    me = requests.get(f"{BASE}/auth/me", headers=acct).json()
    uid = (me.get("user") or me)["id"]
    assert all((m.get("assigned_to") or {}).get("id") == uid or m.get("department") == "finance" for m in mine["items"])
    hidden = next(m for m in allm["items"] if m["id"] not in {x["id"] for x in mine["items"]})
    assert requests.get(f"{BASE}/comms/messages/{hidden['id']}", headers=acct).status_code == 404
    assert requests.get(f"{BASE}/comms/messages/{hidden['id']}", headers=admin).status_code == 200
    # a manager (comms approve) still reads the whole inbox
    mgr = requests.get(f"{BASE}/comms/messages", headers=headers_for("salesmgr@jbelite.demo"), params={"limit": 1}).json()
    assert mgr["total"] > mine["total"]


def test_sec4_9_presence_details_stay_in_the_managers_own_departments():
    mgr = headers_for("salesmgr@jbelite.demo")
    r = requests.get(f"{BASE}/activity/presence", headers=mgr, params={"department": "Finance"}).json()
    assert r["items"], "seed has finance people"
    others = [row for row in r["items"] if row["department"] == "Finance"]
    assert others and all("time_in" not in row and "geo" not in row and "photo" not in row for row in others)
    own = requests.get(f"{BASE}/activity/presence", headers=mgr, params={"department": "Sales"}).json()
    assert any("time_in" in row for row in own["items"])  # their own department keeps the details
    fin = next(u for u in requests.get(f"{BASE}/admin/users", headers=_admin(), params={"role": "accountant"}).json()["items"])
    assert requests.get(f"{BASE}/activity/presence/photo/{fin['id']}", headers=mgr).status_code == 404
    hr = requests.get(f"{BASE}/activity/presence", headers=headers_for("admin@jbelite.demo"), params={"department": "Finance"}).json()
    assert any("time_in" in row for row in hr["items"])


def test_sec4_9_presence_event_only_reaches_the_same_company(run):
    from app.core import events
    chk = events.company_check(["JBE-PH"])
    assert run(chk({"company_ids": ["JBE-PH"]})) and run(chk({"company_ids": ["*"]}))
    assert not run(chk({"company_ids": ["JBE-SG"]}))


def test_sec4_11_free_standing_approval_always_has_a_company_and_is_flagged_at_insert():
    body = {"doc_type": "purchase", "title": "Pay supplier X, CEO agreed", "amount_minor": 100, "currency": "PHP"}
    admin = _admin()
    r = requests.post(f"{BASE}/approvals", headers=admin, json=body)  # the admin covers every company
    assert r.status_code == 200, r.text
    assert r.json()["free_standing"] is True and r.json()["company_id"] == "JBE-PH"
    got = requests.get(f"{BASE}/approvals/{r.json()['id']}", headers=admin).json()
    assert got["free_standing"] is True


def test_sec4_11_free_standing_approvals_are_rate_limited_per_person(run):
    from fastapi import HTTPException
    from app.core import quota
    user = {"_id": f"usr_fa_{uuid.uuid4().hex[:6]}"}
    for _ in range(20):
        run(quota.hit(user, "free_approval", 20))
    with pytest.raises(HTTPException) as e:
        run(quota.hit(user, "free_approval", 20))
    assert e.value.status_code == 429


def test_sec4_10_import_needs_the_modules_own_right_and_one_commit_wins(run):
    admin = _admin()
    # a delegated admin (Control Room only) cannot import employees (pay data) or price lists
    deleg, _, _ = _delegated({"admin": ["view", "create", "edit"]})
    for ent in ("employees", "price_lists"):
        r = requests.post(f"{BASE}/import/{ent}/validate", headers=deleg, files={"file": ("x.csv", b"a\n1\n", "text/csv")})
        assert r.status_code == 403, (ent, r.text)
    # two parallel commits of one validated batch: exactly one inserts
    code = f"P28-{uuid.uuid4().hex[:6]}"
    csv_text = ("Customer code,Customer name,Company,Country,Currency\n" f"{code},Race Fab,JBE-PH,PH,PHP\n")
    v = requests.post(f"{BASE}/import/customers/validate", headers=admin, files={"file": ("c.csv", csv_text.encode(), "text/csv")}).json()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as ex:
        res = list(ex.map(lambda _: requests.post(f"{BASE}/import/batches/{v['batch_id']}/commit", headers=admin,
                                                  json={"mode": "insert_only"}), range(2)))
    assert sorted(r.status_code for r in res) == [200, 409], [r.text for r in res]
    from app.core.db import db
    assert run(db.customers.count_documents({"code": code})) == 1
    requests.post(f"{BASE}/import/batches/{v['batch_id']}/rollback", headers=admin)


def test_sec4_10_row_cap():
    from app.importers.engine import MAX_ROWS, read_rows
    big = "a,b\n" + "1,2\n" * (MAX_ROWS + 1)
    with pytest.raises(ValueError):
        read_rows("x.csv", big.encode())


def _an_order():
    rows = requests.get(f"{BASE}/logistics/orders", headers=_admin(), params={"limit": 20}).json()["items"]
    return next(o for o in rows if o["status"] not in ("cancelled",))


def test_sec4_15_payment_amount_is_validated_before_the_proof_is_stored():
    so = _an_order()
    pdf = {"file": ("w.pdf", b"%PDF-1.4 test", "application/pdf")}
    for bad in ("1e30", "NaN", "Infinity", "-5", "999999999999999"):
        r = requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=_admin(), files=pdf,
                          data={"amount": bad, "currency": "PHP", "bank_reference": f"p28-{uuid.uuid4().hex[:6]}", "invoice_no": "x"})
        assert r.status_code == 400, (bad, r.status_code, r.text)


def test_sec4_12_payment_typed_by_logistics_is_flagged_for_finance():
    so = _an_order()
    pdf = {"file": ("w.pdf", b"%PDF-1.4 test", "application/pdf")}
    ref = f"p28-{uuid.uuid4().hex[:8]}"
    r = requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=headers_for("logistics@jbelite.demo"), files=pdf,
                      data={"amount": "1.00", "currency": "PHP", "bank_reference": ref, "invoice_no": "p28"})
    assert r.status_code == 200, r.text
    assert r.json().get("unverified") is True and r.json().get("recorded_via") == "logistics"
    r2 = requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=headers_for("finance@jbelite.demo"), files=pdf,
                       data={"amount": "1.00", "currency": "PHP", "bank_reference": ref + "f", "invoice_no": "p28"})
    assert r2.status_code == 200 and not r2.json().get("unverified")


def test_sec4_13_a_backdated_offline_clock_always_goes_to_hr():
    from datetime import datetime, timedelta, timezone
    from conftest import reauth
    from p1_helpers import h, ok
    from test_hr import new_person
    local = datetime.now(timezone(timedelta(hours=8)))
    if local.hour == 0 and local.minute < 45:
        pytest.skip("too close to midnight for a same-day capture 30 minutes ago")
    _, me = new_person()
    when = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
    r = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "captured_at": when, "reason": "t"}))
    assert "offline_backdated" in r["clock_in_flags"] and r.get("review") and not r.get("conflict")
    assert r["clock_in_offline"]["received_at"]  # the server's own receive time is kept next to the phone's
    assert r["id"] in str(ok(requests.get(f"{BASE}/ai/reviews", headers=h("hr"), params={"limit": 300})))
    # a clock a minute old (a slow network, not offline use) is untouched
    _, me2 = new_person()
    r2 = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me2), json={"action": "in", "reason": "t"}))
    assert "offline_backdated" not in (r2.get("clock_in_flags") or [])


def test_sec4_15_batch_supplier_and_customer_rows_are_validated(run):
    from app.modules.admin.custom import _validate_customer, _validate_supplier
    scoped = {"_id": "u", "company_ids": ["JBE-PH"]}
    name = f"P28 Supplier {uuid.uuid4().hex[:6]}"
    ok_, err = run(_validate_supplier({"name": name, "lead_time_days": "٣٠"}, scoped))  # Arabic-Indic digits
    assert ok_ is None and "Lead time" in err
    ok_, err = run(_validate_supplier({"name": name, "lead_time_days": "30"}, scoped))
    assert err is None and ok_["lead_time_days"] == 30 and ok_["company_id"] == "JBE-PH"  # blank company defaults to theirs
    ok_, err = run(_validate_supplier({"name": name, "company_id": "JBE-SG"}, scoped))
    assert ok_ is None and "can't add" in err
    ok_, err = run(_validate_customer({"name": f"P28 Cust {uuid.uuid4().hex[:6]}", "payment_terms_days": "-5", "company_id": "JBE-PH"}, scoped))
    assert ok_ is None and "0 to 365" in err


def test_sec4_15_office_files_must_be_zip_containers():
    from app.core.files import looks_like
    docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert looks_like(docx, b"PK\x03\x04rest") and not looks_like(docx, b"<html>")
    assert looks_like("application/pdf", b"anything")  # unchanged: only images and office files are sniffed


def test_sec4_15_account_lock_still_lets_a_known_address_in(monkeypatch, run):
    from fastapi import HTTPException
    from app.core import auth, config
    from app.core.db import db
    from app.core.ids import now
    monkeypatch.setattr(config, "DEMO_LOGIN", False)  # loopback is only exempt on demo servers
    email = f"lock-{uuid.uuid4().hex[:6]}@jbelite.demo"
    run(db.login_attempts.insert_many([{"email": email, "ok": False, "at": now(), "ip": "10.9.9.9"} for _ in range(auth.MAX_FAILURES)]))
    run(db.login_attempts.insert_one({"email": email, "ok": True, "at": now(), "ip": "10.1.1.1"}))
    with pytest.raises(HTTPException) as e:
        run(auth.check_login_lock(email, "10.9.9.9"))  # a stranger is locked out
    assert e.value.status_code == 429
    run(auth.check_login_lock(email, "10.1.1.1"))  # the address that signed in before is not
    run(db.login_attempts.delete_many({"email": email}))
