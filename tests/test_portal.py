"""P8a customer portal: CSX-01 separate portal sessions, CSX-02 access by approved email domain (requests, invites,
sign-in, revocation, the customer's own users), CSX-03 role sections and customer isolation, CSX-04 orders with
tracking, CSX-05 machines and tickets. Seeded portal users live on CUS-0003 (cus-0003.example)."""

import os
from datetime import timedelta, datetime, timezone
from urllib.parse import parse_qs, urlparse

import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok, uniq

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
P = f"{BASE}/portal"
SEEDED = "CUS-0003"


def demo(role: str) -> dict:
    r = requests.post(f"{P}/demo-login", json={"email": f"portal.{role}@cus-0003.example"})
    return {"Authorization": f"Bearer {ok(r)['access_token']}"}


def bearer(session: dict) -> dict:
    return {"Authorization": f"Bearer {session['access_token']}"}


def new_customer() -> tuple[str, str]:
    """A fresh customer with its own approved domain. Returns (code, domain)."""
    c = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                         json={"name": f"Portal Test {uniq()}", "company_id": "JBE-PH", "country": "PH",
                               "account_owner_email": "rep.ph@jbelite.demo"}))
    dom = f"{uniq('pt').lower()}.example"
    ok(requests.put(f"{P}/admin/customers/{c['code']}/domains", headers=h("salesmgr"), json={"domains": [dom]}))
    return c["code"], dom


def request_access(email: str, name: str = "Test Person") -> requests.Response:
    return requests.post(f"{P}/request-access", json={"email": email, "name": name, "title": "Tester"})


def pending(email: str) -> dict | None:
    return MONGO.portal_requests.find_one({"email": email, "status": "pending"})


def invite_token(email: str) -> str:
    mail = MONGO.outbox.find_one({"to": email, "meta.kind": "portal_invite"}, sort=[("at", -1)])
    assert mail, f"no invite mail for {email}"
    return parse_qs(urlparse(mail["meta"]["link"]).query)["token"][0]


def onboard(code: str, dom: str, role: str, approver: dict | None = None) -> tuple[dict, str, str]:
    """Request, staff approval, invite, password. Returns (headers, user_id, email)."""
    email = f"{uniq('u').lower()}@{dom}"
    assert request_access(email).status_code == 202
    req = pending(email)
    assert req and req["customer_code"] == code
    url = f"{P}/requests/{req['_id']}/approve" if approver else f"{P}/admin/requests/{req['_id']}/approve"
    res = ok(requests.post(url, headers=approver or h("salesmgr"), json={"portal_role": role}))
    s = ok(requests.post(f"{P}/set-password", json={"token": invite_token(email), "password": "Portal!Pass2026"}))
    return bearer(s), res["user"]["id"], email


# ---------- CSX-02 domains and requests ----------

def test_csx02_domains_validated_lowercased_unique_and_no_free_mail():
    code, dom = new_customer()
    for bad in ("not a domain", "gmail.com", "x"):
        r = requests.put(f"{P}/admin/customers/{code}/domains", headers=h("salesmgr"), json={"domains": [bad]})
        assert r.status_code == 400, bad
    r = requests.put(f"{P}/admin/customers/{code}/domains", headers=h("salesmgr"), json={"domains": ["cus-0003.example"]})
    assert r.status_code == 409  # already approved for another customer
    upper = "@" + dom.upper()
    got = ok(requests.put(f"{P}/admin/customers/{code}/domains", headers=h("salesmgr"), json={"domains": [upper, dom]}))
    assert got["domains"] == [dom]
    # a sales rep without sales edit can't change domains; a user from outside sales can't even read them
    assert requests.put(f"{P}/admin/customers/{code}/domains", headers=h("qa"), json={"domains": [dom]}).status_code == 403


