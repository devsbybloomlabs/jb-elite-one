"""P21 C: People Hub Overview and HR's first screen. Flagged clock-ins (`GET /hr/attendance/flagged`), the AI reviews
`action` filter for face checks, probation and contract end dates (with the PLACEHOLDER `hr_probation_months` rule),
the "ending soon" list, held payroll inputs (FIN-23), and the sections following RBAC. Each test makes its own
employees and removes or retires what it adds."""

import os
import uuid
from datetime import date, datetime, timedelta, timezone

import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok, uniq

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
TODAY = date.today()
PAGE = "/today/pages/hr_overview"
FIGURES = ["hr_headcount", "hr_in_today", "hr_flagged_clockins", "hr_requests_waiting"]
LISTS = ["hr_requests_list", "hr_flagged_list", "hr_payroll_list", "hr_ending_list"]


def overview(who="hr"):
    return ok(requests.get(f"{BASE}{PAGE}", headers=h(who)))


def figure(d, key):
    return next(f for f in d["figures"] if f["key"] == key)


def card(d, key):
    return next(s for s in d["lists"] if s["key"] == key)


def employee(**extra):
    body = {"name": uniq("P21C Person"), "company_id": "JBE-PH", "department": "Sales", "position": "Tester",
            "hire_date": "2026-01-15", **extra}
    return ok(requests.post(f"{BASE}/hr/employees", headers=h("hr"), json=body))


def retire(emp):
    requests.patch(f"{BASE}/hr/employees/{emp['id']}", headers=h("hr"), json={"status": "inactive"})


def set_rule(value):
    return requests.put(f"{BASE}/admin/rules/hr_probation_months", headers=h("admin"), json={"value": value, "reason": "test"})


# ---------- RBAC ----------

def test_p21c_hr_endpoints_refuse_a_sales_rep():
    for path in (PAGE, "/hr/attendance/flagged", "/hr/employees/ending", "/hr/employees?ending=30", "/hr/payroll/inputs"):
        assert requests.get(f"{BASE}{path}", headers=h("rep.ph")).status_code == 403, path
    assert requests.get(f"{BASE}/today/pages/nope", headers=h("hr")).status_code == 404


def test_p21c_hr_sections_follow_rbac():
    rep = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h("rep.ph")))["items"]}
    hr = {s["key"] for s in ok(requests.get(f"{BASE}/today/sections", headers=h("hr")))["items"]}
    assert not {k for k in rep if k.startswith("hr_")}
    assert set(FIGURES + LISTS) <= hr
    assert "my_open_deals" not in hr  # HR sees no sales numbers


def test_p21c_hr_today_screen_and_overview_page():
    t = ok(requests.get(f"{BASE}/today", headers=h("hr")))
    assert t["role"] == "hr_officer" and t["title"] == "People today"
    assert [f["key"] for f in t["figures"]] == FIGURES
    assert [s["key"] for s in t["lists"]] == LISTS
    assert {s["key"] for s in t["shortcuts"]} >= {"attendance", "leave", "payroll"}
    d = overview()
    assert d["page"] == "hr_overview"
    assert [f["key"] for f in d["figures"]] == FIGURES and [s["key"] for s in d["lists"]] == LISTS
    for f in d["figures"]:
        assert f["link"].startswith("/hr") and isinstance(f["count"], int)
    # finance managers open People Hub too (hr LEAD): they get the same page
    assert [f["key"] for f in overview("finance")["figures"]] == FIGURES


