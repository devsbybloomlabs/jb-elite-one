"""P5 HR and payroll: HR-01 employee records, HR-02 attendance/leave/overtime, HR-03 configurable payroll, HR-04 payroll
sync (inputs, approvals, GL), HR-05 skills and training, HR-06 recruitment and onboarding, HR-07 assets and admin
requests, HR-08 self-service, INT-06 parallel run. Each test makes its own employee so it doesn't depend on seed counts."""

import io
import os
import uuid
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE, headers_for, reauth
from p1_helpers import approve_all, h, ok, run_job

TODAY = date.today()
PERIOD = TODAY.isoformat()[:7]
MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]


def admin():
    return h("admin")


def new_person(company="JBE-PH", dept="Sales", base=50_000_00, roles=("staff",)):
    """A fresh platform user plus their employee record. Returns (employee, headers)."""
    email = f"hr-{uuid.uuid4().hex[:8]}@jbelite.demo"
    r = ok(requests.post(f"{BASE}/admin/users", headers=admin(), json={
        "email": email, "name": f"Test {email[3:9].upper()}", "role_ids": list(roles), "company_ids": [company],
        "department": dept}))
    emp = ok(requests.post(f"{BASE}/hr/employees", headers=h("finance"), json={
        "name": r["user"]["name"], "email": email, "company_id": company, "department": dept, "position": "Tester",
        "hire_date": "2024-01-15", "user_id": r["user"]["id"],
        "pay": {"basis": "monthly", "base_minor": base, "allowances": []},
        "gov_ids": {"tin": "123-456-789-000", "sss": "34-1234567-8"}, "bank": {"bank_name": "BPI", "account_no": "1234567890"}}))
    return emp, headers_for(email, r["temporary_password"])


def queue_input(emp, kind, amount_minor, currency="PHP", period=PERIOD, company="JBE-PH"):
    """Test-only path into the payroll inputs contract (normally expenses/KPI call inputs.queue)."""
    doc = {"_id": f"pin_test_{uuid.uuid4().hex[:12]}", "company_id": company, "currency": currency,
           "employee": {"id": emp["user_id"], "name": emp["name"]}, "employee_id": emp["id"], "kind": kind,
           "amount_minor": amount_minor, "label": f"Test {kind}", "period": period,
           "source": {"type": "test_hr", "id": uuid.uuid4().hex, "number": "T"}, "status": "pending", "run_id": None}
    MONGO.payroll_inputs.insert_one(doc)
    return doc["_id"]


def next_weekday(d: date) -> date:
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d


def semi_cycle():
    return 1 if TODAY.day <= 15 else 2


# ---------- HR-03 statutory arithmetic (unit) ----------

def test_hr03_ph_statutory_and_bir_withholding():
    from app.modules.hr.rules import DEFAULT_PAYROLL_CONFIG
    from app.modules.hr.statutory import contribution, payslip, withholding
    ph = DEFAULT_PAYROLL_CONFIG["JBE-PH"]
    sss, phic, hdmf = ph["statutory"]["contributions"]
    assert contribution(sss, 3_500_000) == (175_000, 350_000)       # MSC capped at 35,000
    assert contribution(sss, 300_000) == (25_000, 50_000)           # floor MSC 5,000
    assert contribution(phic, 3_500_000) == (87_500, 87_500)        # 5% split
    assert contribution(hdmf, 3_500_000) == (20_000, 20_000)        # capped at 200
    assert withholding(ph["statutory"]["withholding"], 2_000_000) == 0
    assert withholding(ph["statutory"]["withholding"], 3_217_500) == 170_130   # 15% over 20,833
    cfg = {**ph, "allowances": []}
    full = payslip(cfg=cfg, employee={"pay": {"basis": "monthly", "base_minor": 3_500_000}}, fraction=1.0,
                   attendance={}, ot_hours={}, inputs=[])
    half = payslip(cfg=cfg, employee={"pay": {"basis": "monthly", "base_minor": 3_500_000}}, fraction=0.5,
                   attendance={}, ot_hours={}, inputs=[])
    assert full["employee_contrib_minor"] == 282_500 and full["withholding_minor"] == 170_130
    assert half["net_minor"] * 2 == full["net_minor"]


def test_hr03_th_sg_us_tables():
    from app.modules.hr.rules import DEFAULT_PAYROLL_CONFIG as C
    from app.modules.hr.statutory import contribution, withholding
    assert contribution(C["JBE-TH"]["statutory"]["contributions"][0], 5_000_000) == (75_000, 75_000)  # SSO cap 750
    # 50,000 THB/month: 600k a year - 100k expenses - 60k allowance = 440k -> 7,500 + 14,000 = 21,500 / 12
    assert withholding(C["JBE-TH"]["statutory"]["withholding"], 5_000_000) == 179_167
    assert contribution(C["JBE-SG"]["statutory"]["contributions"][0], 1_000_000) == (160_000, 136_000)  # OW ceiling 8,000
    assert withholding(C["JBE-SG"]["statutory"]["withholding"], 1_000_000) == 0
    assert withholding(C["JBE-US"]["statutory"]["withholding"], 500_000) == 75_000


def test_hr03_payroll_config_validator_rejects_bad_tables():
    cur = ok(requests.get(f"{BASE}/admin/rules/payroll_config", headers=admin()))["value"]
    bad = {**cur, "JBE-PH": {**cur["JBE-PH"], "frequency": "weekly"}}
    r = requests.put(f"{BASE}/admin/rules/payroll_config", headers=admin(), json={"value": bad, "reason": "test"})
    assert r.status_code == 400 and "frequency" in r.text
    bad = {**cur, "JBE-PH": {**cur["JBE-PH"], "statutory": {**cur["JBE-PH"]["statutory"], "contributions": [
        {"code": "sss", "label": "SSS", "ee_pct": 120, "er_pct": 10}]}}}
    assert requests.put(f"{BASE}/admin/rules/payroll_config", headers=admin(), json={"value": bad, "reason": "test"}).status_code == 400
    r = requests.put(f"{BASE}/admin/rules/leave_policy", headers=admin(), json={"value": {"PH": {"vacation": {"days": 5}}}, "reason": "test"})
    assert r.status_code == 400


