"""QA platform fixes: CEO access, feature flags, rule reasons, service check-in radius, expenses custodian,
finance posting accounts, support Teams unlink, dashboard export, commission segregation of duties, portal invites."""

import uuid

import requests

from conftest import BASE, headers_for
from p1_helpers import h, ok


# --- PLT-02: the CEO reads every business module but not Super Admin ---------------------------------------------

def test_plt02_ceo_sees_every_business_module_but_not_super_admin():
    nav = ok(requests.get(f"{BASE}/meta/nav", headers=h("ceo")))
    keys = [m["key"] for m in nav["modules"]]
    assert "admin" not in keys and "*" not in nav["permissions"]
    for k in ("dashboard", "sales", "finance", "hr", "service", "approvals"):
        assert k in keys
    for path in ("/admin/users", "/admin/roles", "/admin/rules", "/admin/jobs", "/admin/audit"):
        assert requests.get(f"{BASE}{path}", headers=h("ceo")).status_code == 403, path
    # read-only: the CEO can't create or edit in a business module
    assert "create" not in nav["permissions"]["sales"] and "edit" not in nav["permissions"]["finance"]


# --- PLT-03: a feature flag closes the module in the API, not only the sidebar ----------------------------------

def test_plt03_feature_flag_off_closes_the_module_api():
    admin = h("admin")
    flags = ok(requests.get(f"{BASE}/admin/rules/feature_flags", headers=admin))["value"]
    assert requests.get(f"{BASE}/service/tickets", headers=h("service")).status_code == 200
    ok(requests.put(f"{BASE}/admin/rules/feature_flags", headers=admin,
                    json={"value": {**flags, "service": False}, "reason": "test: switch service off"}))
    try:
        r = requests.get(f"{BASE}/service/tickets", headers=h("service"))
        assert r.status_code == 403 and "switched off" in r.text
        assert requests.get(f"{BASE}/service/tickets", headers=admin).status_code == 403  # even for super admin
        assert requests.get(f"{BASE}/admin/users", headers=admin).status_code == 200  # admin is never flagged
        assert requests.get(f"{BASE}/finance/accounts", headers=h("finance"),
                            params={"company_id": "JBE-PH"}).status_code == 200  # others stay open
    finally:
        ok(requests.put(f"{BASE}/admin/rules/feature_flags", headers=admin,
                        json={"value": flags, "reason": "test: restore"}))
    assert requests.get(f"{BASE}/service/tickets", headers=h("service")).status_code == 200


# --- PLT-03 / PLT-07: a rule change needs a reason for the audit trail -------------------------------------------

def test_plt03_rule_change_requires_a_reason():
    admin = h("admin")
    rule = ok(requests.get(f"{BASE}/admin/rules/feature_flags", headers=admin))
    url = f"{BASE}/admin/rules/feature_flags"
    assert requests.put(url, headers=admin, json={"value": rule["value"]}).status_code == 422
    assert requests.put(url, headers=admin, json={"value": rule["value"], "reason": None}).status_code == 422
    assert requests.put(url, headers=admin, json={"value": rule["value"], "reason": "   "}).status_code == 422
    reason = f"test reason {uuid.uuid4().hex[:6]}"
    ok(requests.put(url, headers=admin, json={"value": rule["value"], "reason": reason}))
    log = ok(requests.get(f"{BASE}/admin/audit", headers=admin, params={"entity": "rule", "entity_id": "feature_flags",
                                                                        "limit": 5}))["items"]
    assert log[0]["reason"] == reason


# --- CEO-08: managers who see the CEO dashboard can download its reports -----------------------------------------

def test_ceo08_finance_and_sales_managers_can_export_dashboard_reports():
    for who in ("finance", "salesmgr"):
        perms = ok(requests.get(f"{BASE}/meta/nav", headers=h(who)))["permissions"]
        assert {"view", "export"} <= set(perms["dashboard"]), who


# --- KPI-04: segregation of duties on commission runs ------------------------------------------------------------

def _draft_run(who: str) -> dict:
    from test_kpi import draft, windfall_and_worked
    windfall_and_worked()
    return draft()


