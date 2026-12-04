"""P6 service operations: SVC-05 work orders, scheduling and GPS check-in, SVC-06 after-work reports and the digest,
SVC-07 repair KPIs and exports, SVC-08 SLA monitoring, SVC-09 preventive maintenance, SVC-10 contract renewals and
SVC-11 parts quotations before PM. Each test makes its own machine (installed_equipment row) and tickets so it doesn't
depend on seed counts."""

import base64
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok, run_job

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC")
TODAY = date.today()
S = "/service"


def mgr():
    return h("service")


def fse():
    return h("fse.ph")


def ph_customer() -> dict:
    return MONGO.customers.find_one({"company_id": "JBE-PH", "lat": {"$ne": None}, "code": {"$regex": "^CUS-"}},
                                    sort=[("code", 1)])


def new_machine(cust: dict | None = None, model: str = "Test handler TH-5800") -> dict:
    cust = cust or ph_customer()
    serial = f"TST-{uuid.uuid4().hex[:8].upper()}"
    MONGO.installed_equipment.insert_one({"_id": f"eqp_{uuid.uuid4().hex[:16]}", "serial_no": serial,
                                          "customer_code": cust["code"], "company_id": cust["company_id"],
                                          "model": model, "install_date": "2024-01-10", "site": "Test line",
                                          "created_at": datetime.now(timezone.utc), "test": True})
    return {"serial_no": serial, "customer": cust, "model": model}


def make_ticket(m: dict, priority: str = "normal", subject: str = "Handler jams on lane 2") -> dict:
    """Through Agent A's POST /service/tickets when it exists; otherwise a minimal ticket row."""
    r = requests.post(f"{BASE}{S}/tickets", headers=mgr(), json={
        "customer_code": m["customer"]["code"], "serial_no": m["serial_no"], "subject": subject,
        "description": "Jam alarm every few hundred units", "priority": priority, "source": "staff"})
    if r.status_code in (404, 405):
        tid = f"tkt_{uuid.uuid4().hex[:16]}"
        MONGO.tickets.insert_one({"_id": tid, "number": f"TK-TEST-{tid[-6:]}", "customer_code": m["customer"]["code"],
                                  "customer_name": m["customer"]["name"], "company_id": m["customer"]["company_id"],
                                  "subject": subject, "description": "test", "priority": priority, "status": "open",
                                  "source": "staff", "serial_no": m["serial_no"],
                                  "machine": {"serial_no": m["serial_no"], "model": m["model"]},
                                  "created_at": datetime.now(timezone.utc), "assigned_to": None, "reopen_count": 0,
                                  "events": [], "notes": []})
        return MONGO.tickets.find_one({"_id": tid}) | {"id": tid}
    return ok(r)


def book(ticket_id: str, engineer="usr_fse_ph", days=0, who=None, **kw) -> dict:
    start = datetime.combine(TODAY + timedelta(days=days), datetime.min.time()).replace(hour=9)
    return ok(requests.post(f"{BASE}{S}/work-orders", headers=who or mgr(), json={
        "ticket_id": ticket_id, "type": kw.pop("type", "repair"), "engineer_id": engineer,
        "scheduled_start": start.isoformat(), "scheduled_end": (start + timedelta(hours=3)).isoformat(), **kw}))


def check_in(wid: str, lat: float, lng: float, who=None, accuracy=10):
    return requests.post(f"{BASE}{S}/work-orders/{wid}/check-in", headers=who or fse(),
                         files={"photo": ("arrival.png", PNG, "image/png")},
                         data={"lat": lat, "lng": lng, "accuracy_m": accuracy})


def report(wid: str, fixed=True, who=None, **kw):
    body = {"findings": "Vacuum pad worn", "actions": "Replaced pad, ran 500 cycles", "severity": "minor",
            "parts_used": [{"sku": "SPR-VAC-PAD", "qty": 1}], "fixed": fixed, "customer_signoff_name": "J. Cruz",
            **({} if fixed else {"follow_up": "Order a new controller board"}), **kw}
    return requests.post(f"{BASE}{S}/work-orders/{wid}/report", headers=who or fse(), json=body)


def ticket(tid: str) -> dict:
    return MONGO.tickets.find_one({"_id": tid})


def on_site(m=None, priority="normal"):
    m = m or new_machine()
    t = make_ticket(m, priority)
    wo = book(t["id"])
    c = m["customer"]
    ok(check_in(wo["id"], c["lat"], c["lng"]))
    return m, t, wo


def set_rule(key: str, value):
    admin = h("admin")
    old = ok(requests.get(f"{BASE}/admin/rules/{key}", headers=admin))["value"]
    ok(requests.put(f"{BASE}/admin/rules/{key}", headers=admin, json={"value": value, "reason": "test"}))
    return old


# ---- SVC-05 work orders and scheduling -------------------------------------------------------------------------

def test_svc05_work_order_assigns_ticket_and_engineer_sees_only_own():
    m = new_machine()
    t = make_ticket(m)
    wo = book(t["id"], days=1, notes="Bring spare pads")
    assert wo["number"].startswith("WO-PH-") and wo["status"] == "scheduled"
    assert wo["engineer"]["id"] == "usr_fse_ph" and wo["serial_no"] == m["serial_no"]
    tk = ticket(t["id"])
    assert tk["assigned_to"]["id"] == "usr_fse_ph" and tk["status"] == "assigned" and wo["id"] in tk["work_order_ids"]
    mine = ok(requests.get(f"{BASE}{S}/work-orders", headers=fse(), params={"ticket_id": t["id"]}))
    assert [w["id"] for w in mine["items"]] == [wo["id"]]
    assert ok(requests.get(f"{BASE}{S}/work-orders/{wo['id']}", headers=fse()))["customer"]["code"] == m["customer"]["code"]
    # the Thai engineer can't see it
    assert requests.get(f"{BASE}{S}/work-orders/{wo['id']}", headers=h("fse.th")).status_code == 404
    th = ok(requests.get(f"{BASE}{S}/work-orders", headers=h("fse.th"), params={"ticket_id": t["id"]}))
    assert th["total"] == 0