# ---------- HR-01 ----------

def test_hr01_employee_sensitive_fields_encrypted_and_masked():
    emp, _ = new_person()
    full = ok(requests.get(f"{BASE}/hr/employees/{emp['id']}", headers=h("hr")))
    assert full["gov_ids"]["tin"] == "123-456-789-000" and full["bank"]["account_no"] == "1234567890"
    masked = ok(requests.get(f"{BASE}/hr/employees/{emp['id']}", headers=h("ceo")))  # view-only role
    assert masked["gov_ids"]["tin"] == "•••• -000" and masked["bank"]["account_no"].endswith("7890")
    raw = MONGO.employees.find_one({"_id": emp["id"]})
    assert "123-456-789-000" not in str(raw) and raw["gov_ids_enc"]["tin"].startswith("gAAAA")


def test_hr01_org_chart_and_manager_loop_rejected():
    boss, _ = new_person()
    emp, _ = new_person()
    ok(requests.patch(f"{BASE}/hr/employees/{emp['id']}", headers=h("hr"), json={"manager_id": boss["id"]}))
    r = requests.patch(f"{BASE}/hr/employees/{boss['id']}", headers=h("hr"), json={"manager_id": emp["id"]})
    assert r.status_code == 400 and "loop" in r.text
    chart = ok(requests.get(f"{BASE}/hr/org/chart?company_id=JBE-PH", headers=h("hr")))

    def find(nodes, eid):
        for n in nodes:
            if n["id"] == eid:
                return n
            got = find(n["reports"], eid)
            if got:
                return got
    assert any(r["id"] == emp["id"] for r in find(chart["roots"], boss["id"])["reports"])
    deps = ok(requests.get(f"{BASE}/hr/departments?company_id=JBE-PH", headers=h("hr")))["items"]
    assert {"Sales", "HR"} <= {d["name"] for d in deps}
    r = requests.post(f"{BASE}/hr/employees", headers=h("hr"), json={"name": "Nobody", "company_id": "JBE-PH",
                                                                   "department": "Astrology"})
    assert r.status_code == 400


def test_hr01_rbac_staff_and_no_access():
    assert requests.get(f"{BASE}/hr/employees", headers=h("qa")).status_code == 403
    assert requests.post(f"{BASE}/hr/payroll/runs", headers=h("qa"), json={"company_id": "JBE-PH", "period": PERIOD}).status_code == 403
    assert requests.get(f"{BASE}/hr/employees", headers=h("ceo")).status_code == 200
    # the CEO has full rights on business modules (PLT-02); a view-only or unrelated role cannot create employees
    assert requests.post(f"{BASE}/hr/employees", headers=h("qa"), json={"name": "X Y", "company_id": "JBE-PH",
                                                                      "department": "Sales"}).status_code == 403
    # hr@ is scoped to JBE-PH
    th = ok(requests.get(f"{BASE}/hr/employees?company_id=JBE-TH", headers=h("finance")))["items"]
    if th:
        assert requests.get(f"{BASE}/hr/employees/{th[0]['id']}", headers=h("hr")).status_code == 404


# ---------- HR-02 ----------

def test_hr02_hr08_clock_in_and_out_from_self_service():
    emp, me = new_person()
    r = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "reason": "Test clock-in"}))
    assert r["status"] in ("present", "late") and r["time_in"]
    assert requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "reason": "Test clock-in"}).status_code == 409
    r = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "out"}))
    assert r["time_out"] and r["employee_id"] == emp["id"]
    att = ok(requests.get(f"{BASE}/hr/me/attendance", headers=me))
    assert att["today"]["time_out"]
    board = ok(requests.get(f"{BASE}/hr/attendance/board?company_id=JBE-PH", headers=h("hr")))
    assert next(i for i in board["items"] if i["employee_id"] == emp["id"])["status"] in ("present", "late")


def test_hr02_attendance_csv_import_and_monthly_summary():
    emp, _ = new_person()
    d1 = next_weekday(TODAY.replace(day=1))
    d2 = next_weekday(d1 + timedelta(days=1))
    csv = (f"employee_no,date,time_in,time_out\n{emp['employee_no']},{d1},08:05,17:10\n"
           f"{emp['employee_no']},{d2},09:15,18:00\nEMP-NOPE,{d1},08:00,17:00\n")
    r = ok(requests.post(f"{BASE}/hr/attendance/import", headers=h("hr"),
                         files={"file": ("bio.csv", csv.encode(), "text/csv")}))
    assert r["imported"] == 2 and len(r["errors"]) == 1
    s = ok(requests.get(f"{BASE}/hr/attendance/summary?company_id=JBE-PH&month={PERIOD}", headers=h("hr")))
    row = next(i for i in s["items"] if i["employee_id"] == emp["id"])
    assert row["present"] >= 1 and row["late"] >= 1 and row["late_minutes"] == 45
    a = MONGO.attendance.find_one({"employee_id": emp["id"], "date": d2.isoformat()})
    assert a["status"] == "late" and a["hours"] == 8.75 and a["user_id"] == emp["user_id"]


