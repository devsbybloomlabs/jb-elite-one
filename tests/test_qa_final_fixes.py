"""Final regression QA fixes (P6-P10). Feature IDs in the test names."""

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq
from test_portal import MONGO, P, invite_token, new_customer, onboard, pending, request_access

PW = "Portal!Pass2026"


# ---------- CSX-02/03: a deactivated portal user can't come back through an old invite link ----------

def _invited(code: str, dom: str, approver: dict | None = None) -> tuple[str, str, str]:
    """Request + approval (staff or the customer's admin), no password yet. Returns (user_id, email, token)."""
    email = f"{uniq('u').lower()}@{dom}"
    assert request_access(email).status_code == 202
    req = pending(email)
    url = f"{P}/requests/{req['_id']}/approve" if approver else f"{P}/admin/requests/{req['_id']}/approve"
    res = ok(requests.post(url, headers=approver or h("salesmgr"), json={"portal_role": "engineer"}))
    return res["user"]["id"], email, invite_token(email)


def _set_pw(token: str) -> requests.Response:
    return requests.post(f"{P}/set-password", json={"token": token, "password": PW})


def test_csx02_csx03_staff_deactivating_invited_user_kills_the_link():
    code, dom = new_customer()
    uid, email, token = _invited(code, dom)
    out = ok(requests.put(f"{P}/admin/users/{uid}", headers=h("salesmgr"), json={"active": False}))
    assert out["active"] is False and out["deactivated"] is True
    assert MONGO.portal_invites.count_documents({"user_id": uid, "used_at": None, "revoked": {"$ne": True}}) == 0
    r = _set_pw(token)
    assert r.status_code == 400, r.text
    u = MONGO.users.find_one({"_id": uid})
    assert not u["active"] and not u.get("password_hash")
    # reactivation is only through a fresh invite from an admin
    assert requests.put(f"{P}/admin/users/{uid}", headers=h("salesmgr"), json={"active": True}).status_code == 400
    ok(requests.post(f"{P}/admin/users/{uid}/resend-invite", headers=h("salesmgr")))
    s = ok(_set_pw(invite_token(email)))
    assert s["user"]["active"] is True and s["user"]["deactivated"] is False


def test_csx02_csx03_customer_admin_deactivation_paths():
    code, dom = new_customer()
    adm, _, _ = onboard(code, dom, "admin")
    # an invited colleague the customer admin switches off
    uid, email, token = _invited(code, dom, approver=adm)
    ok(requests.put(f"{P}/users/{uid}", headers=adm, json={"active": False}))
    assert _set_pw(token).status_code == 400
    assert not MONGO.users.find_one({"_id": uid})["active"]
    # an active colleague who was deactivated can't sign in again, and a leftover open invite can't flip them back
    eng, eng_id, eng_email = onboard(code, dom, "engineer", approver=adm)
    MONGO.portal_invites.insert_one({"_id": f"pinv-{uniq()}", "token_hash": uniq("x"), "user_id": eng_id, "used_at": None,
                                     "email": eng_email, "customer_code": code})
    ok(requests.put(f"{P}/users/{eng_id}", headers=adm, json={"active": False}))
    assert requests.get(f"{P}/me", headers=eng).status_code == 401
    assert MONGO.portal_invites.count_documents({"user_id": eng_id, "used_at": None, "revoked": {"$ne": True}}) == 0
    assert requests.post(f"{P}/login", json={"email": eng_email, "password": PW}).status_code in (400, 401)
    # the customer admin reactivates: they sign in again
    ok(requests.put(f"{P}/users/{eng_id}", headers=adm, json={"active": True}))
    assert requests.post(f"{P}/login", json={"email": eng_email, "password": PW}).status_code == 200
    # the deactivated invitee comes back only through the admin's re-invite
    ok(requests.post(f"{P}/users/{uid}/resend-invite", headers=adm))
    assert ok(_set_pw(invite_token(email)))["user"]["active"] is True


# ---------- TMS-03: a deactivated contact loses verified Teams access ----------