def test_svc05_engineer_booking_rules_and_validation():
    m = new_machine()
    t = make_ticket(m)
    # an engineer can't book a ticket that isn't theirs, nor book someone else
    r = requests.post(f"{BASE}{S}/work-orders", headers=fse(), json={
        "ticket_id": t["id"], "engineer_id": "usr_fse_ph", "scheduled_start": f"{TODAY}T09:00:00"})
    assert r.status_code == 404
    r = requests.post(f"{BASE}{S}/work-orders", headers=mgr(), json={
        "ticket_id": t["id"], "engineer_id": "usr_fse_th", "scheduled_start": f"{TODAY}T09:00:00"})
    assert r.status_code == 400  # Thai engineer doesn't cover JBE-PH
    r = requests.post(f"{BASE}{S}/work-orders", headers=mgr(), json={
        "ticket_id": t["id"], "engineer_id": "usr_fse_ph", "scheduled_start": f"{TODAY}T12:00:00",
        "scheduled_end": f"{TODAY}T09:00:00"})
    assert r.status_code == 400
    book(t["id"])  # assigns the ticket to fse.ph
    r = requests.post(f"{BASE}{S}/work-orders", headers=fse(), json={
        "ticket_id": t["id"], "engineer_id": "usr_svcmgr", "scheduled_start": f"{TODAY}T09:00:00"})
    assert r.status_code == 403
    own = ok(requests.post(f"{BASE}{S}/work-orders", headers=fse(), json={
        "ticket_id": t["id"], "engineer_id": "usr_fse_ph", "scheduled_start": f"{TODAY}T14:00:00"}))
    assert own["status"] == "scheduled"


def test_svc05_reschedule_and_cancel_are_manager_only():
    m = new_machine()
    t = make_ticket(m)
    wo = book(t["id"], days=2)
    new_start = datetime.combine(TODAY + timedelta(days=3), datetime.min.time()).replace(hour=13)
    assert requests.patch(f"{BASE}{S}/work-orders/{wo['id']}", headers=fse(),
                          json={"scheduled_start": new_start.isoformat()}).status_code == 403
    d = ok(requests.patch(f"{BASE}{S}/work-orders/{wo['id']}", headers=mgr(),
                          json={"scheduled_start": new_start.isoformat()}))
    assert d["scheduled_start"].startswith((TODAY + timedelta(days=3)).isoformat()[:8])
    assert requests.post(f"{BASE}{S}/work-orders/{wo['id']}/cancel", headers=fse(),
                         json={"reason": "no longer needed"}).status_code == 403
    d = ok(requests.post(f"{BASE}{S}/work-orders/{wo['id']}/cancel", headers=mgr(), json={"reason": "Customer postponed"}))
    assert d["status"] == "cancelled"
    assert requests.patch(f"{BASE}{S}/work-orders/{wo['id']}", headers=mgr(),
                          json={"notes": "x"}).status_code == 409
    assert requests.post(f"{BASE}{S}/work-orders/{wo['id']}/cancel", headers=mgr(),
                         json={"reason": "again"}).status_code == 409


def test_svc05_schedule_rows_per_engineer_per_day():
    m = new_machine()
    t = make_ticket(m)
    wo = book(t["id"], days=1)
    day = (TODAY + timedelta(days=1)).isoformat()
    s = ok(requests.get(f"{BASE}{S}/schedule", headers=mgr(), params={"from": TODAY.isoformat(),
                                                                      "to": (TODAY + timedelta(days=6)).isoformat()}))
    assert len(s["days"]) == 7 and any(e["id"] == "usr_fse_ph" for e in s["engineers"])
    row = next(r for r in s["rows"] if r["engineer_id"] == "usr_fse_ph" and r["date"] == day)
    assert wo["id"] in [w["id"] for w in row["work_orders"]] and row["booked_hours"] >= 3
    mine = ok(requests.get(f"{BASE}{S}/schedule", headers=fse(), params={"from": TODAY.isoformat()}))
    assert {r["engineer_id"] for r in mine["rows"]} <= {"usr_fse_ph"}
    assert [e["id"] for e in mine["engineers"]] == ["usr_fse_ph"]
    assert requests.get(f"{BASE}{S}/schedule", headers=mgr(), params={"from": "2026-01-01", "to": "2026-12-31"}).status_code == 400


def test_svc05_checkin_in_radius_puts_engineer_on_site_and_ticket_in_progress():
    m = new_machine()
    t = make_ticket(m)
    wo = book(t["id"])
    c = m["customer"]
    assert check_in(wo["id"], c["lat"], c["lng"], who=mgr()).status_code == 403  # only the WO's engineer
    d = ok(check_in(wo["id"], c["lat"] + 0.001, c["lng"]))  # ~110 m away
    assert d["status"] == "on_site" and d["checkin"]["in_radius"] is True and d["checkin"]["distance_m"] < 200
    assert d["checkin"]["photo"]["content_type"] == "image/png" and d["repair_start"]
    tk = ticket(t["id"])
    assert tk["status"] == "in_progress" and tk["started_at"] and tk["first_response_at"]
    assert MONGO.engineer_positions.find_one({"work_order_id": wo["id"], "source": "checkin"})
    assert check_in(wo["id"], c["lat"], c["lng"]).status_code == 409


def test_svc05_checkin_out_of_radius_is_flagged():
    m = new_machine()
    t = make_ticket(m)
    wo = book(t["id"])
    c = m["customer"]
    d = ok(check_in(wo["id"], c["lat"] + 0.05, c["lng"], accuracy=500))  # ~5.5 km; accuracy slack capped at 100 m
    assert d["status"] == "on_site" and d["checkin"]["in_radius"] is False and d["checkin"]["distance_m"] > 5000
    bad = requests.post(f"{BASE}{S}/work-orders/{book(t['id'])['id']}/check-in", headers=fse(),
                        files={"photo": ("x.png", b"notreallypng", "image/png")},
                        data={"lat": c["lat"], "lng": c["lng"]})
    assert bad.status_code == 415


# ---- SVC-06 after-work reports ---------------------------------------------------------------------------------