def test_csx02_request_access_same_reply_and_no_domain_enumeration():
    code, dom = new_customer()
    known = request_access(f"{uniq('k').lower()}@{dom}")
    unknown = request_access(f"{uniq('k').lower()}@{uniq('nobody').lower()}.example")
    existing = request_access("portal.engineer@cus-0003.example")  # already a user
    assert known.status_code == unknown.status_code == existing.status_code == 202
    assert known.json() == unknown.json() == existing.json()
    assert MONGO.portal_requests.count_documents({"email": {"$regex": "nobody"}, "domain": {"$regex": "^nobody"}}) == 0
    email = f"{uniq('dup').lower()}@{dom}"
    request_access(email)
    request_access(email)
    assert MONGO.portal_requests.count_documents({"email": email, "status": "pending"}) == 1
    assert pending(email)["customer_code"] == code


def test_csx02_invite_single_use_weak_password_keeps_link_and_login():
    code, dom = new_customer()
    email = f"{uniq('inv').lower()}@{dom}"
    request_access(email)
    ok(requests.post(f"{P}/admin/requests/{pending(email)['_id']}/approve", headers=h("salesmgr"),
                     json={"portal_role": "purchasing"}))
    user = MONGO.users.find_one({"email": email})
    assert user["kind"] == "customer" and user["active"] is False and not user.get("password_hash")
    token = invite_token(email)
    inv = MONGO.portal_invites.find_one({"user_id": user["_id"]})
    assert inv["token_hash"] != token and token not in str(inv)  # only the sha256 is stored
    assert ok(requests.post(f"{P}/invite/check", json={"token": token}))["email"] == email
    assert requests.post(f"{P}/set-password", json={"token": token, "password": "short"}).status_code == 400
    s = ok(requests.post(f"{P}/set-password", json={"token": token, "password": "Portal!Pass2026"}))
    assert s["user"]["portal_role"] == "purchasing" and s["sections"] == ["orders", "pricing"]
    again = requests.post(f"{P}/set-password", json={"token": token, "password": "Another!Pass2026"})
    assert again.status_code == 400
    assert requests.post(f"{P}/invite/check", json={"token": token}).status_code == 404
    assert requests.post(f"{P}/login", json={"email": email, "password": "Another!Pass2026"}).status_code == 401
    logged = ok(requests.post(f"{P}/login", json={"email": email.upper(), "password": "Portal!Pass2026"}))
    assert ok(requests.get(f"{P}/me", headers=bearer(logged)))["customer"]["code"] == code
    # approving the same request twice is refused
    r = requests.post(f"{P}/admin/requests/{inv and MONGO.portal_requests.find_one({'email': email})['_id']}/approve",
                      headers=h("salesmgr"), json={"portal_role": "admin"})
    assert r.status_code == 409


def test_csx02_invite_expiry_and_resend_revokes_old_link():
    code, dom = new_customer()
    email = f"{uniq('exp').lower()}@{dom}"
    request_access(email)
    res = ok(requests.post(f"{P}/admin/requests/{pending(email)['_id']}/approve", headers=h("salesmgr"),
                           json={"portal_role": "engineer"}))
    old = invite_token(email)
    MONGO.portal_invites.update_one({"_id": res["invite_id"]},
                                    {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)}})
    assert requests.post(f"{P}/set-password", json={"token": old, "password": "Portal!Pass2026"}).status_code == 400
    ok(requests.post(f"{P}/admin/users/{res['user']['id']}/resend-invite", headers=h("salesmgr")))
    new = invite_token(email)
    assert new != old
    assert MONGO.portal_invites.find_one({"_id": res["invite_id"]})["revoked"] is True
    ok(requests.post(f"{P}/set-password", json={"token": new, "password": "Portal!Pass2026"}))


def test_csx02_lockout_after_failed_portal_logins():
    code, dom = new_customer()
    _, _, email = onboard(code, dom, "engineer")
    for _ in range(5):
        assert requests.post(f"{P}/login", json={"email": email, "password": "wrong-password"}).status_code == 401
    assert requests.post(f"{P}/login", json={"email": email, "password": "Portal!Pass2026"}).status_code == 429
    MONGO.login_attempts.delete_many({"email": email})