def test_hr02_hr08_leave_filing_approval_writes_attendance():
    emp, me = new_person()
    start = next_weekday(TODAY + timedelta(days=20))
    bal = ok(requests.get(f"{BASE}/hr/me/leave", headers=me))["balances"]
    assert next(b for b in bal if b["type"] == "vacation")["balance"] == 15
    req = ok(requests.post(f"{BASE}/hr/me/leave", headers=me, json={"type": "vacation", "start": start.isoformat(),
                                                                    "end": start.isoformat(), "reason": "Errand"}))
    assert req["status"] == "pending" and req["days"] == 1
    r = requests.post(f"{BASE}/hr/me/leave", headers=me, json={"type": "vacation", "start": start.isoformat(),
                                                               "end": start.isoformat()})
    assert r.status_code == 409  # overlapping
    too_many = requests.post(f"{BASE}/hr/me/leave", headers=me, json={
        "type": "sick", "start": (start + timedelta(days=7)).isoformat(), "end": (start + timedelta(days=40)).isoformat()})
    assert too_many.status_code == 400 and "Not enough" in too_many.text
    mine = ok(requests.get(f"{BASE}/hr/me/requests", headers=me))["items"]
    item = next(i for i in mine if i["id"] == req["id"])
    assert item["approval"]["waiting_on"] == "sales_manager" and item["approval"]["link"].startswith("/approvals/")
    approve_all(req["id"], ["salesmgr", "hr"])  # P21: department head, then HR
    assert ok(requests.get(f"{BASE}/hr/me/leave", headers=me))["items"][0]["status"] == "approved"
    a = MONGO.attendance.find_one({"employee_id": emp["id"], "date": start.isoformat()})
    assert a["status"] == "leave"
    assert requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "reason": "Test clock-in"}).status_code in (200, 409)


def test_hr02_overtime_and_cancel():
    emp, me = new_person()
    d = next_weekday(TODAY - timedelta(days=3))
    ot = ok(requests.post(f"{BASE}/hr/me/overtime", headers=me, json={"date": d.isoformat(), "hours": 2.5, "reason": "Shipment"}))
    assert ok(requests.post(f"{BASE}/hr/me/overtime/{ot['id']}/cancel", headers=me))["status"] == "cancelled"
    apr = MONGO.approvals.find_one({"doc_id": ot["id"]})
    assert apr["status"] == "cancelled"
    ot = ok(requests.post(f"{BASE}/hr/me/overtime", headers=me, json={"date": d.isoformat(), "hours": 2.5}))
    approve_all(ot["id"], ["salesmgr", "hr"])
    items = ok(requests.get(f"{BASE}/hr/overtime?employee_id={emp['id']}", headers=h("hr")))["items"]
    assert any(i["id"] == ot["id"] and i["status"] == "approved" for i in items)


def _chain(doc_id):
    return [s["role"] for s in MONGO.approvals.find_one({"doc_id": doc_id})["steps"]]


def _file_leave(me, days_ahead):
    start = next_weekday(TODAY + timedelta(days=days_ahead))
    return ok(requests.post(f"{BASE}/hr/me/leave", headers=me, json={
        "type": "vacation", "start": start.isoformat(), "end": start.isoformat(), "reason": "Chain check"}))


def test_p21_leave_and_overtime_chain_is_department_head_then_hr():
    _, me = new_person()
    assert _chain(_file_leave(me, 30)["id"]) == ["sales_manager", "hr_officer"]
    d = next_weekday(TODAY - timedelta(days=2))
    ot = ok(requests.post(f"{BASE}/hr/me/overtime", headers=me, json={"date": d.isoformat(), "hours": 1.5}))
    assert _chain(ot["id"]) == ["sales_manager", "hr_officer"]


def _retire(emp):
    """Manager-role test users would otherwise pile up and receive other tests' manager notifications."""
    MONGO.users.update_one({"_id": emp["user_id"]}, {"$set": {"active": False}})


def test_p21_department_head_leave_goes_to_hr_only():
    emp, me = new_person(roles=("sales_manager",))
    try:
        req = _file_leave(me, 31)
        assert _chain(req["id"]) == ["hr_officer"]
        ok(requests.post(f"{BASE}/hr/me/leave/{req['id']}/cancel", headers=me))
    finally:
        _retire(emp)


def test_p21_hr_officer_leave_goes_to_the_ceo():
    emp, me = new_person(dept="HR", roles=("hr_officer",))
    try:
        req = _file_leave(me, 32)
        assert _chain(req["id"]) == ["ceo"]
        approve_all(req["id"], ["ceo"])
        assert MONGO.leave_requests.find_one({"_id": req["id"]})["status"] == "approved"
    finally:
        _retire(emp)


def test_p21_migration_moves_only_untouched_leave_chains():
    from app.seed.rules import DEFAULT_MATRIX, P21_OLD_LEAVE_CHAIN, p21_leave_chain_updates
    edited = [{"up_to": None, "approver_role": "dept_manager"}, {"up_to": None, "approver_role": "ceo"}]
    moves = p21_leave_chain_updates({"leave": P21_OLD_LEAVE_CHAIN, "overtime": edited})
    assert moves == {"value.leave": DEFAULT_MATRIX["leave"]}
    assert [t["approver_role"] for t in DEFAULT_MATRIX["leave"]] == ["dept_manager", "hr_officer"]
    from app.rules.authority import _validate
    _validate(DEFAULT_MATRIX)  # the matrix an admin saves back must pass the validator
    assert p21_leave_chain_updates({"leave": DEFAULT_MATRIX["leave"], "overtime": edited}) == {}


# ---------- HR-04 payroll sync ----------

def _run_for(emp, period=PERIOD):
    return ok(requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json={
        "company_id": "JBE-PH", "period": period, "cycle": semi_cycle(), "employee_ids": [emp["id"]]}))