def test_svc06_fixed_report_resolves_ticket_first_time_fix_and_moves_pm():
    m, t, wo = on_site()
    r = ok(report(wo["id"], root_cause="Wear"))
    assert r["number"].startswith("SR-PH-") and r["fixed"] is True and r["digest_date"] == TODAY.isoformat()
    assert r["parts_used"][0]["sku"] == "SPR-VAC-PAD" and r["duration_minutes"] >= 0
    tk = ticket(t["id"])
    assert tk["status"] == "resolved" and tk["first_time_fix"] is True and tk["resolved_at"] and r["id"] in tk["report_ids"]
    w = ok(requests.get(f"{BASE}{S}/work-orders/{wo['id']}", headers=fse()))
    assert w["status"] == "completed" and w["report"]["id"] == r["id"]
    pm = MONGO.pm_schedules.find_one({"serial_no": m["serial_no"]})
    assert pm["last_done"] == TODAY.isoformat()
    assert pm["next_due"] == (TODAY + timedelta(days=pm["interval_days"])).isoformat()
    # only once
    assert report(wo["id"]).status_code == 409
    got = ok(requests.get(f"{BASE}{S}/reports", headers=fse(), params={"ticket_id": t["id"]}))
    assert [x["id"] for x in got["items"]] == [r["id"]]
    assert requests.get(f"{BASE}{S}/reports/{r['id']}", headers=h("fse.th")).status_code == 404
    ph = ok(requests.post(f"{BASE}{S}/work-orders/{wo['id']}/report/photos", headers=fse(),
                          files={"photo": ("after.png", PNG, "image/png")}))
    assert len(ph["photos"]) == 1


def test_svc06_not_fixed_needs_follow_up_and_second_visit_is_not_first_time_fix():
    m, t, wo = on_site()
    r = report(wo["id"], fixed=False, follow_up=None)
    assert r.status_code == 422  # follow-up required when not fixed
    ok(report(wo["id"], fixed=False))
    tk = ticket(t["id"])
    assert tk["status"] == "in_progress" and tk["needs_follow_up"]["note"] and tk["first_time_fix"] is False
    assert not MONGO.pm_schedules.find_one({"serial_no": m["serial_no"]})
    wo2 = book(t["id"], days=0)
    assert "needs_follow_up" not in ticket(t["id"])
    ok(check_in(wo2["id"], m["customer"]["lat"], m["customer"]["lng"]))
    ok(report(wo2["id"]))
    tk = ticket(t["id"])
    assert tk["status"] == "resolved" and tk["first_time_fix"] is False


def test_svc06_concurrent_double_submit_files_one_report():
    m, t, wo = on_site()
    with ThreadPoolExecutor(6) as ex:
        codes = sorted(r.status_code for r in ex.map(lambda _: report(wo["id"]), range(6)))
    assert codes.count(200) == 1 and set(codes) == {200, 409}, codes
    assert MONGO.service_reports.count_documents({"work_order_id": wo["id"]}) == 1