def test_csx02_demo_login_only_for_seeded_portal_users():
    code, dom = new_customer()
    _, _, email = onboard(code, dom, "engineer")
    assert requests.post(f"{P}/demo-login", json={"email": email}).status_code == 403
    assert requests.post(f"{P}/demo-login", json={"email": "admin@jbelite.demo"}).status_code == 403
    assert ok(requests.post(f"{P}/demo-login", json={"email": "portal.admin@cus-0003.example"}))["user"]["portal_role"] == "admin"


# ---------- CSX-01 separate sessions ----------

def test_csx01_portal_and_staff_tokens_never_cross():
    portal = demo("management")
    assert requests.get(f"{BASE}/customers", headers=portal).status_code in (401, 403)
    assert requests.get(f"{BASE}/auth/me", headers=portal).status_code in (401, 403)
    assert requests.get(f"{P}/admin/customers/{SEEDED}", headers=portal).status_code in (401, 403)
    assert requests.get(f"{P}/orders", headers=h("admin")).status_code == 401
    assert requests.get(f"{P}/me", headers=h("salesmgr")).status_code == 401
    assert requests.get(f"{P}/orders").status_code == 401
    # customer users can't sign in on the staff login, staff can't sign in on the portal login
    pw = os.environ.get("SEED_ADMIN_PASSWORD", "JBElite!2026")
    assert requests.post(f"{BASE}/auth/login", json={"email": "portal.admin@cus-0003.example", "password": pw}).status_code == 401
    assert requests.post(f"{P}/login", json={"email": "admin@jbelite.demo", "password": pw}).status_code == 401


# ---------- CSX-03 sections and isolation ----------

ROUTES = {"orders": "/orders", "pricing": "/quotes", "machines": "/machines", "tickets": "/tickets", "users": "/users"}


def test_csx03_each_portal_role_sees_only_its_sections():
    vis = MONGO.rules.find_one({"_id": "portal_visibility"})["value"]
    for role in ("purchasing", "management", "engineer", "admin"):
        hd = demo(role)
        me = ok(requests.get(f"{P}/me", headers=hd))
        assert me["sections"] == [s for s in ROUTES if role in vis[s]]
        for sec, path in ROUTES.items():
            code = requests.get(f"{P}{path}", headers=hd).status_code
            assert code == (200 if role in vis[sec] else 403), f"{role} {sec} -> {code}"
        rfq = requests.post(f"{P}/rfq", headers=hd, json={"title": "Role check", "items": [{"description": "x1", "qty": 1}]})
        if role not in vis["pricing"]:
            assert rfq.status_code == 403
        tk = requests.post(f"{P}/tickets", headers=hd, json={"subject": "Role check"}) if role not in vis["tickets"] else None
        if tk is not None:
            assert tk.status_code == 403


def _ids_of_seeded() -> dict:
    eng, pur = demo("engineer"), demo("purchasing")
    return {"order": ok(requests.get(f"{P}/orders?limit=1", headers=pur))["items"][0]["id"],
            "quote": ok(requests.get(f"{P}/quotes?limit=1", headers=pur))["items"][0]["id"],
            "ticket": ok(requests.get(f"{P}/tickets?limit=1", headers=eng))["items"][0]["id"],
            "machine": ok(requests.get(f"{P}/machines", headers=eng))["items"][0]["serial_no"]}


def test_csx03_other_customer_ids_answer_404_not_403():
    ids = _ids_of_seeded()
    code, dom = new_customer()
    pur, _, _ = onboard(code, dom, "purchasing")
    eng, _, _ = onboard(code, dom, "engineer")
    assert requests.get(f"{P}/orders/{ids['order']}", headers=pur).status_code == 404
    assert requests.get(f"{P}/quotes/{ids['quote']}", headers=pur).status_code == 404
    assert requests.get(f"{P}/tickets/{ids['ticket']}", headers=eng).status_code == 404
    assert requests.get(f"{P}/machines/{ids['machine']}", headers=eng).status_code == 404
    assert requests.post(f"{P}/tickets", headers=eng, json={"subject": "Not my machine", "serial_no": ids["machine"]}).status_code == 404
    assert ok(requests.get(f"{P}/orders", headers=pur))["total"] == 0
    assert ok(requests.get(f"{P}/tickets", headers=eng))["total"] == 0
    # unknown IDs look the same as other customers' IDs
    assert requests.get(f"{P}/orders/so_doesnotexist", headers=pur).status_code == 404