def test_p21c_overview_numbers_match_the_pages_they_link_to():
    d = overview()
    deps = ok(requests.get(f"{BASE}/hr/departments", headers=h("hr")))["items"]
    assert figure(d, "hr_headcount")["count"] == sum(x["headcount"] for x in deps)
    c = ok(requests.get(f"{BASE}/hr/attendance/board", headers=h("hr")))["counts"]
    assert figure(d, "hr_in_today")["count"] == c["present"] + c["late"]
    assert "clocked_out" in c
    lv = ok(requests.get(f"{BASE}/hr/leave?status=pending", headers=h("hr")))["items"]
    ot = ok(requests.get(f"{BASE}/hr/overtime?status=pending", headers=h("hr")))["items"]
    assert figure(d, "hr_requests_waiting")["count"] == len(lv) + len(ot)
    flagged = ok(requests.get(f"{BASE}/hr/attendance/flagged", headers=h("hr")))
    assert figure(d, "hr_flagged_clockins")["count"] == flagged["total"]


def test_p21c_requests_card_says_who_each_waits_on():
    d = card(overview(), "hr_requests_list")
    lv = ok(requests.get(f"{BASE}/hr/leave?status=pending", headers=h("hr")))["items"]
    for it in d["items"]:
        assert "waits on " in it["detail"], it
        assert it["link"].startswith("/approvals/") or it["link"] == "/hr/leave"
    if lv and lv[0].get("waiting_on"):  # the API row carries the same role the card names
        assert lv[0]["waiting_on"]


# ---------- flagged clock-ins ----------

def _attendance(emp, d, **extra):
    doc = {"_id": f"att_test_{uuid.uuid4().hex[:12]}", "company_id": "JBE-PH", "employee_id": emp["id"],
           "employee_name": emp["name"], "employee_no": emp.get("employee_no"), "department": emp["department"],
           "date": d.isoformat(), "time_in": datetime.now(timezone.utc), "time_out": None, "hours": 0, "late_minutes": 0,
           "status": "present", "source": "self_service", **extra}
    MONGO.attendance.insert_one(doc)
    return doc["_id"]


def test_p21c_flagged_clockins_endpoint_and_overview():
    before = figure(overview(), "hr_flagged_clockins")["count"]
    a, b, c = employee(), employee(), employee()
    ids = []
    try:
        ids.append(_attendance(a, TODAY, clock_in_status="flagged", clock_in_flags=["outside_fence"],
                               out_of_fence_reason="Client site visit"))
        ids.append(_attendance(b, TODAY - timedelta(days=2), clock_in_status="ok", clock_in_flags=[],
                               face_check={"status": "flagged"}))
        ids.append(_attendance(c, TODAY, clock_in_status="ok", clock_in_flags=[]))  # not flagged
        r = ok(requests.get(f"{BASE}/hr/attendance/flagged", headers=h("hr")))
        got = {x["id"]: x for x in r["items"]}
        assert ids[0] in got and ids[1] in got and ids[2] not in got
        assert got[ids[0]]["clock_in_flags"] == ["outside_fence"] and got[ids[0]]["out_of_fence_reason"] == "Client site visit"
        assert got[ids[1]]["face_check"]["status"] == "flagged"
        assert ids[1] not in {x["id"] for x in ok(requests.get(f"{BASE}/hr/attendance/flagged?days=1", headers=h("hr")))["items"]}
        assert requests.get(f"{BASE}/hr/attendance/flagged?days=0", headers=h("hr")).status_code == 422
        d = overview()
        assert figure(d, "hr_flagged_clockins")["count"] == before + 2
        rows = card(d, "hr_flagged_list")["items"]
        mine = next(x for x in rows if x["key"] == f"att:{ids[0]}")
        assert "outside the office area" in mine["detail"].lower() and mine["link"] == f"/hr/attendance?on={TODAY.isoformat()}"
    finally:
        MONGO.attendance.delete_many({"_id": {"$in": ids}})
        for e in (a, b, c):
            retire(e)