def test_hr04_payroll_run_with_reimbursement_and_commission_posts_balanced_journal():
    emp, me = new_person(base=60_000_00)
    reimb = queue_input(emp, "reimbursement", 1_500_00)
    comm = queue_input(emp, "commission", 3_000_00)
    usd = queue_input(emp, "reimbursement", 100_00, currency="USD")
    adv = queue_input(emp, "advance_deduction", 500_00)
    run = _run_for(emp)
    assert run["status"] == "draft" and run["employee_count"] == 1
    run = ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    t = run["totals"]
    assert t["commission_minor"] == 3_000_00 and t["reimbursement_minor"] > 1_500_00 + 100_00  # USD converted to PHP
    assert t["advance_deductions_minor"] == 500_00 and t["employee_contrib_minor"] > 0
    for i in (reimb, comm, usd, adv):
        assert MONGO.payroll_inputs.find_one({"_id": i})["status"] == "in_run"
    detail = ok(requests.get(f"{BASE}/hr/payroll/runs/{run['id']}", headers=h("hr")))
    assert detail["balance"]["balanced"] and len(detail["payslips"]) == 1
    slip = ok(requests.get(f"{BASE}/hr/payslips/{detail['payslips'][0]['id']}", headers=h("hr")))
    codes = {ln["code"] for ln in slip["lines"]}
    assert {"basic", "commission", "reimbursement", "advance", "ee_sss", "er_sss", "withholding"} <= codes
    # employee can't see it before approval
    assert ok(requests.get(f"{BASE}/hr/me/payslips", headers=me))["items"] == []
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")))
    approve_all(run["id"], ["finance"])
    run = ok(requests.get(f"{BASE}/hr/payroll/runs/{run['id']}", headers=h("hr")))
    assert run["status"] == "approved" and len(run["journals"]) == 1
    je = ok(requests.get(f"{BASE}/finance/journals/{run['journals'][0]['id']}", headers=h("finance")))
    dr = sum(ln["debit_minor"] for ln in je["lines"])
    assert dr == sum(ln["credit_minor"] for ln in je["lines"]) > 0
    by = {ln["account"]: ln for ln in je["lines"] if ln.get("debit_minor") or ln.get("credit_minor")}
    assert by["2340"]["debit_minor"] == 3_000_00 and by["2330"]["debit_minor"] == t["reimbursement_minor"]
    assert by["1250"]["credit_minor"] == 500_00 and by["2300"]["credit_minor"] == t["net_minor"]
    notes = ok(requests.get(f"{BASE}/notifications", headers=h("accountant")))
    assert any(run["number"] in n["title"] for n in notes["items"])
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/paid", headers=h("hr"), json={}))
    run = ok(requests.get(f"{BASE}/hr/payroll/runs/{run['id']}", headers=h("hr")))
    assert run["status"] == "paid" and len(run["journals"]) == 2
    assert all(MONGO.payroll_inputs.find_one({"_id": i})["status"] == "paid" for i in (reimb, comm, usd, adv))
    mine = ok(requests.get(f"{BASE}/hr/me/payslips", headers=me))["items"]
    assert len(mine) == 1 and mine[0]["net_minor"] == t["net_minor"]


def test_hr04_one_run_per_employee_per_cycle_and_cancel_releases_inputs():
    emp, _ = new_person()
    pid = queue_input(emp, "reimbursement", 999_00)
    run = _run_for(emp)
    assert requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json={
        "company_id": "JBE-PH", "period": PERIOD, "cycle": semi_cycle(), "employee_ids": [emp["id"]]}).status_code == 409
    assert requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json={
        "company_id": "JBE-PH", "period": PERIOD, "cycle": 0}).status_code == 400  # PH is semi-monthly
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    assert MONGO.payroll_inputs.find_one({"_id": pid})["status"] == "in_run"
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")))
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/cancel", headers=h("hr"), json={"reason": "test"}))
    i = MONGO.payroll_inputs.find_one({"_id": pid})
    assert i["status"] == "pending" and i["run_id"] is None
    assert MONGO.approvals.find_one({"doc_id": run["id"]})["status"] == "cancelled"
    MONGO.payroll_inputs.update_one({"_id": pid}, {"$set": {"status": "cancelled"}})  # keep the dev DB tidy


def test_hr04_absence_and_overtime_flow_into_pay():
    emp, me = new_person(base=44_000_00)
    start = TODAY.replace(day=1) if semi_cycle() == 1 else TODAY.replace(day=16)
    d1 = next_weekday(start)
    MONGO.attendance.update_one({"employee_id": emp["id"], "date": d1.isoformat()}, {"$set": {
        "company_id": "JBE-PH", "employee_id": emp["id"], "user_id": emp["user_id"], "date": d1.isoformat(),
        "status": "absent", "hours": 0, "late_minutes": 0, "source": "test"}, "$setOnInsert": {"_id": uuid.uuid4().hex}},
        upsert=True)
    d2 = next_weekday(d1 + timedelta(days=1))
    ot = ok(requests.post(f"{BASE}/hr/me/overtime", headers=me, json={"date": d2.isoformat(), "hours": 2}))
    approve_all(ot["id"], ["salesmgr", "hr"])
    run = _run_for(emp)
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    slip = ok(requests.get(f"{BASE}/hr/payroll/runs/{run['id']}", headers=h("hr")))["payslips"][0]
    full = ok(requests.get(f"{BASE}/hr/payslips/{slip['id']}", headers=h("hr")))
    lines = {ln["code"]: ln["amount_minor"] for ln in full["lines"]}
    assert lines["absences"] == -200_000      # 44,000 / 22 days
    assert lines["ot_regular"] == 62_500      # 2 h x 250/h x 1.25
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))