FORBIDDEN_KEYS = {"supplier_code", "supplier", "supplier_email", "cost_minor", "unit_cost_minor", "margin", "margin_pct",
                  "notes", "ai", "assigned_to", "created_by", "purchase_orders", "purchase_requests", "reserved",
                  "price_source", "pricing_exception", "max_discount_pct", "approval_id", "approval", "contract",
                  "payments", "list_price_minor", "follow_ups", "contact", "owner", "account_owner_email", "pod",
                  "documents", "status_history", "password_hash", "token_version", "company_id"}


def _keys(v, found: set):
    if isinstance(v, dict):
        for k, x in v.items():
            found.add(k)
            _keys(x, found)
    elif isinstance(v, list):
        for x in v:
            _keys(x, found)
    return found


def test_csx03_csx04_responses_carry_no_internal_fields():
    ids = _ids_of_seeded()
    pur, eng, adm = demo("purchasing"), demo("engineer"), demo("admin")
    bodies = [ok(requests.get(f"{P}/orders/{ids['order']}", headers=pur)), ok(requests.get(f"{P}/orders", headers=pur)),
              ok(requests.get(f"{P}/quotes/{ids['quote']}", headers=pur)), ok(requests.get(f"{P}/quotes", headers=pur)),
              ok(requests.get(f"{P}/tickets/{ids['ticket']}", headers=eng)), ok(requests.get(f"{P}/tickets", headers=eng)),
              ok(requests.get(f"{P}/machines/{ids['machine']}", headers=eng)), ok(requests.get(f"{P}/users", headers=adm))]
    for b in bodies:
        leaked = _keys(b, set()) & FORBIDDEN_KEYS
        assert not leaked, leaked
        assert "@jbelite.demo" not in str(b)
    # an engineer sees orders and tracking but not prices (pricing is purchasing and management only)
    eo = ok(requests.get(f"{P}/orders/{ids['order']}", headers=eng))
    assert "total_minor" not in eo and all("unit_price_minor" not in ln for ln in eo["lines"])
    assert {"shipments", "milestones", "status_text"} <= set(eo)


def test_csx04_orders_show_shipment_tracking():
    pur = demo("purchasing")
    found = None
    for skip in range(0, 300, 100):
        items = ok(requests.get(f"{P}/orders?limit=100&skip={skip}", headers=pur))["items"]
        found = next((o for o in items if (o["latest_shipment"] or {}).get("tracking_no")), None)
        if found or not items:
            break
    assert found, "seed has no CUS-0003 shipment with a tracking number"
    d = ok(requests.get(f"{P}/orders/{found['id']}", headers=pur))
    s = next(s for s in d["shipments"] if s["tracking_no"])
    assert s["carrier"] and isinstance(s["events"], list) and s["status"]


# ---------- RFQ and tickets ----------

def test_csx03_rfq_creates_portal_pipeline_opportunity():
    pur = demo("purchasing")
    title = f"Portal RFQ {uniq()}"
    r = ok(requests.post(f"{P}/rfq", headers=pur, json={
        "title": title, "reference": "RFQ-77", "items": [{"sku": "spr-sens-opt", "description": "Optical sensor", "qty": 4}]}))
    assert r["status"] == "Received" and r["items"][0]["sku"] == "SPR-SENS-OPT"
    opp = ok(requests.get(f"{BASE}/opportunities/{r['id']}", headers=h("salesmgr")))
    assert opp["source"] == "portal" and opp["stage"] == "rfq" and opp["customer_code"] == SEEDED
    assert opp["rfq"]["reference"] == "RFQ-77" and opp["portal_user"]["email"] == "portal.purchasing@cus-0003.example"
    assert opp["owner"]["id"] != opp["portal_user"]["id"]  # owned by JB Elite staff, not the customer
    assert any(x["id"] == r["id"] for x in ok(requests.get(f"{P}/rfqs", headers=pur))["items"])
    bad = requests.post(f"{P}/rfq", headers=pur, json={"title": "Empty", "items": []})
    assert bad.status_code == 422