def test_svc06_report_validation_and_permissions():
    m, t, wo = on_site()
    assert report(wo["id"], parts_used=[{"sku": "NO-SUCH-SKU", "qty": 1}]).status_code == 400
    assert report(wo["id"], parts_used=[{"sku": "SPR-VAC-PAD", "qty": 1}, {"sku": "SPR-VAC-PAD", "qty": 2}]).status_code == 400
    assert report(wo["id"], who=h("fse.th")).status_code == 404
    future = (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat()
    assert report(wo["id"], repair_end=future).status_code == 400
    assert requests.post(f"{BASE}{S}/work-orders/{wo['id']}/report/photos", headers=fse(),
                         files={"photo": ("a.png", PNG, "image/png")}).status_code == 409  # report first
    # a manager may file for the engineer
    assert ok(report(wo["id"], who=mgr()))["filed_by"]["id"] == "usr_svcmgr"


def test_svc06_digest_and_dashboard_show_todays_reports():
    m, t, wo = on_site()
    r = ok(report(wo["id"]))
    d = ok(requests.get(f"{BASE}/dashboard", headers=h("ceo")))
    assert isinstance(d["service_open_tickets"], int) and isinstance(d["service_sla_at_risk"], int)
    assert len(d["service_reports_today"]) <= 10
    today = ok(requests.get(f"{BASE}{S}/reports", headers=mgr(), params={"date": TODAY.isoformat()}))
    assert r["id"] in [x["id"] for x in today["items"]]
    if len(today["items"]) <= 10 or today["items"][0]["id"] == r["id"]:
        item = next(x for x in d["service_reports_today"] if x["id"] == r["id"])
        assert item["fixed"] is True and item["serial_no"] == m["serial_no"] and item["summary"]
    # dashboard users without service access don't get the service block
    fin = requests.get(f"{BASE}/dashboard", headers=h("finance"))
    if fin.status_code == 200:
        assert "service_reports_today" not in fin.json()


# ---- SVC-07 repair KPIs and exports -----------------------------------------------------------------------------

def test_svc07_metrics_summary_by_engineer_and_repeat_failures():
    m, t, wo = on_site()
    ok(report(wo["id"]))
    t2 = make_ticket(m, subject="Jams again on lane 2")  # same machine, right after the fix: a repeat failure
    res = ok(requests.get(f"{BASE}{S}/metrics", headers=mgr(), params={"from": TODAY.isoformat(), "to": TODAY.isoformat()}))
    s = res["summary"]
    for k in ("tickets", "resolved", "response_minutes", "resolution_hours", "repair_hours", "first_time_fix_pct",
              "repeat_failures", "sla_breaches", "sla_met_pct"):
        assert k in s
    assert s["tickets"] >= 2 and s["resolved"] >= 1 and s["first_time_fix_pct"] is not None
    rep = next(r for r in res["repeat_failures"] if r["serial_no"] == m["serial_no"])
    assert rep["count"] == 1 and set(rep["ticket_numbers"]) == {t["number"], t2["number"]}
    assert rep["customer_name"] == m["customer"]["name"] and rep["model"] == m["model"]
    eng = next(e for e in res["by_engineer"] if e["user_id"] == "usr_fse_ph")
    assert eng["jobs_completed"] >= 1 and eng["resolved"] >= 1 and eng["repair_hours"] is not None
    assert eng["jobs_per_day"] > 0 and eng["first_time_fix_pct"] is not None
    # engineers only see their own numbers
    mine = ok(requests.get(f"{BASE}{S}/metrics", headers=fse(), params={"from": TODAY.isoformat()}))
    assert {e["user_id"] for e in mine["by_engineer"]} <= {"usr_fse_ph"}


def test_svc07_exports():
    m, t, wo = on_site()
    r = ok(report(wo["id"]))
    names = {d["name"] for d in ok(requests.get(f"{BASE}/export", headers=mgr()))["items"]}
    assert {"service_tickets", "service_reports", "service_contracts"} <= names
    csv = requests.get(f"{BASE}/export/service_reports", headers=mgr(), params={"format": "csv"})
    assert csv.status_code == 200 and r["number"] in csv.text and "Engineer" in csv.text
    x = requests.get(f"{BASE}/export/service_tickets", headers=mgr(), params={"format": "xlsx"})
    assert x.status_code == 200 and x.content[:2] == b"PK"
    assert requests.get(f"{BASE}/export/service_reports", headers=h("finance"), params={"format": "csv"}).status_code == 403


# ---- SVC-08 SLA ---------------------------------------------------------------------------------------------------

def _age(tid: str, hours: float):
    """Pretend the ticket was opened `hours` ago (critical: response 2h, resolution 24h)."""
    created = datetime.now(timezone.utc) - timedelta(hours=hours)
    MONGO.tickets.update_one({"_id": tid}, {"$set": {
        "created_at": created, "priority": "critical", "first_response_at": None,
        "sla": {"response_due_at": created + timedelta(hours=2), "resolution_due_at": created + timedelta(hours=24),
                "tier": None, "warned": [], "breached": []}}})


def _notes(tid: str, title_prefix: str) -> int:
    return MONGO.notifications.count_documents({"entity_id": tid, "title": {"$regex": f"^{title_prefix}"}})


def test_svc08_sla_job_warns_once_at_the_warning_point():
    m = new_machine()
    t = make_ticket(m)
    _age(t["id"], 1.6)  # 80% of the 2h response window
    run_job("service_sla_check")
    run_job("service_sla_check")
    tk = ticket(t["id"])
    assert tk["sla"]["warned"] == ["response"] and not tk["sla"]["breached"]
    assert _notes(t["id"], "SLA at risk") >= 1
    n = _notes(t["id"], "SLA at risk")
    run_job("service_sla_check")
    assert _notes(t["id"], "SLA at risk") == n
    at_risk = ok(requests.get(f"{BASE}{S}/sla", headers=mgr(), params={"state": "at_risk"}))
    row = next(i for i in at_risk["items"] if i["id"] == t["id"])
    assert 0 < row["minutes_left"] <= 30 and row["response_due_at"] and row["resolution_due_at"]


def test_svc08_sla_job_flags_breach_once_and_urgent():
    m = new_machine()
    t = make_ticket(m)
    _age(t["id"], 30)  # past both windows
    run_job("service_sla_check")
    run_job("service_sla_check")
    tk = ticket(t["id"])
    assert sorted(tk["sla"]["breached"]) == ["resolution", "response"]
    notes = list(MONGO.notifications.find({"entity_id": t["id"], "title": {"$regex": "^SLA breached"}}))
    assert notes and all(n["tier"] == "urgent" for n in notes)
    per_user = {}
    for n in notes:
        per_user[n["user_id"]] = per_user.get(n["user_id"], 0) + 1
    assert set(per_user.values()) == {2}  # one per window per person, never repeated
    br = ok(requests.get(f"{BASE}{S}/sla", headers=mgr(),  # dev DB piles up breached tickets; widen the page
                         params={"state": "breached", "company_id": m["customer"]["company_id"], "limit": 1000}))
    row = next(i for i in br["items"] if i["id"] == t["id"])
    assert row["state"] == "breached" and row["minutes_left"] < 0
    assert t["id"] not in [i["id"] for i in ok(requests.get(f"{BASE}{S}/sla", headers=fse()))["items"]]


# ---- SVC-10 contracts -------------------------------------------------------------------------------------------

def _contract(m, start=None, end=None, **kw):
    return requests.post(f"{BASE}{S}/contracts", headers=mgr(), json={
        "customer_code": m["customer"]["code"], "serials": [m["serial_no"]],
        "start": (start or TODAY - timedelta(days=10)).isoformat(), "end": (end or TODAY + timedelta(days=355)).isoformat(),
        "tier": "premium", "value_minor": 50_000_000, "currency": "PHP", **kw})


def test_svc10_contract_crud_validation_and_pm_schedule():
    m = new_machine()
    c = ok(_contract(m, pm_interval_days=60))
    assert c["number"].startswith("SC-PH-") and c["status"] == "active" and c["serials"] == [m["serial_no"]]
    pm = MONGO.pm_schedules.find_one({"serial_no": m["serial_no"]})
    assert pm and pm["contract_id"] == c["id"] and pm["interval_days"] == 60 and pm["next_due"] >= TODAY.isoformat()
    other = MONGO.installed_equipment.find_one({"customer_code": {"$ne": m["customer"]["code"]}})
    bad = requests.post(f"{BASE}{S}/contracts", headers=mgr(), json={
        "customer_code": m["customer"]["code"], "serials": [other["serial_no"]], "start": TODAY.isoformat(),
        "end": (TODAY + timedelta(days=30)).isoformat(), "value_minor": 1, "currency": "PHP"})
    assert bad.status_code == 400
    assert _contract(m, start=TODAY, end=TODAY).status_code == 422
    assert requests.post(f"{BASE}{S}/contracts", headers=fse(), json={
        "customer_code": m["customer"]["code"], "start": TODAY.isoformat(), "end": (TODAY + timedelta(days=9)).isoformat(),
        "value_minor": 1}).status_code == 403
    p = ok(requests.patch(f"{BASE}{S}/contracts/{c['id']}", headers=mgr(), json={"notes": "Gold customer", "tier": "standard"}))
    assert p["notes"] == "Gold customer" and p["tier"] == "standard"
    lst = ok(requests.get(f"{BASE}{S}/contracts", headers=mgr(),  # every test machine shares one customer; search by number
                          params={"customer_code": m["customer"]["code"], "q": c["number"]}))
    assert c["id"] in [x["id"] for x in lst["items"]]
    d = ok(requests.post(f"{BASE}{S}/contracts/{c['id']}/cancel", headers=mgr(), json={"reason": "Customer closed line"}))
    assert d["status"] == "cancelled"
    assert requests.patch(f"{BASE}{S}/contracts/{c['id']}", headers=mgr(), json={"notes": "x"}).status_code == 409


def test_svc10_concurrent_renewals_only_one_wins():
    m = new_machine()
    c = ok(_contract(m, start=TODAY - timedelta(days=300), end=TODAY + timedelta(days=20)))
    end = (TODAY + timedelta(days=400)).isoformat()
    with ThreadPoolExecutor(5) as ex:
        rs = list(ex.map(lambda _: requests.post(f"{BASE}{S}/contracts/{c['id']}/renew", headers=mgr(),
                                                 json={"end": end, "value_minor": 60_000_000}), range(5)))
    codes = sorted(r.status_code for r in rs)
    assert codes.count(200) == 1 and set(codes) == {200, 409}, codes
    new = next(r.json() for r in rs if r.status_code == 200)
    assert new["renewed_from"] == c["id"] and new["start"] == (TODAY + timedelta(days=21)).isoformat()
    old = ok(requests.get(f"{BASE}{S}/contracts/{c['id']}", headers=mgr()))
    # renewed early: the old contract keeps covering until its end (SVC-10)
    assert old["status"] == "active" and old["renewed_to"] == new["id"]
    assert MONGO.service_contracts.count_documents({"renewed_from": c["id"]}) == 1


def test_svc10_renewal_flags_once_per_stage_and_expiry():
    m = new_machine()
    c = ok(_contract(m, start=TODAY - timedelta(days=340), end=TODAY + timedelta(days=25)))
    gone = ok(_contract(new_machine(), start=TODAY - timedelta(days=100), end=TODAY + timedelta(days=5)))
    MONGO.service_contracts.update_one({"_id": gone["id"]}, {"$set": {"end": (TODAY - timedelta(days=1)).isoformat()}})
    run_job("service_contract_renewals")
    run_job("service_contract_renewals")
    d = MONGO.service_contracts.find_one({"_id": c["id"]})
    assert d["renewal"]["stage"] == 30 and d["renewal"]["days_left"] == 25 and sorted(d["renewal"]["stages"]) == [30, 60]
    assert MONGO.notifications.count_documents({"entity_id": c["id"], "user_id": "usr_svcmgr"}) == 1
    assert MONGO.notifications.count_documents({"entity_id": c["id"], "user_id": "usr_rep_ph"}) <= 1
    assert MONGO.service_contracts.find_one({"_id": gone["id"]})["status"] == "expired"
    # the next stage (7 days) flags again, once
    MONGO.service_contracts.update_one({"_id": c["id"]}, {"$set": {"end": (TODAY + timedelta(days=6)).isoformat()}})
    run_job("service_contract_renewals")
    run_job("service_contract_renewals")
    d = MONGO.service_contracts.find_one({"_id": c["id"]})
    assert d["renewal"]["stage"] == 7
    assert MONGO.notifications.count_documents({"entity_id": c["id"], "user_id": "usr_svcmgr"}) == 2
    exp = ok(requests.get(f"{BASE}{S}/contracts", headers=mgr(), params={"expiring_within": 7}))
    assert c["id"] in [x["id"] for x in exp["items"]]


# ---- SVC-09 / SVC-11 preventive maintenance and PM parts quotation ------------------------------------------------

def _pm_due_in(days: int, model="Test handler TH-5800") -> dict:
    m = new_machine(model=model)
    ok(_contract(m))
    MONGO.pm_schedules.update_one({"serial_no": m["serial_no"]},
                                  {"$set": {"next_due": (TODAY + timedelta(days=days)).isoformat()}})
    return MONGO.pm_schedules.find_one({"serial_no": m["serial_no"]}) | {"machine": m}


def test_svc09_pm_job_reminds_and_opens_work_order_once():
    p = _pm_due_in(10)  # inside the 14-day reminder and work-order windows (quote window 21 days)
    old = set_rule("pm_parts_quote_mode", "staff_approval")
    try:
        run_job("service_pm_schedule")
        run_job("service_pm_schedule")
    finally:
        set_rule("pm_parts_quote_mode", old)
    d = MONGO.pm_schedules.find_one({"_id": p["_id"]})
    assert d["reminders_sent"] == [f"{d['next_due']}:14"]
    assert MONGO.notifications.count_documents({"entity_id": p["_id"], "user_id": "usr_svcmgr"}) == 1
    wos = list(MONGO.work_orders.find({"pm_schedule_id": p["_id"]}))
    assert len(wos) == 1 and wos[0]["type"] == "pm" and d["work_order_id"] == wos[0]["_id"]
    assert wos[0]["engineer"]["id"] == "usr_fse_ph"
    assert MONGO.quotations.count_documents({"source.id": p["_id"]}) == 1
    assert requests.post(f"{BASE}{S}/pm/{p['_id']}/work-order", headers=mgr()).status_code == 409
    # the PM visit done: the cycle restarts
    wo = wos[0]
    ok(check_in(wo["_id"], p["machine"]["customer"]["lat"], p["machine"]["customer"]["lng"]))
    ok(report(wo["_id"], parts_used=[]))
    d = MONGO.pm_schedules.find_one({"_id": p["_id"]})
    assert d["last_done"] == TODAY.isoformat() and d["work_order_id"] is None and d["quote"] is None
    assert d["reminders_sent"] == [] and d["next_due"] == (TODAY + timedelta(days=d["interval_days"])).isoformat()


def test_svc11_pm_quote_staff_approval_then_sent_on_approve():
    p = _pm_due_in(18)  # quote window only
    old = set_rule("pm_parts_quote_mode", "staff_approval")
    try:
        run_job("service_pm_schedule")
    finally:
        set_rule("pm_parts_quote_mode", old)
    d = MONGO.pm_schedules.find_one({"_id": p["_id"]})
    assert d["work_order_id"] is None and d["quote"]["status"] == "pending_approval" and d["quote"]["mode"] == "staff_approval"
    qt = MONGO.quotations.find_one({"_id": d["quote"]["id"]})
    assert qt["status"] == "pending_approval" and qt["source"]["type"] == "pm" and qt["customer_code"] == p["customer_code"]
    assert {ln["sku"] for ln in qt["lines"]} == {"SPR-VAC-PAD", "SPR-SUCTION", "SPR-BELT-TH"}
    run_job("service_pm_schedule")  # idempotent per cycle
    assert MONGO.quotations.count_documents({"source.id": p["_id"]}) == 1
    inbox = ok(requests.get(f"{BASE}/approvals/inbox", headers=mgr()))["items"]
    apr = next(a for a in inbox if a["doc_id"] == qt["_id"])
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=mgr(), json={"approve": True}))
    assert MONGO.quotations.find_one({"_id": qt["_id"]})["status"] == "sent"
    assert MONGO.pm_schedules.find_one({"_id": p["_id"]})["quote"]["status"] == "sent"