def test_hr08_staff_cannot_see_other_payslips():
    seeded = MONGO.payslips.find_one({"status": "paid", "user_id": {"$nin": [None, "usr_qa"]}})
    if not seeded:
        pytest.skip("no paid payslips seeded")
    assert requests.get(f"{BASE}/hr/payslips/{seeded['_id']}", headers=h("qa")).status_code == 403
    assert requests.get(f"{BASE}/hr/me/payslips/{seeded['_id']}", headers=h("qa")).status_code == 404
    mine = ok(requests.get(f"{BASE}/hr/me/payslips", headers=h("qa")))["items"]
    assert all(s["user_id"] == "usr_qa" for s in mine)
    prof = ok(requests.get(f"{BASE}/hr/me", headers=h("qa")))
    assert prof["user_id"] == "usr_qa" and "pay" not in prof
    assert all(v.startswith("••••") for v in prof["gov_ids"].values())


def test_hr08_admin_without_employee_record_gets_clear_404():
    r = requests.get(f"{BASE}/hr/me", headers=admin())
    assert r.status_code in (200, 404)
    if r.status_code == 404:
        assert "employee record" in r.text


# ---------- HR-05 ----------

def test_hr05_skills_matrix_for_dispatch_and_cert_expiry_alert():
    emp, _ = new_person(dept="Service")
    skill = f"Handler model {uuid.uuid4().hex[:5]}"
    ok(requests.put(f"{BASE}/hr/skills", headers=h("hr"), json={"employee_id": emp["id"], "skill": skill, "level": 4}))
    cert = ok(requests.post(f"{BASE}/hr/certifications", headers=h("hr"), json={
        "employee_id": emp["id"], "name": f"{skill} certified", "expires_on": (TODAY + timedelta(days=5)).isoformat()}))
    m = ok(requests.get(f"{BASE}/hr/skills/matrix", headers=h("hr"), params={"skill": skill.lower()}))
    assert m["items"][0]["employee_id"] == emp["id"] and m["items"][0]["level"] == 4
    assert m["items"][0]["user_id"] == emp["user_id"] and f"{skill} certified" in m["items"][0]["certifications"]
    run_job("hr_cert_expiry")
    c = next(c for c in ok(requests.get(f"{BASE}/hr/certifications?employee_id={emp['id']}", headers=h("hr")))["items"]
             if c["id"] == cert["id"])
    assert c["alerted_at"] and c["state"] == "expiring"
    notes = ok(requests.get(f"{BASE}/notifications", headers=h("hr")))["items"]
    assert any(skill in n["title"] for n in notes)
    t = ok(requests.post(f"{BASE}/hr/trainings", headers=h("hr"), json={
        "title": "Calibration", "company_id": "JBE-PH", "date": TODAY.isoformat(), "hours": 4, "skill": skill + " B",
        "skill_level": 3, "attendee_ids": [emp["id"]]}))
    ok(requests.post(f"{BASE}/hr/trainings/{t['id']}/attendance", headers=h("hr"), json={"employee_id": emp["id"],
                                                                                       "status": "completed"}))
    m = ok(requests.get(f"{BASE}/hr/skills/matrix", headers=h("hr"), params={"skill": skill + " B"}))
    assert m["items"][0]["level"] == 3


# ---------- HR-06 ----------

def test_hr06_requisition_to_hire_creates_employee_and_onboarding():
    req = ok(requests.post(f"{BASE}/hr/requisitions", headers=h("hr"), json={
        "company_id": "JBE-PH", "department": "Service", "position": "Service Technician", "headcount": 1}))
    c = ok(requests.post(f"{BASE}/hr/candidates", headers=h("hr"), json={"requisition_id": req["id"], "name": "Test Hire"}))
    assert requests.post(f"{BASE}/hr/candidates/{c['id']}/hire", headers=h("hr"), json={
        "hire_date": TODAY.isoformat(), "base_minor": 30_000_00}).status_code == 409
    for st in ("screening", "interview", "offer"):
        ok(requests.post(f"{BASE}/hr/candidates/{c['id']}/stage", headers=h("hr"), json={"stage": st}))
    r = ok(requests.post(f"{BASE}/hr/candidates/{c['id']}/hire", headers=h("hr"), json={
        "hire_date": TODAY.isoformat(), "base_minor": 30_000_00}))
    emp = ok(requests.get(f"{BASE}/hr/employees/{r['employee_id']}", headers=h("hr")))
    assert emp["position"] == "Service Technician" and emp["employment_type"] == "probationary"
    onb = next(o for o in ok(requests.get(f"{BASE}/hr/onboarding", headers=h("hr")))["items"] if o["id"] == r["onboarding_id"])
    assert len(onb["items"]) >= 3 and not any(i["done"] for i in onb["items"])
    key = onb["items"][0]["key"]
    onb = ok(requests.post(f"{BASE}/hr/onboarding/{onb['id']}/items/{key}", headers=h("hr"), json={"done": True}))
    assert onb["items"][0]["done"] and onb["items"][0]["done_by"]
    reqs = ok(requests.get(f"{BASE}/hr/requisitions?status=all", headers=h("hr")))["items"]
    assert next(x for x in reqs if x["id"] == req["id"])["status"] == "filled"


# ---------- HR-07 ----------

def test_hr07_asset_assign_return_and_admin_request_flow():
    emp, me = new_person()
    a = ok(requests.post(f"{BASE}/hr/assets", headers=h("hr"), json={"company_id": "JBE-PH", "name": "Test laptop"}))
    a = ok(requests.post(f"{BASE}/hr/assets/{a['id']}/assign", headers=h("hr"), json={"employee_id": emp["id"]}))
    assert a["status"] == "assigned"
    assert any(x["tag"] == a["tag"] for x in ok(requests.get(f"{BASE}/hr/me", headers=me))["assets"])
    assert requests.post(f"{BASE}/hr/assets/{a['id']}/assign", headers=h("hr"), json={"employee_id": emp["id"]}).status_code == 409
    a = ok(requests.post(f"{BASE}/hr/assets/{a['id']}/return", headers=h("hr"), json={"condition": "damaged"}))
    assert a["status"] == "repair" and a["assigned_to"] is None
    r = ok(requests.post(f"{BASE}/hr/me/requests", headers=me, json={"type": "coe", "details": "For a bank loan"}))
    assert r["status"] == "pending"
    assert requests.post(f"{BASE}/hr/admin-requests/{r['id']}/done", headers=h("hr"), json={}).status_code == 409
    approve_all(r["id"], ["hr"])  # FIN-18: HR decides admin requests, not the department head
    done = ok(requests.post(f"{BASE}/hr/admin-requests/{r['id']}/done", headers=h("hr"), json={"note": "Released"}))
    assert done["status"] == "done"
    mine = ok(requests.get(f"{BASE}/hr/me/requests", headers=me))["items"]
    assert next(i for i in mine if i["id"] == r["id"])["approval"]["status"] == "approved"


