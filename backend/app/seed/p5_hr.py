"""P5 HR seed (synthetic, deterministic, marked seed "p5"): an employee per seeded user plus synthetic staff in every
company, two months of attendance, leave and overtime in every state, skills, trainings and certifications, recruitment,
assets and admin requests. `seed_payroll` runs last: last month's payroll for each company, approved, posted and paid,
consuming the payroll inputs the expenses and KPI seeds queued for that month or earlier."""

import hashlib
from datetime import date, datetime, time, timedelta

from app.core import approvals
from app.core.ids import new_id, now
from app.core.dates import local_today, TZ
from app.modules.hr.common import working_days

SEED = "p5"
ROLE_POS = {
    "ceo": ("Management", "President"), "finance_manager": ("Finance", "Finance Manager"),
    "sales_manager": ("Sales", "Sales Manager"), "accountant": ("Finance", "Accountant"),
    "sales_rep": ("Sales", "Sales Representative"), "purchasing_manager": ("Purchasing", "Purchasing Manager"),
    "purchasing_officer": ("Purchasing", "Purchasing Officer"), "logistics_manager": ("Logistics", "Logistics Manager"),
    "logistics_officer": ("Logistics", "Logistics Officer"), "service_manager": ("Service", "Service Manager"),
    "service_engineer": ("Service", "Field Service Engineer"), "hr_officer": ("HR", "HR Officer"),
    "staff": ("Sales", "Sales Coordinator"),
}
# monthly base pay in the company currency (major units), synthetic
BASE = {"usr_ceo": 350_000, "usr_fin": 130_000, "usr_salesmgr": 120_000, "usr_acct": 45_000, "usr_rep_ph": 35_000,
        "usr_rep_th": 45_000, "usr_rep_sg": 6_500, "usr_purmgr": 115_000, "usr_purofc": 32_000, "usr_logmgr": 110_000,
        "usr_logofc": 26_000, "usr_svcmgr": 125_000, "usr_fse_ph": 38_000, "usr_fse_th": 40_000, "usr_hr": 55_000,
        "usr_qa": 28_000}
MANAGER = {"usr_fin": "usr_ceo", "usr_salesmgr": "usr_ceo", "usr_purmgr": "usr_ceo", "usr_logmgr": "usr_ceo",
           "usr_svcmgr": "usr_ceo", "usr_hr": "usr_ceo", "usr_acct": "usr_fin", "usr_rep_ph": "usr_salesmgr",
           "usr_rep_th": "usr_salesmgr", "usr_rep_sg": "usr_salesmgr", "usr_qa": "usr_salesmgr",
           "usr_purofc": "usr_purmgr", "usr_logofc": "usr_logmgr", "usr_fse_ph": "usr_svcmgr", "usr_fse_th": "usr_svcmgr"}
# synthetic staff without platform accounts: key, name, company, department, position, manager key, base, basis
SYNTHETIC = [
    ("maria", "Maria Santos", "JBE-PH", "Logistics", "Warehouse Coordinator", "usr_logmgr", 1_150, "daily"),
    ("jun", "Jun Dela Cruz", "JBE-PH", "Service", "Service Technician", "usr_svcmgr", 30_000, "monthly"),
    ("nattaya", "Nattaya Srisuk", "JBE-TH", "Finance", "Accountant", "usr_fin", 38_000, "monthly"),
    ("prasert", "Prasert Boonmee", "JBE-TH", "Logistics", "Logistics Officer", "usr_logmgr", 28_000, "monthly"),
    ("daniel", "Daniel Lim", "JBE-SG", "Service", "Field Service Engineer", "usr_svcmgr", 5_800, "monthly"),
    ("priya", "Priya Nair", "JBE-SG", "Finance", "Finance Executive", "usr_fin", 5_200, "monthly"),
    ("michael", "Michael Carter", "JBE-US", "Sales", "Regional Sales Manager", "usr_ceo", 9_000, "monthly"),
    ("jessica", "Jessica Reyes", "JBE-US", "Sales", "Sales Coordinator", "michael", 4_500, "monthly"),
]
GOV = {"PH": ("tin", "sss", "philhealth", "pagibig"), "TH": ("tax_id", "sso"), "SG": ("nric",), "US": ("ssn",)}
BANKS = {"PH": "BPI", "TH": "Kasikornbank", "SG": "DBS", "US": "Chase"}


def _h(*parts) -> int:
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest(), 16)


def _digits(seed: str, n: int) -> str:
    return str(_h(seed))[:n]


def last_month() -> tuple[date, date]:
    first = local_today().replace(day=1)
    end = first - timedelta(days=1)
    return end.replace(day=1), end