def test_svc11_pm_quote_rejected_is_not_sent():
    p = _pm_due_in(40)
    old = set_rule("pm_parts_quote_mode", "staff_approval")
    try:
        assert requests.post(f"{BASE}{S}/pm/{p['_id']}/quote", headers=fse()).status_code == 403
        d = ok(requests.post(f"{BASE}{S}/pm/{p['_id']}/quote", headers=mgr()))
    finally:
        set_rule("pm_parts_quote_mode", old)
    assert d["quote"]["status"] == "pending_approval"
    assert requests.post(f"{BASE}{S}/pm/{p['_id']}/quote", headers=mgr()).status_code == 409
    inbox = ok(requests.get(f"{BASE}/approvals/inbox", headers=mgr()))["items"]
    apr = next(a for a in inbox if a["doc_id"] == d["quote"]["id"])
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=mgr(), json={"approve": False, "comment": "Kit too big"}))
    assert MONGO.quotations.find_one({"_id": d["quote"]["id"]})["status"] == "rejected"
    assert MONGO.pm_schedules.find_one({"_id": p["_id"]})["quote"]["status"] == "rejected"


def test_svc11_pm_quote_direct_to_client_is_sent_immediately():
    p = _pm_due_in(40, model="Test handler TH-9100")
    old = set_rule("pm_parts_quote_mode", "direct_to_client")
    try:
        d = ok(requests.post(f"{BASE}{S}/pm/{p['_id']}/quote", headers=mgr()))
    finally:
        set_rule("pm_parts_quote_mode", old)
    assert d["quote"]["status"] == "sent" and d["quote"]["mode"] == "direct_to_client" and d["quote"]["approval_id"] is None
    qt = MONGO.quotations.find_one({"_id": d["quote"]["id"]})
    assert qt["status"] == "sent" and "PIN-POGO-38" in {ln["sku"] for ln in qt["lines"]}  # TH-9100 kit
    assert not MONGO.approvals.find_one({"doc_id": qt["_id"]})