def test_tms03_deactivated_contact_comes_back_unmatched():
    from test_support import conv, say
    code = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),  # own customer: seeded ones keep active contacts
                            json={"name": f"Teams Leaver Co {uniq()}", "company_id": "JBE-PH", "country": "PH"}))["code"]
    con = ok(requests.post(f"{BASE}/customers/{code}/contacts", headers=h("salesmgr"),
                           json={"name": f"Teams Leaver {uniq()}", "email": f"{uniq('tl').lower()}@example.com"}))
    sender = uniq("aad").lower()
    first = say(sender, "Hello")
    ok(requests.post(f"{BASE}/support/conversations/{first['conversation_id']}/link-contact", headers=h("service"),
                     json={"contact_id": con["id"]}))
    assert conv(first["conversation_id"])["client"]["contact_id"] == con["id"]
    ok(requests.patch(f"{BASE}/contacts/{con['id']}", headers=h("salesmgr"), json={"active": False}))
    assert conv(first["conversation_id"])["client"] is None
    r = say(sender, "Where is my order?", chat_id=first["chat_id"])
    assert r["result"]["outcome"] in ("unmatched", "waiting_staff")
    assert MONGO.support_conversations.find_one({"_id": r["conversation_id"]})["client"] is None
    assert conv(r["conversation_id"])["client"] is None
    # an inactive contact can't be linked again
    r = requests.post(f"{BASE}/support/conversations/{first['conversation_id']}/link-contact", headers=h("service"),
                      json={"contact_id": con["id"]})
    assert r.status_code == 409


def test_tms03_contact_of_inactive_customer_is_not_matched():
    from test_support import say
    from test_portal import MONGO as M
    c = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                         json={"name": f"Teams Gone {uniq()}", "company_id": "JBE-PH", "country": "PH"}))
    con = ok(requests.post(f"{BASE}/customers/{c['code']}/contacts", headers=h("salesmgr"),
                           json={"name": f"Gone Contact {uniq()}", "email": f"{uniq('g').lower()}@example.com"}))
    sender = uniq("aad").lower()
    first = say(sender, "Hello")
    ok(requests.post(f"{BASE}/support/conversations/{first['conversation_id']}/link-contact", headers=h("service"),
                     json={"contact_id": con["id"]}))
    M.customers.update_one({"code": c["code"]}, {"$set": {"active": False}})
    r = say(sender, "Show my orders", chat_id=first["chat_id"])
    assert r["result"]["outcome"] in ("unmatched", "waiting_staff")
    assert MONGO.support_conversations.find_one({"_id": r["conversation_id"]})["client"] is None


# ---------- MKT-04 / PLT-08: public dev webhook secrets ----------

def test_plt08_mkt04_startup_refuses_dev_webhook_secrets_in_every_mode():
    from app.core.startup_checks import problems, webhook_warnings
    strong = "x" * 48
    for env in ({}, {"BLOOM_MODE": "mock", "M365_MODE": "mock"},
                {"BLOOM_WEBHOOK_SECRET": "jb-dev-bloom-secret", "TEAMS_CLIENT_STATE": "y" * 32},
                {"BLOOM_WEBHOOK_SECRET": "z" * 32, "TEAMS_CLIENT_STATE": "jb-dev-client-state"}):
        assert problems(jwt_secret=strong, demo_login=False, env=env), env
        assert not problems(jwt_secret=strong, demo_login=True, env=env), "local dev and demos still start"
        assert webhook_warnings(env), "dev secrets are warned about in every mode"
    good = {"BLOOM_WEBHOOK_SECRET": "z" * 32, "TEAMS_CLIENT_STATE": "y" * 32}
    assert not problems(jwt_secret=strong, demo_login=False, env=good) and not webhook_warnings(good)


def test_mkt04_plt08_webhooks_refuse_dev_secret_without_demo_login(monkeypatch):
    import asyncio
    import json as _json
    from fastapi import HTTPException
    from app.core import audit, config
    from app.integrations.bloom.base import sign
    from app.modules.marketing import sync
    monkeypatch.delenv("BLOOM_WEBHOOK_SECRET", raising=False)
    monkeypatch.setattr(config, "DEMO_LOGIN", False)

    async def _no_log(*a, **k):
        return None
    monkeypatch.setattr(audit, "log", _no_log)
    body = _json.dumps({"event_id": uniq("ev"), "type": "lead.created", "timestamp": 0, "data": {}}).encode()
    loop = asyncio.new_event_loop()  # own loop, so the process-wide current loop is left alone
    try:
        loop.run_until_complete(sync.process(body, sign(body)))
        raise AssertionError("a forged event signed with the public dev secret was accepted")
    except HTTPException as e:
        assert e.status_code == 401
    finally:
        loop.close()