def test_kpi04_commission_run_goes_to_another_finance_manager_when_there_is_one():
    from test_kpi import run
    admin = h("admin")
    email = f"fin2-{uuid.uuid4().hex[:6]}@jbelite.demo"
    made = ok(requests.post(f"{BASE}/admin/users", headers=admin, json={
        "email": email, "name": "Second Finance Manager", "role_ids": ["finance_manager"], "company_ids": ["*"],
        "department": "Finance"}))
    uid = made["user"]["id"]
    try:
        r = _draft_run("finance")
        ok(requests.post(f"{BASE}/kpi/commissions/runs/{r['id']}/submit", headers=h("finance")))
        apr_id = run(r["id"])["approval_id"]
        apr = ok(requests.get(f"{BASE}/approvals/{apr_id}", headers=h("ceo")))
        assert apr["steps"][0]["role"] == "finance_manager"  # the other finance manager decides, not the CEO
        # the submitter can never approve their own run
        assert requests.post(f"{BASE}/approvals/{apr_id}/decide", headers=h("finance"),
                             json={"approve": True}).status_code == 403
        fin2 = headers_for(email, made["temporary_password"])
        ok(requests.post(f"{BASE}/approvals/{apr_id}/decide", headers=fin2, json={"approve": True}))
        apr = ok(requests.get(f"{BASE}/approvals/{apr_id}", headers=h("ceo")))
        if apr["status"] == "pending":  # a large run also needs the CEO
            ok(requests.post(f"{BASE}/approvals/{apr_id}/decide", headers=h("ceo"), json={"approve": True}))
    finally:
        ok(requests.patch(f"{BASE}/admin/users/{uid}", headers=admin, json={"active": False, "reason": "test done"}))


# --- SVC-05: service check-in radius warning and first pin -------------------------------------------------------

def test_svc05_out_of_radius_checkin_warns_and_first_checkin_sets_the_pin():
    from test_service import new_customer
    from test_service_ops import MONGO, book, check_in, make_ticket, new_machine
    m = new_machine()
    wo = book(make_ticket(m)["id"])
    c = m["customer"]
    d = ok(check_in(wo["id"], c["lat"] + 0.05, c["lng"]))  # ~5.5 km away: allowed but flagged
    ci = d["checkin"]
    assert d["status"] == "on_site" and ci["in_radius"] is False and ci["radius_m"] > 0
    assert "outside the" in ci["warning"] and ci["pin_set"] is False
    assert ok(requests.get(f"{BASE}/service/work-orders/{wo['id']}", headers=h("fse.ph")))["checkin"]["warning"]

    # a customer with no map pin: a vague fix leaves it unset, the first accurate check-in places it
    code, serial = new_customer(lat=None, lng=None)
    cust = MONGO.customers.find_one({"code": code})
    assert cust.get("lat") is None
    mm = {"serial_no": serial, "customer": cust, "model": "Test handler TH-9100"}
    vague = ok(check_in(book(make_ticket(mm)["id"])["id"], 14.5, 121.0, accuracy=400))["checkin"]
    assert vague["in_radius"] is None and vague["pin_set"] is False and vague["low_accuracy"] is True
    assert MONGO.customers.find_one({"code": code}).get("lat") is None
    good = ok(check_in(book(make_ticket(mm)["id"])["id"], 14.5, 121.0, accuracy=15))["checkin"]
    assert good["pin_set"] is True and good["warning"] is None
    pinned = MONGO.customers.find_one({"code": code})
    assert (pinned["lat"], pinned["lng"], pinned["pin_source"]) == (14.5, 121.0, "service_checkin")


# --- EXP-03: petty cash custodian picker and who may count ------------------------------------------------------