def test_svc09_pm_list_patch_and_manual_work_order():
    p = _pm_due_in(60)
    lst = ok(requests.get(f"{BASE}{S}/pm", headers=mgr(), params={"due_within": 61, "customer_code": p["customer_code"],
                                                              "q": p["serial_no"]}))
    row = next(x for x in lst["items"] if x["id"] == p["_id"])
    assert row["days_left"] == 60
    new_due = (TODAY + timedelta(days=5)).isoformat()
    assert requests.patch(f"{BASE}{S}/pm/{p['_id']}", headers=fse(), json={"next_due": new_due}).status_code == 403
    d = ok(requests.patch(f"{BASE}{S}/pm/{p['_id']}", headers=mgr(), json={"next_due": new_due}))
    assert d["next_due"] == new_due and d["days_left"] == 5
    wo = ok(requests.post(f"{BASE}{S}/pm/{p['_id']}/work-order", headers=mgr(), json={"engineer_id": "usr_fse_ph"}))
    assert wo["type"] == "pm" and wo["pm_schedule_id"] == p["_id"]
    assert ok(requests.get(f"{BASE}{S}/pm/{p['_id']}", headers=mgr()))["work_order"]["id"] == wo["id"]
    ok(requests.post(f"{BASE}{S}/work-orders/{wo['id']}/cancel", headers=mgr(), json={"reason": "Customer shutdown week"}))
    assert MONGO.pm_schedules.find_one({"_id": p["_id"]})["work_order_id"] is None


# ---- QA fixes (P6 round 6) ---------------------------------------------------------------------------------------

def _day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def fresh_customer() -> dict:
    """A customer with no contracts yet (seeded customers may hold customer-wide contracts)."""
    code = f"CUS-T{uuid.uuid4().hex[:6].upper()}"
    ok(requests.post(f"{BASE}/customers", headers=h("admin"), json={
        "code": code, "name": f"Svc Ops {code}", "company_id": "JBE-PH", "country": "PH", "lat": 14.2, "lng": 121.1,
        "currency": "PHP"}))
    return MONGO.customers.find_one({"code": code})


def test_svc10_early_renewal_keeps_old_contract_covering_until_its_end():
    m = new_machine(fresh_customer())
    c = ok(_contract(m, start=TODAY - timedelta(days=300), end=TODAY + timedelta(days=20)))
    new = ok(requests.post(f"{BASE}{S}/contracts/{c['id']}/renew", headers=mgr(),
                           json={"end": _day(400), "value_minor": 60_000_000}))
    old = MONGO.service_contracts.find_one({"_id": c["id"]})
    assert old["status"] == "active" and old["renewed_to"] == new["id"]
    # a ticket raised before the old end is still covered by the old contract
    t = make_ticket(m)
    assert ticket(t["id"])["contract_id"] == c["id"]
    # no renewal flag for a contract that is already renewed, and it drops out of "expiring"
    run_job("service_contract_renewals")
    assert not MONGO.service_contracts.find_one({"_id": c["id"]})["renewal"].get("flagged_at")
    exp = ok(requests.get(f"{BASE}{S}/contracts", headers=mgr(), params={"expiring_within": 30}))
    assert c["id"] not in [x["id"] for x in exp["items"]]
    assert requests.post(f"{BASE}{S}/contracts/{c['id']}/renew", headers=mgr(),
                         json={"end": _day(500), "value_minor": 1}).status_code == 409
    # after its end the job marks it renewed; the PM schedule stays active under the new contract
    MONGO.service_contracts.update_one({"_id": c["id"]}, {"$set": {"end": _day(-1)}})
    run_job("service_contract_renewals")
    assert MONGO.service_contracts.find_one({"_id": c["id"]})["status"] == "renewed"
    p = MONGO.pm_schedules.find_one({"serial_no": m["serial_no"]})
    assert p["status"] == "active" and p["contract_id"] == new["id"]
    ok(requests.post(f"{BASE}{S}/tickets/{t['id']}/status", headers=mgr(), json={"status": "cancelled"}))