def test_csx05_portal_ticket_has_sla_portal_source_and_no_assignee():
    eng = demo("engineer")
    serial = ok(requests.get(f"{P}/machines", headers=eng))["items"][0]["serial_no"]
    t = ok(requests.post(f"{P}/tickets", headers=eng, json={
        "subject": f"Portal jam alarm {uniq()}", "description": "Lane 2 jams every hour", "priority": "high",
        "serial_no": serial}))
    assert t["source"] == "portal" and t["serial_no"] == serial and t["sla"]["resolution_due_at"]
    assert t["engineer"] is None and t["events"][-1]["text"].startswith("Ticket raised")
    staff = ok(requests.get(f"{BASE}/service/tickets/{t['id']}", headers=h("service")))
    assert staff["source"] == "portal" and staff["assigned_to"] is None and staff["sla"]["response_due_at"]
    assert staff["customer_code"] == SEEDED and staff["created_by"]["kind"] == "customer"
    m = ok(requests.get(f"{P}/machines/{serial}", headers=eng))
    assert any(x["id"] == t["id"] for x in m["tickets"]) and isinstance(m["parts"], list)


# ---------- revocation and the customer's own users ----------

def test_csx02_removing_domain_revokes_access_on_next_request():
    code, dom = new_customer()
    hd, _, email = onboard(code, dom, "management")
    assert requests.get(f"{P}/me", headers=hd).status_code == 200
    ok(requests.put(f"{P}/admin/customers/{code}/domains", headers=h("salesmgr"), json={"domains": []}))
    assert requests.get(f"{P}/me", headers=hd).status_code == 401
    assert requests.get(f"{P}/orders", headers=hd).status_code == 401
    assert requests.post(f"{P}/login", json={"email": email, "password": "Portal!Pass2026"}).status_code == 401
    ok(requests.put(f"{P}/admin/customers/{code}/domains", headers=h("salesmgr"), json={"domains": [dom]}))
    assert requests.get(f"{P}/me", headers=hd).status_code == 200


def test_csx02_portal_admin_scope_and_last_admin():
    code, dom = new_customer()
    adm, adm_id, _ = onboard(code, dom, "admin")
    # cannot see or change another customer's users or requests
    other = MONGO.users.find_one({"email": "portal.engineer@cus-0003.example"})
    assert requests.put(f"{P}/users/{other['_id']}", headers=adm, json={"active": False}).status_code == 404
    seeded_req = MONGO.portal_requests.find_one({"customer_code": SEEDED, "status": "pending"})
    if seeded_req:
        r = requests.post(f"{P}/requests/{seeded_req['_id']}/approve", headers=adm, json={"portal_role": "admin"})
        assert r.status_code == 404
    assert all(u["email"].endswith("@" + dom) for u in ok(requests.get(f"{P}/users", headers=adm))["users"])
    # the only admin can't step down or switch themselves off
    assert requests.put(f"{P}/users/{adm_id}", headers=adm, json={"portal_role": "engineer"}).status_code == 409
    assert requests.put(f"{P}/users/{adm_id}", headers=adm, json={"active": False}).status_code == 400
    # the admin approves a colleague from their own domain and can then hand over admin
    eng, eng_id, _ = onboard(code, dom, "engineer", approver=adm)
    assert ok(requests.get(f"{P}/me", headers=eng))["user"]["portal_role"] == "engineer"
    ok(requests.put(f"{P}/users/{eng_id}", headers=adm, json={"portal_role": "admin"}))
    ok(requests.put(f"{P}/users/{adm_id}", headers=adm, json={"portal_role": "purchasing"}))
    assert ok(requests.get(f"{P}/me", headers=adm))["sections"] == ["orders", "pricing"]
    # deactivating ends the session at once
    new_admin = eng
    ok(requests.put(f"{P}/users/{adm_id}", headers=new_admin, json={"active": False}))
    assert requests.get(f"{P}/me", headers=adm).status_code == 401
    # a role outside the list is refused
    assert requests.put(f"{P}/users/{adm_id}", headers=new_admin, json={"portal_role": "ceo"}).status_code == 400