# ---------- INT-06 ----------

def test_int06_parallel_run_csv_import_flags_differences():
    emp, _ = new_person(base=40_000_00)
    period = "2025-06"  # unseeded period inside the allowed window; rows are matched by this test's employee
    run = ok(requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json={
        "company_id": "JBE-PH", "period": period, "cycle": 1, "employee_ids": [emp["id"]]}))
    run = ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    net = run["totals"]["net_minor"]
    csv = f"employee_no,name,gross,deductions,net\n{emp['employee_no']},{emp['name']},0,0,{net / 100:.2f}\nLEG-999,Ghost,100,0,100\n"
    ok(requests.post(f"{BASE}/hr/parallel/import", headers=h("hr"), data={"company_id": "JBE-PH", "period": period},
                     files={"file": ("register.csv", csv.encode(), "text/csv")}))
    cmp = ok(requests.get(f"{BASE}/hr/parallel/compare", headers=h("hr"), params={"company_id": "JBE-PH", "period": period}))
    rows = {r["employee_no"]: r for r in cmp["items"]}
    assert rows[emp["employee_no"]]["status"] == "match" and not rows[emp["employee_no"]]["flagged"]
    assert rows["LEG-999"]["status"] == "missing_in_platform"
    csv2 = f"employee_no,net\n{emp['employee_no']},{net / 100 + 25:.2f}\n"
    ok(requests.post(f"{BASE}/hr/parallel/import", headers=h("hr"), data={"company_id": "JBE-PH", "period": period},
                     files={"file": ("register.csv", csv2.encode(), "text/csv")}))
    cmp = ok(requests.get(f"{BASE}/hr/parallel/compare", headers=h("hr"), params={"company_id": "JBE-PH", "period": period}))
    row = next(r for r in cmp["items"] if r["employee_no"] == emp["employee_no"])
    assert row["status"] == "difference" and row["diff_minor"] == -2500
    pulled = ok(requests.post(f"{BASE}/hr/parallel/pull", headers=h("hr"), json={"company_id": "JBE-PH", "period": period}))
    assert pulled["rows"] >= 1
    bad = requests.post(f"{BASE}/hr/parallel/import", headers=h("hr"), data={"company_id": "JBE-PH", "period": period},
                        files={"file": ("x.csv", b"foo,bar\n1,2\n", "text/csv")})
    assert bad.status_code == 400
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))


# ---------- QA regressions (P5 HR fixes) ----------

def _pool(fn, items, n=4):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(fn, items))


def _body(emp, cycle=None, period=PERIOD):
    return {"company_id": "JBE-PH", "period": period, "cycle": cycle or semi_cycle(), "employee_ids": [emp["id"]]}