def test_svc10_end_dates_in_the_past_and_value_bounds():
    m = new_machine(fresh_customer())
    r = _contract(m, start=TODAY - timedelta(days=30), end=TODAY - timedelta(days=1))
    assert r.status_code == 400 and "passed" in r.json()["detail"]
    c = ok(_contract(m, start=TODAY - timedelta(days=300), end=TODAY + timedelta(days=20)))
    r = requests.post(f"{BASE}{S}/contracts/{c['id']}/renew", headers=mgr(),
                      json={"start": _day(-20), "end": _day(-2), "value_minor": 1})
    assert r.status_code == 400 and "passed" in r.json()["detail"]
    assert _contract(new_machine(fresh_customer()), value_minor=10**16).status_code == 422
    assert requests.patch(f"{BASE}{S}/contracts/{c['id']}", headers=mgr(), json={"value_minor": 10**19}).status_code == 422
    assert requests.post(f"{BASE}{S}/contracts/{c['id']}/renew", headers=mgr(),
                         json={"end": _day(400), "value_minor": 10**19}).status_code == 422
    # 422 messages from service validators carry no "Value error, " prefix
    r = _contract(m, start=TODAY, end=TODAY)
    assert r.status_code == 422 and r.json()["detail"][0]["msg"] == "The end must be after the start"
    r = requests.post(f"{BASE}{S}/contracts/{c['id']}/cancel", headers=mgr(), json={"reason": "    "})
    assert r.status_code == 422 and r.json()["detail"][0]["msg"] == "Reason is required"


def test_svc10_svc09_cancel_and_expiry_pause_pm_schedules():
    m = new_machine(fresh_customer())
    c = ok(_contract(m))
    MONGO.pm_schedules.update_one({"serial_no": m["serial_no"]}, {"$set": {"next_due": _day(10)}})
    ok(requests.post(f"{BASE}{S}/contracts/{c['id']}/cancel", headers=mgr(), json={"reason": "Customer closed line"}))
    p = MONGO.pm_schedules.find_one({"serial_no": m["serial_no"]})
    assert p["status"] == "paused" and "Customer closed line" in p["paused"]["reason"]
    run_job("service_pm_schedule")
    assert not MONGO.work_orders.find_one({"pm_schedule_id": p["_id"]})
    assert MONGO.pm_schedules.find_one({"_id": p["_id"]})["quote"] is None
    # expiry pauses too
    m2 = new_machine(fresh_customer())
    c2 = ok(_contract(m2, start=TODAY - timedelta(days=100), end=TODAY + timedelta(days=5)))
    MONGO.service_contracts.update_one({"_id": c2["id"]}, {"$set": {"end": _day(-1)}})
    run_job("service_contract_renewals")
    assert MONGO.service_contracts.find_one({"_id": c2["id"]})["status"] == "expired"
    assert MONGO.pm_schedules.find_one({"serial_no": m2["serial_no"]})["status"] == "paused"
    # a machine also covered by another active contract moves to it instead of pausing
    m3 = new_machine(fresh_customer())
    a = ok(_contract(m3, end=TODAY + timedelta(days=100)))
    b = ok(_contract(m3, end=TODAY + timedelta(days=200)))
    MONGO.pm_schedules.update_one({"serial_no": m3["serial_no"]}, {"$set": {"contract_id": a["id"]}})
    ok(requests.post(f"{BASE}{S}/contracts/{a['id']}/cancel", headers=mgr(), json={"reason": "Merged into the other"}))
    p3 = MONGO.pm_schedules.find_one({"serial_no": m3["serial_no"]})
    assert p3["status"] == "active" and p3["contract_id"] == b["id"]


def test_svc01_svc05_cancelling_a_ticket_cancels_its_open_work_orders():
    m = new_machine()
    t = make_ticket(m)
    wo = book(t["id"])
    ok(requests.post(f"{BASE}{S}/tickets/{t['id']}/status", headers=mgr(), json={"status": "cancelled", "note": "Duplicate"}))
    w = MONGO.work_orders.find_one({"_id": wo["id"]})
    assert w["status"] == "cancelled" and "cancelled" in w["cancelled"]["reason"]
    assert MONGO.notifications.find_one({"entity_id": wo["id"], "user_id": "usr_fse_ph", "title": {"$regex": "cancelled"}})
    r = check_in(wo["id"], m["customer"]["lat"], m["customer"]["lng"])
    assert r.status_code == 409


def test_svc05_svc06_no_check_in_or_report_on_a_cancelled_or_closed_ticket():
    m = new_machine()
    t = make_ticket(m)
    wo = book(t["id"])
    MONGO.tickets.update_one({"_id": t["id"]}, {"$set": {"status": "cancelled"}})  # e.g. lost a race with the cancel
    r = check_in(wo["id"], m["customer"]["lat"], m["customer"]["lng"])
    assert r.status_code == 409 and "cancelled" in r.json()["detail"]
    MONGO.tickets.update_one({"_id": t["id"]}, {"$set": {"status": "in_progress"}})
    ok(check_in(wo["id"], m["customer"]["lat"], m["customer"]["lng"]))
    MONGO.tickets.update_one({"_id": t["id"]}, {"$set": {"status": "closed"}})
    r = report(wo["id"])
    assert r.status_code == 409 and "closed" in r.json()["detail"]
    assert MONGO.work_orders.find_one({"_id": wo["id"]})["status"] == "on_site"
    # leave no closed-but-unresolved ticket behind (KPI-06 and the service metrics would count it differently)
    MONGO.tickets.update_one({"_id": t["id"]}, {"$set": {"status": "cancelled"}})