def test_mkt04_dev_secret_still_works_on_demo_hosts():
    """The suite runs with DEMO_LOGIN=true: the mock Bloom webhook keeps accepting dev-signed events there."""
    import json as _json
    from app.integrations.bloom.base import sign
    import time
    body = _json.dumps({"event_id": uniq("ev"), "type": "credits.used", "timestamp": int(time.time()),
                        "data": {"product": "bloomengage", "credits": 1}}).encode()
    r = requests.post(f"{BASE}/marketing/bloom/webhook", data=body,
                      headers={"Content-Type": "application/json", "X-Bloom-Signature": sign(body)})
    assert r.status_code != 401, r.text


# ---------- TMS-03: the verify-sender contact search runs on the server ----------

def test_tms03_contact_search_matches_customer_name_and_skips_inactive():
    c = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                         json={"name": f"Zephyr Verify {uniq()}", "company_id": "JBE-PH", "country": "PH"}))
    live = ok(requests.post(f"{BASE}/customers/{c['code']}/contacts", headers=h("salesmgr"),
                            json={"name": f"Live {uniq()}", "email": f"{uniq('l').lower()}@example.com"}))
    gone = ok(requests.post(f"{BASE}/customers/{c['code']}/contacts", headers=h("salesmgr"),
                            json={"name": f"Gone {uniq()}", "email": f"{uniq('g').lower()}@example.com"}))
    ok(requests.patch(f"{BASE}/contacts/{gone['id']}", headers=h("salesmgr"), json={"active": False}))
    rows = ok(requests.get(f"{BASE}/support/contacts", headers=h("service"), params={"q": c["name"]}))["items"]
    ids = {r["id"] for r in rows}
    assert live["id"] in ids and gone["id"] not in ids
    assert all(r["customer_name"] for r in rows)
    # by customer code and by contact email too, and the page size is bounded
    assert live["id"] in {r["id"] for r in ok(requests.get(f"{BASE}/support/contacts", headers=h("service"),
                                                            params={"q": c["code"]}))["items"]}
    assert live["id"] in {r["id"] for r in ok(requests.get(f"{BASE}/support/contacts", headers=h("service"),
                                                            params={"q": live["email"]}))["items"]}
    assert len(ok(requests.get(f"{BASE}/support/contacts", headers=h("service")))["items"]) <= 30
    assert requests.get(f"{BASE}/support/contacts", headers=h("service"), params={"limit": 1000}).status_code == 422


def test_com02_tms03_deactivated_contact_email_and_phone_are_not_known_senders():
    from test_comms import inbound
    phone = "+63 917 " + uniq("")[-7:].replace("-", "")
    digits = "".join(ch for ch in phone if ch.isdigit())
    code = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                            json={"name": f"Left Co {uniq()}", "company_id": "JBE-PH", "country": "PH"}))["code"]
    con = ok(requests.post(f"{BASE}/customers/{code}/contacts", headers=h("salesmgr"),
                           json={"name": f"Left Company {uniq()}", "email": f"{uniq('left').lower()}@example.com",
                                 "phone": phone}))
    assert inbound(from_email=con["email"], subject=f"Hi {uniq()}", body="Hello")["sender"]["type"] == "customer"
    ok(requests.patch(f"{BASE}/contacts/{con['id']}", headers=h("salesmgr"), json={"active": False}))
    msg = inbound(from_email=con["email"], subject=f"RFQ {uniq()}",
                  body="Hello, please quote 10 pcs SKT-QFN-55. Thank you")
    assert msg["sender"]["type"] != "customer" and msg["sender"].get("customer_code") is None
    assert not (msg.get("links") or {}).get("quotation_id"), "no quote drafted for a deactivated contact"
    by_phone = inbound(channel="viber", from_email=phone, body="Hi, where is my order?")
    assert by_phone["sender"].get("contact_id") != con["id"], digits


# ---------- MOB-06: points only while clocked in, never on shift hours alone ----------