def test_exp03_people_search_is_finance_only_and_fund_needs_an_active_staff_custodian():
    qa_name = ok(requests.get(f"{BASE}/auth/me", headers=h("qa")))["user"]["name"]  # seeded name changes with demo resets
    found = ok(requests.get(f"{BASE}/expenses/people", headers=h("finance"), params={"q": qa_name}))["items"]
    assert any(p["id"] == "usr_qa" and p["name"] == qa_name for p in found)
    assert all(set(p) == {"id", "name", "email", "department"} for p in found)
    assert ok(requests.get(f"{BASE}/expenses/people", headers=h("finance"),
                           params={"q": "portal.purchasing"}))["items"] == []  # customer users are not staff
    assert requests.get(f"{BASE}/expenses/people", headers=h("qa")).status_code == 403
    body = {"name": f"Test fund {uuid.uuid4().hex[:6]}", "company_id": "JBE-PH", "float_minor": 100_000}
    assert requests.post(f"{BASE}/expenses/funds", headers=h("finance"),
                         json={**body, "custodian_user_id": "usr_nobody"}).status_code == 404
    fund = ok(requests.post(f"{BASE}/expenses/funds", headers=h("finance"), json={**body, "custodian_user_id": "usr_qa"}))
    assert requests.post(f"{BASE}/expenses/funds/{fund['id']}/count", headers=h("ceo"),
                         json={"counted_minor": 100_000}).status_code == 403
    ok(requests.post(f"{BASE}/expenses/funds/{fund['id']}/count", headers=h("qa"), json={"counted_minor": 100_000}))


# --- TMS-03: unlinking a Teams account un-verifies its conversations ---------------------------------------------

def test_tms03_unlink_teams_unverifies_the_conversation_and_the_sender():
    from test_support import conv, linked_client, say
    sender, chat, info = linked_client()
    assert conv(info["conversation_id"])["client"]["contact_id"] == info["id"]
    ok(requests.post(f"{BASE}/support/contacts/{info['id']}/unlink-teams", headers=h("service")))
    assert conv(info["conversation_id"])["client"] is None
    contacts = ok(requests.get(f"{BASE}/support/contacts", headers=h("service"), params={"q": info["name"]}))["items"]
    assert not next(c for c in contacts if c["id"] == info["id"])["teams_linked"]
    assert say(sender, "Where is my order?", chat_id=chat)["result"]["outcome"] == "unmatched"
    assert ok(requests.get(f"{BASE}/support/metrics", headers=h("service")))["mode"] == "mock"  # gates the simulator


# --- CSX-02: staff invite a portal user directly -----------------------------------------------------------------

def test_csx02_staff_invite_portal_user_on_an_approved_domain():
    sm = h("salesmgr")
    cust = ok(requests.post(f"{BASE}/customers", headers=sm, json={
        "name": f"Invite Test {uuid.uuid4().hex[:6]}", "company_id": "JBE-PH", "country": "PH"}))
    dom = f"inv-{uuid.uuid4().hex[:8]}.example"
    url = f"{BASE}/portal/admin/customers/{cust['code']}/invite"
    body = {"name": "Ivy Engineer", "email": f"Ivy@{dom}", "portal_role": "engineer"}
    assert requests.post(url, headers=sm, json=body).status_code == 409  # no approved domain yet
    ok(requests.put(f"{BASE}/portal/admin/customers/{cust['code']}/domains", headers=sm, json={"domains": [dom]}))
    assert requests.post(url, headers=sm, json={**body, "email": "ivy@elsewhere.example"}).status_code == 409
    assert requests.post(url, headers=sm, json={**body, "portal_role": "boss"}).status_code == 400
    assert requests.post(url, headers=h("qa"), json=body).status_code == 403
    assert requests.post(url, headers=h("hr"), json=body).status_code == 403  # no sales access
    res = ok(requests.post(url, headers=sm, json=body))
    assert res["user"]["email"] == f"ivy@{dom}" and res["user"]["portal_role"] == "engineer" and res["user"]["invited"]
    assert requests.post(url, headers=sm, json=body).status_code == 409  # already has a portal account
    mail = ok(requests.get(f"{BASE}/portal/admin/mock/invite-mail", headers=sm, params={"email": f"ivy@{dom}"}))
    assert "/portal/set-password?token=" in mail["link"]
    log = ok(requests.get(f"{BASE}/admin/audit", headers=h("admin"),
                          params={"entity": "user", "entity_id": res["user"]["id"], "limit": 5}))["items"]
    assert {"portal.user_invited", "portal.invite_sent"} <= {e["action"] for e in log}