def test_csx02_staff_portal_access_summary():
    code, dom = new_customer()
    email = f"{uniq('sum').lower()}@{dom}"
    request_access(email, "Summary Person")
    s = ok(requests.get(f"{P}/admin/customers/{code}", headers=h("salesmgr")))
    assert s["domains"] == [dom] and any(r["email"] == email for r in s["requests"])
    rid = next(r["id"] for r in s["requests"] if r["email"] == email)
    ok(requests.post(f"{P}/admin/requests/{rid}/reject", headers=h("salesmgr"), json={"reason": "Not a buyer"}))
    s = ok(requests.get(f"{P}/admin/customers/{code}", headers=h("salesmgr")))
    assert not s["requests"] and s["recent_requests"][0]["status"] == "rejected"


# ---------- QA P8a regressions ----------

def test_qa_p8a_every_free_mail_domain_and_staff_domain_refused():
    code, _ = new_customer()
    for d in ("ymail.com", "outlook.ph", "hotmail.co.th", "mac.com", "yahoo.co.th", "naver.com", "GMAIL.com"):
        r = requests.put(f"{P}/admin/customers/{code}/domains", headers=h("salesmgr"), json={"domains": [d]})
        assert r.status_code == 400 and "public email provider" in r.json()["detail"], d
    r = requests.put(f"{P}/admin/customers/{code}/domains", headers=h("salesmgr"), json={"domains": ["jbelite.demo"]})
    assert r.status_code == 400 and "staff" in r.json()["detail"]


def test_qa_p8a_whitespace_password_refused_and_link_kept():
    code, dom = new_customer()
    email = f"{uniq('ws').lower()}@{dom}"
    assert request_access(email).status_code == 202
    ok(requests.post(f"{P}/admin/requests/{pending(email)['_id']}/approve", headers=h("salesmgr"), json={"portal_role": "engineer"}))
    tok = invite_token(email)
    assert requests.post(f"{P}/set-password", json={"token": tok, "password": " " * 12}).status_code == 400
    ok(requests.post(f"{P}/set-password", json={"token": tok, "password": "Portal!Pass2026"}))


def test_qa_p8a_management_cannot_grant_admin_or_promote_self():
    code, dom = new_customer()
    adm, _, _ = onboard(code, dom, "admin")
    mgmt, mgmt_id, _ = onboard(code, dom, "management", approver=adm)
    assert requests.put(f"{P}/users/{mgmt_id}", headers=mgmt, json={"portal_role": "admin"}).status_code == 403
    email = f"{uniq('m').lower()}@{dom}"
    assert request_access(email).status_code == 202
    r = requests.post(f"{P}/requests/{pending(email)['_id']}/approve", headers=mgmt, json={"portal_role": "admin"})
    assert r.status_code == 403
    ok(requests.post(f"{P}/requests/{pending(email)['_id']}/approve", headers=mgmt, json={"portal_role": "purchasing"}))


def test_qa_p8a_request_flood_capped_and_notified_once():
    code, dom = new_customer()
    before = MONGO.notifications.count_documents({"entity": "portal_request", "title": {"$regex": "Portal access request"}})
    for i in range(30):
        assert request_access(f"flood{i}.{uniq().lower()}@{dom}").status_code == 202
    # P25 (SEC-B2-9): at most 8 new requests per customer an hour (the pending cap of 25 still holds over time)
    assert MONGO.portal_requests.count_documents({"customer_code": code, "status": "pending"}) == 8
    reqs = [r["_id"] for r in MONGO.portal_requests.find({"customer_code": code}, {"_id": 1})]
    # only the first request notifies (the owner and managers who hold a role for the customer's company); the rest stay quiet
    assert len(MONGO.notifications.distinct("entity_id", {"entity_id": {"$in": reqs}})) == 1
    MONGO.portal_requests.delete_many({"customer_code": code})