def test_svc06_fixed_report_cancels_the_tickets_other_open_work_orders():
    m, t, wo = on_site()
    other = book(t["id"], days=2)
    ok(report(wo["id"]))
    assert ticket(t["id"])["status"] == "resolved"
    w = MONGO.work_orders.find_one({"_id": other["id"]})
    assert w["status"] == "cancelled" and w["cancelled"]["reason"] == f"resolved by {wo['number']}"
    assert MONGO.work_orders.find_one({"_id": wo["id"]})["status"] == "completed"


def test_svc05_schedule_window_is_bounded():
    m = new_machine()
    t = make_ticket(m)

    def post(start, end):
        return requests.post(f"{BASE}{S}/work-orders", headers=mgr(), json={
            "ticket_id": t["id"], "type": "repair", "engineer_id": "usr_fse_ph",
            "scheduled_start": start.isoformat(), "scheduled_end": end.isoformat()})

    base = datetime.combine(TODAY, datetime.min.time()).replace(hour=9)
    assert post(base + timedelta(days=400), base + timedelta(days=400, hours=2)).status_code == 400
    assert post(base - timedelta(days=400), base - timedelta(days=400, hours=-2)).status_code == 400
    assert post(base, base - timedelta(hours=1)).status_code == 400
    assert post(base, base + timedelta(days=15)).status_code == 400
    wo = ok(post(base + timedelta(days=1), base + timedelta(days=1, hours=3)))
    r = requests.patch(f"{BASE}{S}/work-orders/{wo['id']}", headers=mgr(),
                       json={"scheduled_start": (base + timedelta(days=500)).isoformat()})
    assert r.status_code == 400
    ok(requests.post(f"{BASE}{S}/tickets/{t['id']}/status", headers=mgr(), json={"status": "cancelled"}))


def test_svc05_moving_a_work_order_to_another_engineer_moves_the_ticket():
    email = f"svc-eng-{uuid.uuid4().hex[:8]}@jbelite.demo"
    u = ok(requests.post(f"{BASE}/admin/users", headers=h("admin"), json={
        "email": email, "name": f"PH Engineer {email[8:14]}", "role_ids": ["service_engineer"],
        "company_ids": ["JBE-PH"]}))["user"]
    try:
        m = new_machine()
        t = make_ticket(m)
        wo = book(t["id"])
        assert ticket(t["id"])["assigned_to"]["id"] == "usr_fse_ph"
        ok(requests.patch(f"{BASE}{S}/work-orders/{wo['id']}", headers=mgr(), json={"engineer_id": u["id"]}))
        assert ticket(t["id"])["assigned_to"]["id"] == u["id"]
        assert MONGO.notifications.find_one({"entity_id": wo["id"], "user_id": u["id"]})
        assert MONGO.notifications.find_one({"entity_id": wo["id"], "user_id": "usr_fse_ph",
                                             "title": {"$regex": "moved to"}})
        # a ticket someone else owns stays with them
        t2 = make_ticket(m)
        wo2 = book(t2["id"])
        MONGO.tickets.update_one({"_id": t2["id"]}, {"$set": {"assigned_to": {"id": "usr_svcmgr", "name": "Mgr"}}})
        ok(requests.patch(f"{BASE}{S}/work-orders/{wo2['id']}", headers=mgr(), json={"engineer_id": u["id"]}))
        assert ticket(t2["id"])["assigned_to"]["id"] == "usr_svcmgr"
        for x in (t, t2):
            ok(requests.post(f"{BASE}{S}/tickets/{x['id']}/status", headers=mgr(), json={"status": "cancelled"}))
    finally:
        MONGO.users.update_one({"_id": u["id"]}, {"$set": {"active": False}})


def test_svc06_dashboard_counts_all_reports_filed_today():
    m, t, wo = on_site()
    ok(report(wo["id"]))
    d = ok(requests.get(f"{BASE}/dashboard", headers=h("ceo")))
    today = ok(requests.get(f"{BASE}{S}/reports", headers=mgr(), params={"date": TODAY.isoformat(), "limit": 1}))
    assert d["service_reports_today_count"] >= 1 and d["service_reports_today_count"] >= len(d["service_reports_today"])
    assert abs(d["service_reports_today_count"] - today["total"]) <= 1  # another test may file one meanwhile
    assert isinstance(d["service_sla_breached"], int)


def test_svc11_quote_for_a_paused_or_moved_pm_is_never_sent():
    for change in ({"status": "paused"}, {"next_due": _day(160)}):
        p = _pm_due_in(18)
        old = set_rule("pm_parts_quote_mode", "staff_approval")
        try:
            run_job("service_pm_schedule")
        finally:
            set_rule("pm_parts_quote_mode", old)
        qid = MONGO.pm_schedules.find_one({"_id": p["_id"]})["quote"]["id"]
        ok(requests.patch(f"{BASE}{S}/pm/{p['_id']}", headers=mgr(), json=change))
        apr = next(a for a in ok(requests.get(f"{BASE}/approvals/inbox", headers=mgr()))["items"] if a["doc_id"] == qid)
        ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=mgr(), json={"approve": True}))
        assert MONGO.quotations.find_one({"_id": qid})["status"] == "cancelled", change


def test_svc10_cancelling_an_early_renewal_frees_the_original():
    m = new_machine(fresh_customer())
    c = ok(_contract(m, start=TODAY - timedelta(days=300), end=TODAY + timedelta(days=20)))
    new = ok(requests.post(f"{BASE}{S}/contracts/{c['id']}/renew", headers=mgr(),
                           json={"end": _day(400), "value_minor": 60_000_000}))
    ok(requests.post(f"{BASE}{S}/contracts/{new['id']}/cancel", headers=mgr(), json={"reason": "Client changed mind"}))
    assert MONGO.service_contracts.find_one({"_id": c["id"]})["renewed_to"] is None
    exp = ok(requests.get(f"{BASE}{S}/contracts", headers=mgr(), params={"expiring_within": 30}))
    assert c["id"] in [x["id"] for x in exp["items"]]
    ok(requests.post(f"{BASE}{S}/contracts/{c['id']}/renew", headers=mgr(), json={"end": _day(450), "value_minor": 1}))