async def _wd(start: date, end: date, n: int) -> date:
    days = await working_days(start, end)
    return days[min(n, len(days) - 1)]


async def _decide_all(apr: dict, *, approve: bool = True, comment: str | None = None):
    """Walk an approval through its chain with a real user holding each step's role."""
    from app.core.db import db
    while apr["status"] == "pending":
        role = apr["steps"][apr["current"]]["role"]
        # decide() only accepts approvers whose companies cover the approval (P24), so pick one in scope
        scope = {"company_ids": {"$in": ["*", apr["company_id"]]}} if apr.get("company_id") else {}
        u = await db.users.find_one({"role_ids": role, "active": True, "_id": {"$ne": apr["requester"]["id"]}, **scope})
        if not u:
            u = await db.users.find_one({"_id": "usr_admin"})
        apr = await approvals.decide(apr["_id"], u, approve, comment or (None if approve else "Not this time"))
    return apr


async def seed_people(db):
    from app.modules.hr import admin as adm
    from app.modules.hr import time as tm
    from app.modules.hr.employees import create_employee, ensure_departments
    from app.modules.hr.talent import make_onboarding

    for cid in ("JBE-PH", "JBE-TH", "JBE-SG", "JBE-US"):
        await ensure_departments(cid)
    await db.users.update_one({"_id": "usr_hr", "department": {"$in": [None, ""]}}, {"$set": {"department": "HR"}})

    today = local_today()
    emps: dict = {}
    users = {u["_id"]: u async for u in db.users.find({"_id": {"$in": list(BASE)}})}
    order = ["usr_ceo"] + [u for u in BASE if u != "usr_ceo"]
    for i, uid in enumerate(order):
        u = users.get(uid)
        if not u:
            continue
        existing = await db.employees.find_one({"user_id": uid})
        if existing:  # a test or an import linked this user already: reuse it
            emps[uid] = existing
            continue
        role = (u.get("role_ids") or ["staff"])[0]
        dept, pos = ROLE_POS.get(role, ("Sales", "Staff"))
        cid = next((c for c in u.get("company_ids", []) if c != "*"), "JBE-PH")
        country = cid.split("-")[1]
        hire = date(2015 + _h(uid) % 9, 1 + _h(uid, "m") % 12, 1 + _h(uid, "d") % 27)
        emps[uid] = await create_employee({
            "name": u["name"], "email": u["email"], "company_id": cid, "department": u.get("department") or dept,
            "position": pos, "hire_date": hire.isoformat(), "employment_type": "regular", "status": "active",
            "user_id": uid, "manager_id": emps.get(MANAGER.get(uid), {}).get("_id"),
            "phone": f"+63 917 {_digits(uid + 'p', 7)}" if country == "PH" else None,
            "pay": {"basis": "monthly", "base_minor": BASE[uid] * 100, "allowances": []},
            "gov_ids": {k: _digits(uid + k, 10) for k in GOV[country]},
            "bank": {"bank_name": BANKS[country], "account_no": _digits(uid + "bank", 12)},
        }, None, seed=SEED)
    for key, name, cid, dept, pos, mgr, base, basis in SYNTHETIC:
        country = cid.split("-")[1]
        hire = today - timedelta(days=21) if key == "jun" else date(2018 + _h(key) % 6, 1 + _h(key, "m") % 12, 3)
        emps[key] = await create_employee({
            "name": name, "email": f"{key}@jbelite.demo", "company_id": cid, "department": dept, "position": pos,
            "hire_date": hire.isoformat(), "employment_type": "probationary" if key == "jun" else "regular",
            "status": "active", "manager_id": emps.get(mgr, {}).get("_id"),
            "pay": {"basis": basis, "base_minor": base * 100, "allowances": []},
            "gov_ids": {k: _digits(key + k, 10) for k in GOV[country]},
            "bank": {"bank_name": BANKS[country], "account_no": _digits(key + "bank", 12)},
        }, None, seed=SEED)
    # department heads
    for uid in ("usr_fin", "usr_salesmgr", "usr_purmgr", "usr_logmgr", "usr_svcmgr", "usr_hr", "usr_ceo"):
        e = emps.get(uid)
        if e:
            await db.departments.update_one({"_id": f"{e['company_id']}:{e['department']}"},
                                            {"$set": {"head_employee_id": e["_id"]}})

    # attendance: first day of last month to yesterday; ~8% late, ~3% absent
    lm_start, lm_end = last_month()
    days = await working_days(lm_start, today - timedelta(days=1))
    rows = []
    for e in emps.values():
        if e.get("seed") != SEED:
            continue
        for d in days:
            if e.get("hire_date") and d.isoformat() < e["hire_date"]:
                continue
            r = _h(e["_id"], d) % 100
            if r < 3:
                rows.append(_att(e, d, None, None, "absent", 0))
                continue
            late = r < 11
            t_in = datetime.combine(d, time(8, 0), TZ) + timedelta(minutes=(45 + r * 3 if late else r % 35))
            t_out = t_in + timedelta(hours=9, minutes=r % 20)
            lm = int((t_in - datetime.combine(d, time(8, 30), TZ)).total_seconds() // 60)
            rows.append(_att(e, d, t_in, t_out, "late" if lm > 10 else "present", lm if lm > 10 else 0))
    if rows:
        await db.attendance.insert_many(rows, ordered=False)

    async def user(uid):
        return await db.users.find_one({"_id": uid})

    async def leave(uid, typ, start, end, reason, decide=None, comment=None):
        e = emps.get(uid)
        if not e or e.get("seed") != SEED:
            return None
        try:
            req = await tm.file_leave(e, await user(uid), tm.LeaveIn(type=typ, start=start.isoformat(),
                                                                    end=end.isoformat(), reason=reason))
        except Exception:  # an overlapping row from a test run: skip
            return None
        apr = await db.approvals.find_one({"_id": req["approval_id"]})
        if decide == "cancel":
            await tm.cancel_request("leave_requests", req["id"], e["_id"], await user(uid))
        elif decide is not None:
            await _decide_all(apr, approve=decide, comment=comment)
        return req

    d1, d2 = await _wd(lm_start, lm_end, 5), await _wd(lm_start, lm_end, 6)
    await leave("usr_rep_ph", "vacation", d1, d2, "Family trip to Bohol", True)
    await leave("usr_qa", "sick", await _wd(lm_start, lm_end, 9), await _wd(lm_start, lm_end, 9), "Flu", True)
    await leave("usr_purofc", "unpaid", await _wd(lm_start, lm_end, 12), await _wd(lm_start, lm_end, 12),
                "Personal errand", True)
    await leave("usr_rep_th", "annual", await _wd(lm_start, lm_end, 14), await _wd(lm_start, lm_end, 15), "Songkran visit home", True)
    nxt = today + timedelta(days=7)
    await leave("usr_qa", "vacation", nxt, nxt + timedelta(days=1), "Out of town", None)
    await leave("usr_acct", "vacation", nxt + timedelta(days=3), nxt + timedelta(days=3), "Bank appointment", None)
    await leave("usr_fse_ph", "vacation", nxt + timedelta(days=2), nxt + timedelta(days=4), "Wedding",
                False, "Two installations that week; please move it")
    await leave("usr_logofc", "vacation", nxt + timedelta(days=10), nxt + timedelta(days=10), "Errand", "cancel")

    async def overtime(uid, d, hours, kind, reason, decide=None):
        e = emps.get(uid)
        if not e or e.get("seed") != SEED:
            return
        try:
            req = await tm.file_overtime(e, await user(uid), tm.OvertimeIn(date=d.isoformat(), hours=hours, kind=kind,
                                                                         reason=reason))
        except Exception:
            return
        if decide is not None:
            await _decide_all(await db.approvals.find_one({"_id": req["approval_id"]}), approve=decide,
                              comment=None if decide else "Not pre-approved")

    await overtime("usr_fse_ph", await _wd(lm_start, lm_end, 3), 4, "regular", "Emergency handler repair at customer", True)
    await overtime("usr_fse_ph", await _wd(lm_start, lm_end, 17), 3, "regular", "Kit changeover after hours", True)
    await overtime("usr_rep_ph", await _wd(lm_start, lm_end, 8), 2, "regular", "Customer dinner presentation", True)
    await overtime("usr_fse_th", lm_start + timedelta(days=(5 - lm_start.weekday()) % 7), 6, "rest_day",
                   "Weekend line-down call", True)
    await overtime("usr_logofc", await _wd(lm_start, lm_end, 10), 2, "regular", "Late container", False)
    recent = await working_days(today - timedelta(days=7), today - timedelta(days=1))
    await overtime("usr_fse_ph", recent[-1], 2, "regular", "Customer site inspection", None)

    # skills, trainings, certifications (HR-05)
    skills = {
        "usr_fse_ph": {"Test handler calibration": 4, "Thermal chuck repair": 3, "Kit changeover": 5, "PLC troubleshooting": 3},
        "usr_fse_th": {"Test handler calibration": 3, "Kit changeover": 4, "Vision alignment": 4},
        "usr_svcmgr": {"Test handler calibration": 5, "Thermal chuck repair": 5, "PLC troubleshooting": 4, "Vision alignment": 3},
        "jun": {"Kit changeover": 2, "Test handler calibration": 1},
        "daniel": {"Test handler calibration": 4, "Vision alignment": 5, "PLC troubleshooting": 2},
        "usr_rep_ph": {"Negotiation": 3, "Product demo": 4},
        "usr_rep_th": {"Negotiation": 4, "Product demo": 3},
        "usr_salesmgr": {"Negotiation": 5, "Product demo": 4},
    }
    srows = []
    for k, sk in skills.items():
        e = emps.get(k)
        if e and e.get("seed") == SEED:
            for name, lvl in sk.items():
                srows.append({"_id": new_id("skl"), "employee_id": e["_id"], "skill": name, "level": lvl,
                              "company_id": e["company_id"], "updated_at": now(), "seed": SEED})
    if srows:
        await db.employee_skills.insert_many(srows, ordered=False)

    def ref(k):
        e = emps[k]
        return {"id": e["_id"], "name": e["name"], "employee_no": e.get("employee_no")}

    await db.trainings.insert_many([
        {"_id": new_id("trn"), "title": "Handler calibration refresher", "company_id": "JBE-PH", "provider": "Cohu Academy",
         "date": (lm_start + timedelta(days=10)).isoformat(), "hours": 16, "skill": "Test handler calibration",
         "skill_level": 3, "attendees": [{**ref("usr_fse_ph"), "status": "completed"}, {**ref("jun"), "status": "completed"}],
         "created_at": now(), "seed": SEED},
        {"_id": new_id("trn"), "title": "Consultative selling workshop", "company_id": "JBE-PH", "provider": "In-house",
         "date": (today + timedelta(days=12)).isoformat(), "hours": 8, "skill": "Negotiation", "skill_level": 2,
         "attendees": [{**ref("usr_rep_ph"), "status": "registered"}, {**ref("usr_qa"), "status": "registered"}],
         "created_at": now(), "seed": SEED},
    ])
    certs = [("usr_fse_ph", "Cohu handler service certification", "Cohu", -700, 20),
             ("usr_fse_th", "Advantest handler field service", "Advantest", -300, 400),
             ("daniel", "Electrical safety (WSH)", "MOM Singapore", -720, -5),
             ("usr_svcmgr", "Cohu handler service certification", "Cohu", -200, 530)]
    await db.certifications.insert_many([
        {"_id": new_id("crt"), "employee_id": emps[k]["_id"], "employee": ref(k), "user_id": emps[k].get("user_id"),
         "company_id": emps[k]["company_id"], "name": n, "issuer": iss,
         "issued_on": (today + timedelta(days=a)).isoformat(), "expires_on": (today + timedelta(days=b)).isoformat(),
         "alerted_at": None, "created_at": now(), "seed": SEED} for k, n, iss, a, b in certs if k in emps])

    # recruitment (HR-06)
    reqs = [("JBE-PH", "Service", "Field Service Engineer", 2, "Two new handler installations in Laguna"),
            ("JBE-TH", "Sales", "Sales Representative", 1, "Cover the Chonburi accounts")]
    from app.core import seq
    req_ids = []
    for cid, dept, pos, hc, why in reqs:
        rid = new_id("req")
        req_ids.append(rid)
        await db.requisitions.insert_one({"_id": rid, "number": await seq.next_number("REQ", cid), "company_id": cid,
                                          "department": dept, "position": pos, "headcount": hc, "reason": why,
                                          "status": "open", "hired": 0, "requested_by": {"id": "usr_hr", "name": "Grace Lim"},
                                          "created_at": now(), "updated_at": now(), "seed": SEED})
    cands = [(0, "Rico Manalo", "interview"), (0, "Bea Aquino", "offer"), (0, "Lito Ramos", "applied"),
             (0, "Carla Uy", "rejected"), (1, "Anan Thongdee", "screening")]
    await db.candidates.insert_many([
        {"_id": new_id("cnd"), "requisition_id": req_ids[i], "name": n, "email": f"{n.split()[0].lower()}@example.com",
         "company_id": reqs[i][0], "department": reqs[i][1], "position": reqs[i][2], "stage": st, "source": "Referral",
         "history": [{"stage": "applied", "at": now(), "by": "Grace Lim"}] + ([{"stage": st, "at": now(), "by": "Grace Lim"}]
                                                                                if st != "applied" else []),
         "created_at": now(), "updated_at": now(), "seed": SEED} for i, n, st in cands])
    onb = await make_onboarding(emps["jun"], date.fromisoformat(emps["jun"]["hire_date"]), None)
    for i in onb["items"][:4]:
        i.update(done=True, done_by="Grace Lim", done_at=now())
    await db.onboarding.update_one({"_id": onb["_id"]}, {"$set": {"items": onb["items"], "seed": SEED}})

    # assets and admin requests (HR-07)
    assets = [("JBE-PH", "Dell Latitude 7440", "laptop", "usr_fse_ph"), ("JBE-PH", "Dell Latitude 7440", "laptop", "usr_rep_ph"),
              ("JBE-PH", "iPhone 15", "phone", "usr_rep_ph"), ("JBE-PH", "Toyota Hilux service vehicle", "vehicle", "usr_fse_ph"),
              ("JBE-PH", "Fluke 87V multimeter", "tool", "jun"), ("JBE-PH", "Lenovo ThinkPad E14", "laptop", None),
              ("JBE-TH", "Dell Latitude 5440", "laptop", "usr_fse_th"), ("JBE-SG", "MacBook Air 13", "laptop", "daniel")]
    for cid, name, cat, who in assets:
        to = ref(who) if who and who in emps else None
        await db.company_assets.insert_one({
            "_id": new_id("ast"), "tag": await seq.next_number("AST", cid), "company_id": cid, "name": name,
            "category": cat, "serial_no": f"SN{_digits(name + str(who), 8)}", "status": "assigned" if to else "available",
            "assigned_to": to, "history": [{"event": "registered", "at": now(), "by": "Seed"}]
            + ([{"event": "assigned", "to": to, "at": now(), "by": "Grace Lim"}] if to else []),
            "created_at": now(), "seed": SEED})
    for uid, typ, details, decide in [("usr_qa", "coe", "Certificate of employment for a visa application", None),
                                      ("usr_fse_ph", "equipment", "Replacement torque driver set", True),
                                      ("usr_logofc", "id_replacement", "Lost company ID", "done")]:
        e = emps.get(uid)
        if not e or e.get("seed") != SEED:
            continue
        r = await adm.file_admin_request(e, await user(uid), adm.AdminRequestIn(type=typ, details=details))
        if decide:
            await _decide_all(await db.approvals.find_one({"_id": r["approval_id"]}))
        if decide == "done":
            await db.admin_requests.update_one({"_id": r["id"]}, {"$set": {"status": "done", "done_at": now(),
                                                                           "done_note": "New ID issued"}})


def _att(e: dict, d: date, t_in, t_out, status: str, late: int) -> dict:
    hours = round((t_out - t_in).total_seconds() / 3600, 2) if t_in and t_out else 0.0
    return {"_id": new_id("att"), "company_id": e["company_id"], "employee_id": e["_id"], "user_id": e.get("user_id"),
            "employee_no": e.get("employee_no"), "employee_name": e["name"], "department": e.get("department"),
            "date": d.isoformat(), "time_in": t_in, "time_out": t_out, "hours": hours, "late_minutes": late,
            "status": status, "source": "seed", "updated_at": now(), "seed": SEED}


async def seed_payroll(db):
    """Last month's payroll for every company: approved (journal posted) and paid."""
    from app.modules.hr import payroll as pr
    from app.modules.hr.common import payroll_cfg

    hr_user = await db.users.find_one({"_id": "usr_hr"}) or await db.users.find_one({"_id": "usr_admin"})
    hr_user = {**hr_user, "company_ids": ["*"]}
    payer = await db.users.find_one({"_id": "usr_fin"}) or hr_user
    lm_start, _ = last_month()
    period = lm_start.isoformat()[:7]
    for cid in ("JBE-PH", "JBE-TH", "JBE-SG", "JBE-US"):
        cfg = await payroll_cfg(cid)
        for cycle in ((1, 2) if cfg["frequency"] == "semi_monthly" else (0,)):
            try:
                run = await pr.create_run(pr.RunIn(company_id=cid, period=period, cycle=cycle), hr_user)
            except Exception:  # every employee already has a run for that cycle
                continue
            await db.payroll_runs.update_one({"_id": run["_id"]}, {"$set": {"seed": SEED}})
            await pr.compute(run["_id"], hr_user)
            run = await pr.submit(run["_id"], hr_user)
            if run["status"] == "pending_approval":
                await _decide_all(await db.approvals.find_one({"_id": run["approval_id"]}))
            run = await db.payroll_runs.find_one({"_id": run["_id"]})
            if run["status"] == "approved":
                await pr.mark_paid(run["_id"], payer, run["pay_date"])