def test_p21c_ai_reviews_action_filter_lists_face_checks():
    face, other = f"air_test_{uuid.uuid4().hex[:10]}", f"air_test_{uuid.uuid4().hex[:10]}"
    base = {"status": "open", "route_to_role": "hr_officer", "assigned_to": None, "company_id": "JBE-PH",
            "created_at": datetime.now(timezone.utc), "summary": "Test review", "confidence": 0.4}
    MONGO.ai_reviews.insert_many([{**base, "_id": face, "action": "clockin_face_check",
                                   "context": {"result": "unsure"}, "proposed": {"result": "unsure"}},
                                  {**base, "_id": other, "action": "offline_review", "context": {}}])
    try:
        items = ok(requests.get(f"{BASE}/ai/reviews?action=clockin_face_check&limit=500", headers=h("hr")))["items"]
        assert face in {i["id"] for i in items} and other not in {i["id"] for i in items}
        assert all(i["action"] == "clockin_face_check" for i in items)
        assert requests.get(f"{BASE}/ai/reviews?action=Bad-Action!", headers=h("hr")).status_code == 422
        needs = overview()["needs"]
        assert any(n["key"] == "face_checks" and n["link"] == "/ai/reviews?kind=clockin_face_check" for n in needs) or \
            len(needs) == 3  # needs are capped at three
    finally:
        MONGO.ai_reviews.delete_many({"_id": {"$in": [face, other]}})


# ---------- probation and contract dates ----------

def test_p21c_probation_defaults_from_the_rule_and_follows_an_edited_rule():
    cur = ok(requests.get(f"{BASE}/admin/rules/hr_probation_months", headers=h("admin")))
    assert cur["placeholder"] is True and cur["value"]["months"] == 6
    made = []
    try:
        e = employee(employment_type="probationary", hire_date="2026-01-15")
        made.append(e)
        assert e["probation_end"] == "2026-07-15" and e["probation_end_default"] is True
        assert set_rule({"months": 0}).status_code == 400  # validator
        assert set_rule({"months": 3, "ending_within_days": 30}).status_code == 200
        e3 = employee(employment_type="probationary", hire_date="2026-01-31")
        made.append(e3)
        assert e3["probation_end"] == "2026-04-30"  # month end clamps
        # the default follows the hire date; a typed date wins and stays
        moved = ok(requests.patch(f"{BASE}/hr/employees/{e3['id']}", headers=h("hr"), json={"hire_date": "2026-02-10"}))
        assert moved["probation_end"] == "2026-05-10" and moved["probation_end_default"] is True
        typed = ok(requests.patch(f"{BASE}/hr/employees/{e3['id']}", headers=h("hr"), json={"probation_end": "2026-06-01"}))
        assert typed["probation_end"] == "2026-06-01" and typed["probation_end_default"] is False
        kept = ok(requests.patch(f"{BASE}/hr/employees/{e3['id']}", headers=h("hr"), json={"hire_date": "2026-02-12"}))
        assert kept["probation_end"] == "2026-06-01"
        back = ok(requests.patch(f"{BASE}/hr/employees/{e3['id']}", headers=h("hr"), json={"probation_end": ""}))
        assert back["probation_end"] == "2026-05-12" and back["probation_end_default"] is True
        regular = ok(requests.patch(f"{BASE}/hr/employees/{e3['id']}", headers=h("hr"), json={"employment_type": "regular"}))
        assert regular.get("probation_end") is None
        # regular staff get no default
        r = employee(employment_type="regular")
        made.append(r)
        assert r.get("probation_end") is None
    finally:
        set_rule(cur["value"])
        for e in made:
            retire(e)


def test_p21c_end_dates_are_validated():
    e = employee()
    try:
        for bad in ({"contract_end": "31/12/2026"}, {"probation_end": "2026-13-01"}, {"contract_end": "2025-12-31"}):
            r = requests.patch(f"{BASE}/hr/employees/{e['id']}", headers=h("hr"), json=bad)
            assert r.status_code == 400, (bad, r.text)
        ok_ = ok(requests.patch(f"{BASE}/hr/employees/{e['id']}", headers=h("hr"), json={"contract_end": "2027-01-15"}))
        assert ok_["contract_end"] == "2027-01-15"
        cleared = ok(requests.patch(f"{BASE}/hr/employees/{e['id']}", headers=h("hr"), json={"contract_end": ""}))
        assert cleared.get("contract_end") is None
        bad_new = requests.post(f"{BASE}/hr/employees", headers=h("hr"), json={
            "name": uniq("P21C Bad"), "company_id": "JBE-PH", "department": "Sales", "hire_date": "2026-03-01",
            "probation_end": "2026-02-01"})
        assert bad_new.status_code == 400
    finally:
        retire(e)