def test_mob06_no_clock_in_keeps_no_points_and_clock_out_ends_the_window():
    from datetime import datetime as dt, timedelta
    from test_mobile_api import TZ, _clear_day, _local, _past_workday, clocked, uid_of
    rep = uid_of("rep.ph")
    ok(requests.post(f"{BASE}/location/consent", headers=h("rep.ph"), json={"granted": True}))
    day = _past_workday(1)  # inside the 30-day retention
    MONGO.location_consents.update_one({"user_id": rep}, {"$set": {"at": dt(day.year, day.month, day.day, tzinfo=TZ) - timedelta(days=1)}})
    emp = MONGO.employees.find_one({"user_id": rep}, {"_id": 1})
    key = {"employee_id": emp["_id"], "date": day.isoformat()}
    saved = MONGO.attendance.find_one(key)
    MONGO.attendance.delete_one(key)
    try:
        _clear_day(rep, day)
        pts = {"points": [{"lat": 14.51, "lng": 121.0, "accuracy_m": 9, "at": _local(day, 10, m)} for m in (0, 10)]}
        assert ok(requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=pts)) == {"stored": 0, "dropped": 2}
    finally:
        if saved:
            MONGO.attendance.insert_one(saved)
    _clear_day(rep, day)
    with clocked(rep, day, time_in=(9, 0), time_out=(12, 0)):
        pts = {"points": [{"lat": 14.52, "lng": 121.0, "accuracy_m": 9, "at": _local(day, hh, 0)} for hh in (8, 10, 16)]}
        assert ok(requests.post(f"{BASE}/location/pings", headers=h("rep.ph"), json=pts)) == {"stored": 1, "dropped": 2}


# ---------- SUP-04: the dispatch how-to shows the Dispatch card, not My jobs ----------

def test_sup04_dispatch_section_shows_the_dispatch_screenshot():
    import re
    g = ok(requests.get(f"{BASE}/help/guides/service", headers=h("qa")))
    body = g["markdown"]
    section = body.split("## How to dispatch an engineer", 1)[1].split("\n## ", 1)[0]
    imgs = re.findall(r"!\[([^\]]*)\]\(img/([^)]+)\)", section)
    assert imgs and all("My jobs" not in alt for alt, _ in imgs), imgs
    assert any("Dispatch" in alt for alt, _ in imgs)
    for _, name in imgs:
        r = requests.get(f"{BASE}/help/img/{name}", headers=h("qa"))
        assert r.status_code == 200 and len(r.content) < 120_000, (name, len(r.content))


# ---------- PLT-03: the feature_flags rule says what it really does ----------

def test_plt03_feature_flags_description_mentions_the_api():
    rule = MONGO.rules.find_one({"_id": "feature_flags"})
    assert "API" in rule["description"] and "only" not in rule["description"].split(":")[0]


# ---------- SVC-05: check-in distances read in km above 1000 m ----------

def test_svc05_check_in_distance_format():
    from app.modules.service.workorders import fmt_distance
    assert fmt_distance(850) == "850 m" and fmt_distance(999.4) == "999 m" and fmt_distance(999.6) == "1.0 km"
    assert fmt_distance(2_430) == "2.4 km" and fmt_distance(25_430) == "25 km"


def test_mob03_my_jobs_reports_totals_beside_the_capped_lists():
    r = ok(requests.get(f"{BASE}/service/me/jobs", headers=h("fse.ph")))
    assert r["work_orders_total"] >= len(r["work_orders"]) and r["tickets_total"] >= len(r["tickets"])


# ---------- CEO-08: a report needs view on its source module, not only dashboard export ----------

def test_ceo08_report_access_follows_the_source_module_per_role():
    expect = {
        "ceo": {"sales_by_period", "pipeline_forecast", "receivables_aging", "service_performance",
                "supplier_performance", "kpi_commissions"},
        "finance": {"receivables_aging"},
        "salesmgr": {"sales_by_period", "pipeline_forecast"},
    }
    for who, must in expect.items():
        keys = {x["key"] for x in ok(requests.get(f"{BASE}/dashboard/reports", headers=h(who)))["items"]}
        assert must <= keys, (who, keys)
    fin = {x["key"] for x in ok(requests.get(f"{BASE}/dashboard/reports", headers=h("finance")))["items"]}
    assert not fin & {"sales_by_period", "pipeline_forecast"}, fin
    for key in ("pipeline_forecast", "sales_by_period"):
        assert requests.get(f"{BASE}/dashboard/reports/{key}", headers=h("finance"),
                            params={"format": "csv"}).status_code == 403
        assert requests.get(f"{BASE}/dashboard/reports/{key}", headers=h("ceo"),
                            params={"format": "csv"}).status_code == 200
    sm = {x["key"] for x in ok(requests.get(f"{BASE}/dashboard/reports", headers=h("salesmgr")))["items"]}
    assert "receivables_aging" not in sm