def test_qa_hr01_concurrent_runs_for_one_employee_create_exactly_one():
    emp, _ = new_person()
    res = _pool(lambda _: requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json=_body(emp)), range(5), 5)
    codes = sorted(r.status_code for r in res)
    assert codes == [200, 409, 409, 409, 409], codes
    live = list(MONGO.payroll_runs.find({"employee_ids": emp["id"], "period": PERIOD, "cycle": semi_cycle(),
                                         "status": {"$ne": "cancelled"}}))
    assert len(live) == 1
    cov = MONGO.payroll_coverage.find_one({"_id": f"JBE-PH:{PERIOD}:{semi_cycle()}:{emp['id']}"})
    assert cov["run_id"] == live[0]["_id"]
    ok(requests.post(f"{BASE}/hr/payroll/runs/{live[0]['_id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))
    assert MONGO.payroll_coverage.count_documents({"run_id": live[0]["_id"]}) == 0
    again = _run_for(emp)  # cancelling released the slot
    ok(requests.post(f"{BASE}/hr/payroll/runs/{again['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))


def test_qa_hr02_concurrent_computes_book_each_input_once():
    emp, _ = new_person()
    r1 = ok(requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json=_body(emp, 1)))
    r2 = ok(requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json=_body(emp, 2)))
    pid = queue_input(emp, "commission", 7_777_00)
    res = _pool(lambda rid: requests.post(f"{BASE}/hr/payroll/runs/{rid}/compute", headers=h("hr")), [r1["id"], r2["id"]], 2)
    assert [r.status_code for r in res] == [200, 200]
    runs = [ok(requests.get(f"{BASE}/hr/payroll/runs/{rid}", headers=h("hr"))) for rid in (r1["id"], r2["id"])]
    assert sum(r["totals"]["commission_minor"] for r in runs) == 7_777_00
    holder = MONGO.payroll_inputs.find_one({"_id": pid})
    assert holder["status"] == "in_run"
    assert [r["id"] for r in runs if r["totals"]["commission_minor"]] == [holder["run_id"]]
    assert all((pid in r["input_ids"]) == (r["id"] == holder["run_id"]) for r in runs)
    # the same run computed twice at once still ends with one payslip and the input once
    res = _pool(lambda _: requests.post(f"{BASE}/hr/payroll/runs/{holder['run_id']}/compute", headers=h("hr")), range(3), 3)
    assert 200 in [r.status_code for r in res] and all(r.status_code in (200, 409) for r in res)
    assert MONGO.payslips.count_documents({"run_id": holder["run_id"]}) == 1
    assert ok(requests.get(f"{BASE}/hr/payroll/runs/{holder['run_id']}", headers=h("hr")))["totals"]["commission_minor"] == 7_777_00
    for r in runs:
        ok(requests.post(f"{BASE}/hr/payroll/runs/{r['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))
    assert MONGO.payroll_inputs.find_one({"_id": pid})["status"] == "pending"
    MONGO.payroll_inputs.update_one({"_id": pid}, {"$set": {"status": "cancelled"}})


def test_qa_hr03_concurrent_mark_paid_runs_side_effects_once():
    emp, _ = new_person()
    pid = queue_input(emp, "reimbursement", 450_00)
    run = _run_for(emp)
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")))
    approve_all(run["id"], ["finance"])
    res = _pool(lambda _: requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/paid", headers=h("hr"), json={}), range(4))
    assert sorted(r.status_code for r in res) == [200, 409, 409, 409]
    detail = ok(requests.get(f"{BASE}/hr/payroll/runs/{run['id']}", headers=h("hr")))
    assert detail["status"] == "paid" and len(detail["journals"]) == 2
    assert MONGO.audit_log.count_documents({"action": "payroll.paid", "entity_id": run["id"]}) == 1
    assert MONGO.notifications.count_documents({"entity_id": run["id"], "title": {"$regex": "^Your payslip"}}) == 1
    assert MONGO.payroll_inputs.find_one({"_id": pid})["status"] == "paid"


def test_qa_hr04_period_must_be_in_a_sensible_window():
    emp, _ = new_person()
    nxt = date(TODAY.year + (TODAY.month + 12) // 12, (TODAY.month + 12) % 12 + 1, 1).isoformat()[:7]  # 13 months on
    for period in ("2152-01", "2164-08", "1999-12", "2026-13", nxt):
        for body in ({"company_id": "JBE-PH", "period": period, "cycle": 1}, _body(emp, 1, period)):
            r = requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json=body)
            assert r.status_code in (400, 422) and r.status_code != 200, (period, r.text)
    r = requests.post(f"{BASE}/hr/payroll/runs", headers=h("hr"), json={**_body(emp), "employee_ids": []})
    assert r.status_code == 400  # an empty off-cycle selection is not a regular run


def test_qa_hr05_rejected_run_releases_inputs_and_coverage():
    emp, _ = new_person()
    pid = queue_input(emp, "reimbursement", 321_00)
    run = _run_for(emp)
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    assert MONGO.payroll_inputs.find_one({"_id": pid})["status"] == "in_run"
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")))
    apr = next(a for a in ok(requests.get(f"{BASE}/approvals/inbox", headers=h("finance")))["items"] if a["doc_id"] == run["id"])
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h("finance"), json={"approve": False, "comment": "Wrong"}))
    r = ok(requests.get(f"{BASE}/hr/payroll/runs/{run['id']}", headers=h("hr")))
    assert r["status"] == "rejected" and r["rejected_comment"] == "Wrong"
    i = MONGO.payroll_inputs.find_one({"_id": pid})
    assert i["status"] == "pending" and i["run_id"] is None
    assert MONGO.payroll_coverage.count_documents({"run_id": run["id"]}) == 0
    # the employee is free for another run; the rejected run can't take them back while it exists
    other = _run_for(emp)
    assert requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")).status_code == 409
    ok(requests.post(f"{BASE}/hr/payroll/runs/{other['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))
    # once it is free again, resubmitting recomputes and claims the employee and the input again
    r = ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")))
    assert r["status"] == "pending_approval"
    assert MONGO.payroll_inputs.find_one({"_id": pid})["run_id"] == run["id"]
    assert MONGO.payroll_coverage.count_documents({"run_id": run["id"]}) == 1
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/cancel", headers=h("hr"), json={"reason": "test cleanup"}))
    MONGO.payroll_inputs.update_one({"_id": pid}, {"$set": {"status": "cancelled"}})


def test_qa_hr06_sensitive_fields_least_privilege():
    emp, _ = new_person()
    hr = ok(requests.get(f"{BASE}/hr/employees/{emp['id']}", headers=h("hr")))
    assert hr["gov_ids"]["tin"] == "123-456-789-000" and hr["bank"]["account_no"] == "1234567890"
    assert hr["sensitive_visible"] is True
    fin = ok(requests.get(f"{BASE}/hr/employees/{emp['id']}", headers=h("finance")))  # has hr:edit, but isn't HR
    assert fin["gov_ids"]["tin"].startswith("••••") and fin["gov_ids"]["sss"].startswith("••••")
    assert fin["bank"]["account_no"] == "1234567890" and fin["bank_visible"] and not fin["sensitive_visible"]
    ceo = ok(requests.get(f"{BASE}/hr/employees/{emp['id']}", headers=h("ceo")))
    assert ceo["bank"]["account_no"].startswith("••••") and not ceo["bank_visible"]


def test_qa_hr06_hr_officer_cannot_change_own_pay_or_position():
    emp, me = new_person(roles=("hr_officer",))
    for change in ({"pay": {"basis": "monthly", "base_minor": 999_999_00, "allowances": []}}, {"position": "HR Director"},
                   {"status": "inactive"}, {"department": "Finance"}):
        r = requests.patch(f"{BASE}/hr/employees/{emp['id']}", headers=me, json=change)
        assert r.status_code == 403, (change, r.text)
    assert MONGO.employees.find_one({"_id": emp["id"]})["pay"]["base_minor"] == 50_000_00
    # the edit form resends unchanged pay and position with a contact change: allowed
    ok(requests.patch(f"{BASE}/hr/employees/{emp['id']}", headers=me, json={
        "phone": "+63 900 000 0000", "position": "Tester", "pay": {"basis": "monthly", "base_minor": 50_000_00, "allowances": []}}))
    other, _ = new_person()
    ok(requests.patch(f"{BASE}/hr/employees/{other['id']}", headers=me, json={"position": "Senior Tester"}))
    r = requests.patch(f"{BASE}/hr/employees/{other['id']}", headers=me, json={"user_id": emp["user_id"]})
    assert r.status_code == 403


def test_qa_hr07_one_off_commission_taxed_at_marginal_rate():
    from app.modules.hr.rules import DEFAULT_PAYROLL_CONFIG as C
    from app.modules.hr.statutory import bracket_tax, payslip
    ph = C["JBE-PH"]
    emp = {"pay": {"basis": "monthly", "base_minor": 3_000_000}}
    plain = payslip(cfg=ph, employee=emp, fraction=0.5, attendance={}, ot_hours={}, inputs=[])
    lines = {ln["code"]: ln["amount_minor"] for ln in plain["lines"]}
    # QA hand-checked values for 30,000/month semi-monthly with no one-offs stay as they were
    assert (lines["ee_sss"], lines["ee_philhealth"], lines["ee_pagibig"], lines["withholding"]) == (75_000, 37_500, 10_000, 61_628)
    comm = payslip(cfg=ph, employee=emp, fraction=0.5, attendance={}, ot_hours={},
                   inputs=[{"id": "c", "kind": "commission", "amount_minor": 2_000_000, "label": "Deal"}])
    regular = round((plain["taxable_minor"] - plain["employee_contrib_minor"]) / 0.5)
    br = ph["statutory"]["withholding"]["brackets"]
    assert comm["withholding_minor"] == 61_628 + bracket_tax(br, regular + 2_000_000) - bracket_tax(br, regular)
    # TH 50,000/month plus a 100,000 commission: 591k regular a year -> 431k taxable (20,600 tax); with the commission
    # 531k (32,150): the commission adds 11,550 on top of the regular 1,716.67 a month
    th = {**C["JBE-TH"], "allowances": []}
    emp = {"pay": {"basis": "monthly", "base_minor": 5_000_000}}
    assert payslip(cfg=th, employee=emp, fraction=1.0, attendance={}, ot_hours={}, inputs=[])["withholding_minor"] == 171_667
    assert payslip(cfg=th, employee=emp, fraction=1.0, attendance={}, ot_hours={}, inputs=[
        {"id": "c", "kind": "commission", "amount_minor": 10_000_000, "label": "Deal"}])["withholding_minor"] == 171_667 + 1_155_000


def test_qa_hr_finance_submitted_th_payroll_is_approved_by_the_ceo():
    emp, _ = new_person(company="JBE-TH")
    run = ok(requests.post(f"{BASE}/hr/payroll/runs", headers=h("finance"), json={
        "company_id": "JBE-TH", "period": PERIOD, "cycle": 0, "employee_ids": [emp["id"]]}))
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("finance")))
    run = ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("finance")))
    assert run["status"] == "pending_approval"
    apr = MONGO.approvals.find_one({"_id": run["approval_id"]})
    assert [s["role"] for s in apr["steps"]] == ["ceo"]
    approve_all(run["id"], ["ceo"])
    assert ok(requests.get(f"{BASE}/hr/payroll/runs/{run['id']}", headers=h("finance")))["status"] == "approved"


def test_qa_hr09_parallel_submits_create_one_chain_and_paid_on_is_validated():
    emp, _ = new_person()
    queue_input(emp, "reimbursement", 300_00)
    run = _run_for(emp)
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    res = _pool(lambda _: requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")), range(5))
    assert sorted(r.status_code for r in res).count(200) == 1
    assert MONGO.approvals.count_documents({"doc_type": "payroll", "doc_id": run["id"], "status": "pending"}) == 1
    approve_all(run["id"], ["finance"])
    url = f"{BASE}/hr/payroll/runs/{run['id']}/paid"
    for bad in ("garbage", "1990-01-01", (TODAY + timedelta(days=3)).isoformat()):
        assert requests.post(url, headers=h("hr"), json={"paid_on": bad}).status_code == 400, bad
    assert ok(requests.post(url, headers=h("hr"), json={}))["status"] == "paid"


def test_qa_hr10_hr_officer_cannot_change_own_bank_details():
    me = MONGO.employees.find_one({"user_id": "usr_hr"})
    r = requests.patch(f"{BASE}/hr/employees/{me['_id']}", headers=h("hr"), json={"bank": {"account_no": "999000111"}})
    assert r.status_code == 403 and "bank" in r.text


def test_audit_hr04_submit_refuses_while_a_recompute_is_running():
    """A submit landing during a recompute used to overwrite it, and the compute's fallback then freed the
    inputs and employees of a run awaiting approval (paid twice by the next run)."""
    from app.core.ids import now
    emp, _ = new_person()
    queue_input(emp, "reimbursement", 200_00)
    run = _run_for(emp)
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/compute", headers=h("hr")))
    MONGO.payroll_runs.update_one({"_id": run["id"]}, {"$set": {"computing_at": now()}})
    r = requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr"))
    assert r.status_code == 409, r.text
    assert MONGO.payroll_runs.find_one({"_id": run["id"]})["status"] == "computed"
    assert not MONGO.approvals.count_documents({"doc_type": "payroll", "doc_id": run["id"]})
    MONGO.payroll_runs.update_one({"_id": run["id"]}, {"$unset": {"computing_at": ""}})
    assert ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/submit", headers=h("hr")))["status"] in (
        "pending_approval", "approved")
    ok(requests.post(f"{BASE}/hr/payroll/runs/{run['id']}/cancel", headers=h("hr"), json={"reason": "test"}))