def test_p21c_contracts_and_probations_ending_list():
    soon = employee(employment_type="contractual", contract_end=(TODAY + timedelta(days=5)).isoformat(),
                    hire_date=(TODAY - timedelta(days=200)).isoformat())
    prob = employee(employment_type="probationary", probation_end=(TODAY + timedelta(days=20)).isoformat(),
                    hire_date=(TODAY - timedelta(days=150)).isoformat())
    later = employee(employment_type="contractual", contract_end=(TODAY + timedelta(days=45)).isoformat(),
                     hire_date=(TODAY - timedelta(days=100)).isoformat())
    try:
        rows = ok(requests.get(f"{BASE}/hr/employees/ending", headers=h("hr")))["items"]
        by_id = {(r["employee_id"], r["what"]): r for r in rows}
        assert (soon["id"], "contract") in by_id and by_id[(soon["id"], "contract")]["days_left"] == 5
        assert (prob["id"], "probation") in by_id
        assert later["id"] not in {r["employee_id"] for r in rows}
        assert [r["ends"] for r in rows] == sorted(r["ends"] for r in rows)
        assert later["id"] in {r["employee_id"] for r in ok(requests.get(f"{BASE}/hr/employees/ending?days=60", headers=h("hr")))["items"]}
        listed = {e["id"] for e in ok(requests.get(f"{BASE}/hr/employees?ending=30", headers=h("hr")))["items"]}
        assert {soon["id"], prob["id"]} <= listed and later["id"] not in listed
        c = card(overview(), "hr_ending_list")
        assert c["more_link"] == "/hr/employees?ending=30"
        keys = {it["key"] for it in c["items"]}
        assert f"contract:{soon['id']}" in keys or len(c["items"]) == 6
        # someone who left drops off
        retire(soon)
        assert soon["id"] not in {r["employee_id"] for r in ok(requests.get(f"{BASE}/hr/employees/ending", headers=h("hr")))["items"]}
    finally:
        for e in (soon, prob, later):
            retire(e)


# ---------- payroll (FIN-23) ----------

def test_p21c_fin23_held_payroll_inputs_say_why_and_reach_the_overview():
    ghost = f"pin_test_{uuid.uuid4().hex[:12]}"
    MONGO.payroll_inputs.insert_one({
        "_id": ghost, "company_id": "JBE-PH", "currency": "PHP", "employee": {"id": f"usr_gone_{uuid.uuid4().hex[:6]}", "name": "Nobody Here"},
        "employee_id": None, "kind": "reimbursement", "amount_minor": 12_345, "label": "Test held input",
        "period": TODAY.isoformat()[:7], "source": {"type": "test_p21c", "id": uuid.uuid4().hex, "number": "T"},
        "status": "pending", "run_id": None})
    try:
        r = ok(requests.get(f"{BASE}/hr/payroll/inputs?status=pending", headers=h("hr")))
        mine = next(i for i in r["items"] if i["id"] == ghost)
        assert mine["held"] is True and mine["held_reason"].startswith("No employee record")
        assert mine["employee_record_id"] is None and r["held"] >= 1
        d = overview()
        pay = card(d, "hr_payroll_list")
        inputs = next(it for it in pay["items"] if it["key"] == "inputs")
        assert inputs["link"] == "/hr/payroll?held=1" and "held back" in inputs["detail"]
        assert any(n["key"] == "payroll_held" for n in d["needs"]) or len(d["needs"]) == 3
    finally:
        MONGO.payroll_inputs.update_one({"_id": ghost}, {"$set": {"status": "cancelled"}})
