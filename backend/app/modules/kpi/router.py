"""/api/kpi: KPI dashboards (KPI-01), targets against actuals (KPI-02), the sales funnel (KPI-03), commission runs
(KPI-04/05, in commissions.py), engineer and employee performance (KPI-06) and incentive reports (KPI-07).

Viewers with KPI access see the people of their companies; department heads with view only see their department.
`GET /kpi/me` is open to every signed-in user and only ever shows their own figures."""

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Response

from app.core.db import db
from app.core.export import to_csv
from app.core.rbac import require
from app.core.auth import current_user
from app.modules.common import ensure_company, pct, PhpConverter
from app.modules.kpi import metrics as m
from app.modules.kpi.commissions import EARNED, FREED, PENDING
from app.modules.kpi.commissions import router as commissions_router

router = APIRouter()
api = APIRouter(prefix="/kpi", tags=["kpi"])


def _period(period: str | None) -> dict:
    try:
        return m.check_period(period)
    except ValueError as e:
        raise HTTPException(400, str(e))


def _companies(user: dict, company_id: str | None) -> list[str] | None:
    if company_id:
        ensure_company(user, company_id)
        return [company_id]
    cos = user.get("company_ids") or []
    return None if "*" in cos else cos


async def _restricted(user: dict, department: str | None) -> bool:
    return bool(department) or (await m.visible_departments(user)) is not None


def _sum_attendance(rows: list[dict]) -> dict:
    present = sum((r["attendance"] or {}).get("days_present", 0) for r in rows)
    absent = sum((r["attendance"] or {}).get("days_absent", 0) for r in rows)
    done = sum((r["tasks"] or {}).get("tasks_done", 0) for r in rows)
    total = sum((r["tasks"] or {}).get("tasks", 0) for r in rows)
    return {"attendance_rate_pct": pct(present, present + absent),
            "late_count": sum((r["attendance"] or {}).get("late_count", 0) for r in rows),
            "task_completion_pct": pct(done, total), "tasks": total, "people": len(rows),
            "has_attendance": any(r["attendance"] for r in rows)}


def _sum_engineers(rows: list[dict]) -> dict:
    eng = [r for r in rows if r.get("engineer")]
    n = sum(r["engineer"]["tickets"] for r in eng)
    def avg(key):
        vals = [(r["engineer"][key], r["engineer"]["tickets"]) for r in eng if r["engineer"][key] is not None]
        w = sum(t for _, t in vals)
        return round(sum(v * t for v, t in vals) / w, 1) if w else None
    return {"engineers": len(eng), "tickets": n, "resolved": sum(r["engineer"]["resolved"] for r in eng),
            "response_minutes": avg("response_minutes"), "resolution_hours": avg("resolution_hours")}


async def _sales_targets(persons: list[dict], months: int) -> dict[str, int]:
    return {p["id"]: await m.sales_target(p["id"], months) for p in persons if "sales_rep" in p["roles"]}


def _attain(row: dict, targets: dict[str, int]) -> dict:
    t = targets.get(row["key"])
    return {**row, "target_php_minor": t, "attainment_pct": pct(row["po_php_minor"], t) if t else None}


# ---------- KPI-01 dashboards ----------

@api.get("/meta")
async def meta(user: dict = Depends(require("kpi"))):
    cos = user.get("company_ids") or []
    f = {} if "*" in cos else {"_id": {"$in": cos}}
    companies = [{"id": c["_id"], "name": c.get("name"), "currency": c.get("currency")}
                 async for c in db.companies.find(f).sort("_id", 1)]
    persons = await m.people(user)
    return {"companies": companies, "departments": sorted({p["department"] for p in persons}),
            "restricted_to": await m.visible_departments(user)}


@api.get("/dashboard")
async def dashboard(user: dict = Depends(require("kpi")), period: str | None = None, company_id: str | None = None,
                    department: str | None = None):
    return await department_dashboard(user, period, company_id, department)


async def department_dashboard(user: dict, period: str | None, company_id: str | None, department: str | None) -> dict:
    """KPI-01 figures for a period, company and department: the KPI page and the CEO view/reports both use this."""
    p = _period(period)
    persons = await m.people(user, company_id, department)
    facts = await m.sales_facts(p["start"], p["end"], _companies(user, company_id))
    restrict = await _restricted(user, department)
    total = dict.fromkeys(m.SALES_KEYS, 0)
    for row in m.roll_up(facts, persons, "company", restrict):
        m.add(total, row)
    targets = await _sales_targets(persons, p["months"])
    reps = [_attain(r, targets) for r in m.roll_up(facts, persons, "rep", True)]
    perf = await m.performance_rows(persons, p["start"], p["end"], p["months"])
    depts = []
    sales_by_dept = {r["key"]: r for r in m.roll_up(facts, persons, "department", restrict)}
    by_dept = defaultdict(list)
    for r in perf:
        by_dept[r["department"]].append(r)
    for name in sorted(set(by_dept) | set(sales_by_dept)):
        s = sales_by_dept.get(name)
        depts.append({"department": name, "people": len(by_dept.get(name, [])),
                      "sales": {k: s[k] for k in ("pos", "po_php_minor", "revenue_php_minor", "gp_php_minor",
                                                  "visits", "quote_win_rate_pct")} if s else None,
                      **_sum_attendance(by_dept.get(name, [])), "service": _sum_engineers(by_dept.get(name, []))})
    tgt = sum(targets.values())
    return {"period": p, "company_id": company_id, "department": department,
            "sales": {**m.finish_sales(total), "target_php_minor": tgt, "attainment_pct": pct(total["po_php_minor"], tgt)},
            "service": _sum_engineers(perf), "people": _sum_attendance(perf), "departments": depts,
            "top_reps": [r for r in reps if (r["target_php_minor"] or r["pos"]) and not str(r.get("label") or "").startswith("Test ")][:5], "currency": "PHP"}


@api.get("/people")
async def people_list(user: dict = Depends(require("kpi")), period: str | None = None, company_id: str | None = None,
                      department: str | None = None):
    p = _period(period)
    persons = await m.people(user, company_id, department)
    facts = await m.sales_facts(p["start"], p["end"], _companies(user, company_id))
    sales = {r["key"]: r for r in m.roll_up(facts, persons, "rep", True)}
    targets = await _sales_targets(persons, p["months"])
    perf = await m.performance_rows(persons, p["start"], p["end"], p["months"])
    rows = []
    for r in perf:
        s = sales.get(r["id"])
        rows.append({**r, "sales": _attain(s, targets) if s else None})
    return {"period": p, "items": rows}


async def individual(person: dict, p: dict) -> dict:
    """One person's KPI card set (KPI-01 individual dashboard) with a 6-month trend."""
    uid = person["id"]
    out = {"person": person, "period": p}
    facts = await m.sales_facts(p["start"], p["end"], None)
    mine = dict.fromkeys(m.SALES_KEYS, 0)
    for (_, rep), f in facts.items():
        if rep == uid:
            m.add(mine, f)
    has_sales = person["group"] == "sales" or mine["pos"] or mine["visits"]
    if has_sales:
        t = await m.sales_target(uid, p["months"]) if "sales_rep" in person["roles"] else None
        out["sales"] = {**m.finish_sales(mine), "target_php_minor": t,
                        "attainment_pct": pct(mine["po_php_minor"], t) if t else None}
    perf = (await m.performance_rows([person], p["start"], p["end"], p["months"]))[0]
    checks = list(perf["checks"])
    if has_sales:
        tg = await m.kpi_targets_for(person["roles"])
        if "visits_per_month" in tg:
            checks.append(m.judge("visits_per_month", mine["visits"], tg["visits_per_month"] * p["months"]))
        if "quote_win_rate_pct" in tg:
            checks.append(m.judge("quote_win_rate_pct", out["sales"]["quote_win_rate_pct"], tg["quote_win_rate_pct"]))
    scored = [c for c in checks if c["met"] is not None]
    out.update(attendance=perf["attendance"], tasks=perf["tasks"], engineer=perf["engineer"], checks=checks,
               score_pct=pct(sum(1 for c in scored if c["met"]), len(scored)))
    months = m.month_periods(p["label"])
    first = m.parse_period(months[0])
    lines = [ln async for ln in db.commission_lines.find(
        {"employee.id": uid, "period": {"$gte": first["start"][:7], "$lte": p["last_day"][:7]},
         "status": {"$nin": list(FREED)}}).sort("period", 1)]
    in_period = [ln for ln in lines if p["start"][:7] <= ln["period"] <= p["last_day"][:7]]
    earned, pending = defaultdict(int), defaultdict(int)
    for ln in in_period:
        bucket = earned if ln["status"] in EARNED else pending if ln["status"] in PENDING else None
        if bucket is not None:
            bucket[ln["currency"]] += ln.get("amount_minor") or 0
    out["commission"] = {
        # earned counts approved runs only (approved, in payroll, paid); drafts and submitted runs await approval
        "earned": dict(earned), "pending": dict(pending),
        "lines": [{k: ln.get(k) for k in ("number", "period", "status", "currency", "company_id", "deals",
                                          "worked_minor", "windfall_minor", "accelerator_minor", "adjustments_minor",
                                          "amount_minor", "attainment_pct", "run_id")}
                  for ln in in_period]}
    trend = []
    for mo in months:
        mp = m.parse_period(mo)
        row = {"month": mo}
        if has_sales:
            f = await m.sales_facts(mp["start"], mp["end"], None)
            row["po_php_minor"] = sum(v["po_php_minor"] for (_, rep), v in f.items() if rep == uid)
        a = (await m.attendance([uid], mp["start"], mp["end"])).get(uid) or {}
        t = (await m.tasks([uid], mp["start"], mp["end"])).get(uid) or {}
        row["attendance_rate_pct"] = a.get("attendance_rate_pct")
        row["task_completion_pct"] = t.get("task_completion_pct")
        if person["group"] == "service":
            row.update({k: v for k, v in m.engineer_summary(await m.ticket_rows([uid], mp["start"], mp["end"])).items()
                        if k in ("tickets", "response_minutes", "resolution_hours")})
        row["commission"] = {}
        for ln in lines:
            if ln["period"] == mo and ln["status"] in EARNED:
                row["commission"][ln["currency"]] = row["commission"].get(ln["currency"], 0) + ln["amount_minor"]
        trend.append(row)
    out["trend"] = trend
    return out


@api.get("/me")
async def me(user: dict = Depends(current_user), period: str | None = None):
    """KPI-01 individual dashboard: any signed-in user, own figures only."""
    p = _period(period)
    emp = await db.employees.find_one({"user_id": user["_id"]}, {"department": 1, "position": 1, "employee_no": 1}) or {}
    person = {"id": user["_id"], "name": user.get("name"), "email": user.get("email"),
              "department": emp.get("department") or user.get("department") or "Unassigned",
              "position": emp.get("position"), "employee_no": emp.get("employee_no"),
              "company_id": m.home_company(user), "roles": user.get("role_ids") or [], "group": m.role_group(user)}
    return await individual(person, p)


@api.get("/people/{uid}")
async def person_detail(uid: str, user: dict = Depends(require("kpi")), period: str | None = None):
    p = _period(period)
    person = next((x for x in await m.people(user) if x["id"] == uid), None)
    if not person:
        raise HTTPException(404, "Person not found")
    return await individual(person, p)


# ---------- KPI-02 targets ----------

@api.get("/targets")
async def targets(user: dict = Depends(require("kpi")), period: str | None = None, company_id: str | None = None,
                  department: str | None = None):
    p = _period(period)
    persons = await m.people(user, company_id, department)
    facts = await m.sales_facts(p["start"], p["end"], _companies(user, company_id))
    tg = await _sales_targets(persons, p["months"])
    reps = [_attain(r, tg) for r in m.roll_up(facts, persons, "rep", True) if r["key"] in tg]

    def group(key):
        out = {}
        for r in reps:
            g = out.setdefault(r[key] or "Unassigned", {"label": r[key] or "Unassigned", "target_php_minor": 0,
                                                        "po_php_minor": 0, "worked_php_minor": 0,
                                                        "windfall_php_minor": 0, "reps": 0})
            g["reps"] += 1
            for k in ("target_php_minor", "po_php_minor", "worked_php_minor", "windfall_php_minor"):
                g[k] += r[k] or 0
        for g in out.values():
            g["attainment_pct"] = pct(g["po_php_minor"], g["target_php_minor"])
        return sorted(out.values(), key=lambda g: g["label"])
    perf = await m.performance_rows(persons, p["start"], p["end"], p["months"])
    total_t, total_a = sum(r["target_php_minor"] or 0 for r in reps), sum(r["po_php_minor"] for r in reps)
    return {"period": p, "reps": reps, "departments": group("department"), "companies": group("company_id"),
            "totals": {"target_php_minor": total_t, "po_php_minor": total_a, "attainment_pct": pct(total_a, total_t)},
            "kpis": [{"id": r["id"], "name": r["name"], "department": r["department"], "group": r["group"],
                      "checks": r["checks"], "score_pct": r["score_pct"]} for r in perf]}


# ---------- KPI-03 funnel ----------

@api.get("/funnel")
async def funnel(user: dict = Depends(require("kpi")), period: str | None = None, company_id: str | None = None,
                 department: str | None = None, by: str = "rep"):
    if by not in ("rep", "department", "company"):
        raise HTTPException(400, "by must be rep, department or company")
    p = _period(period)
    persons = await m.people(user, company_id, department)
    facts = await m.sales_facts(p["start"], p["end"], _companies(user, company_id))
    restrict = await _restricted(user, department)
    rows = m.roll_up(facts, persons, by, restrict)
    total = dict.fromkeys(m.SALES_KEYS, 0)
    for r in m.roll_up(facts, persons, "company", restrict):
        m.add(total, r)
    t = m.finish_sales(total)
    cohort = await m.cohort_conversion(p["start"], p["end"], _companies(user, company_id))
    t["conversion"].update({k: cohort[k] for k in ("visit_to_rfq_pct", "rfq_to_quote_pct", "quote_to_po_pct")})  # SVC-04
    stages = [{"key": "visits", "label": "Visits", "value": t["visits"]},
              {"key": "rfqs", "label": "RFQs", "value": t["rfqs"]},
              {"key": "quotes", "label": "Quotations", "value": t["quotes"]},
              {"key": "pos", "label": "POs", "value": t["pos"]},
              {"key": "revenue_php_minor", "label": "Revenue", "value": t["revenue_php_minor"], "money": True},
              {"key": "gp_php_minor", "label": "Gross profit", "value": t["gp_php_minor"], "money": True}]
    return {"period": p, "by": by, "rows": rows, "total": t, "stages": stages,
            "definitions": cohort["definitions"],
            "basis": "Conversion rates count cohorts (visits that raised a request, requests that were quoted, quoted requests "
                     "that became a PO), so none is above 100%, and they match Command Deck. Revenue is issued invoices net of tax by issue date; gross profit takes off the cost of goods "
                     "posted on delivery in the same period. Both are credited to the order's rep, in PHP at "
                     "today's BSP rate."}


# ---------- KPI-06 performance ----------

@api.get("/performance")
async def performance(user: dict = Depends(require("kpi")), period: str | None = None, company_id: str | None = None,
                      department: str | None = None, group: str | None = None):
    p = _period(period)
    persons = await m.people(user, company_id, department)
    if group:
        persons = [x for x in persons if x["group"] == group]
    rows = await m.performance_rows(persons, p["start"], p["end"], p["months"])
    uids = [x["id"] for x in persons]
    trend = defaultdict(list)
    for mo in m.month_periods(p["label"]):
        mp = m.parse_period(mo)
        att, tsk = await m.attendance(uids, mp["start"], mp["end"]), await m.tasks(uids, mp["start"], mp["end"])
        tix = defaultdict(list)
        for r in await m.ticket_rows(uids, mp["start"], mp["end"]):
            tix[r["user_id"]].append(r)
        for x in persons:
            eng = m.engineer_summary(tix.get(x["id"], [])) if x["group"] == "service" else {}
            trend[x["id"]].append({"month": mo, "attendance_rate_pct": (att.get(x["id"]) or {}).get("attendance_rate_pct"),
                                   "task_completion_pct": (tsk.get(x["id"]) or {}).get("task_completion_pct"),
                                   "tickets": eng.get("tickets"), "response_minutes": eng.get("response_minutes")})
    for r in rows:
        r["trend"] = trend[r["id"]]
    return {"period": p, "items": rows, "engineers": _sum_engineers(rows), "people": _sum_attendance(rows)}


# ---------- KPI-07 incentive report ----------

async def incentive_rows(user: dict, p: dict, company_id: str | None) -> dict:
    cos = _companies(user, company_id)
    f = {"period": {"$gte": p["start"][:7], "$lte": p["last_day"][:7]}, "status": {"$nin": list(FREED)}}
    if cos is not None:
        f["company_id"] = {"$in": cos}
    allowed = await m.visible_departments(user)
    php = PhpConverter()
    reps: dict[str, dict] = {}
    runs: dict[str, dict] = {}
    async for ln in db.commission_lines.find(f).sort([("period", 1), ("number", 1)]):
        if allowed is not None and ln.get("department") not in allowed:
            continue
        r = reps.setdefault(ln["employee"]["id"], {
            "employee": ln["employee"], "department": ln.get("department"), "deals": 0, "earned_php_minor": 0,
            "worked_php_minor": 0, "windfall_php_minor": 0, "accelerator_php_minor": 0, "incentives_php_minor": 0,
            "by_currency": {}, "pending_php_minor": 0, "attainment": []})
        cur = ln["currency"]
        conv = {k: await php(ln.get(k) or 0, cur) for k in ("amount_minor", "worked_minor", "windfall_minor",
                                                           "accelerator_minor", "adjustments_minor")}
        if ln["status"] in PENDING:
            # computed but not approved: shown apart, never counted as earned
            r["pending_php_minor"] += conv["amount_minor"]
        else:
            r["deals"] += ln.get("deals") or 0
            r["earned_php_minor"] += conv["amount_minor"]
            r["worked_php_minor"] += conv["worked_minor"]
            r["windfall_php_minor"] += conv["windfall_minor"]
            r["accelerator_php_minor"] += conv["accelerator_minor"]
            r["incentives_php_minor"] += conv["adjustments_minor"]
            r["by_currency"][cur] = r["by_currency"].get(cur, 0) + (ln.get("amount_minor") or 0)
        if ln.get("attainment_pct") is not None:
            r["attainment"].append({"period": ln["period"], "pct": ln["attainment_pct"]})
        runs.setdefault(ln["run_id"], {"id": ln["run_id"], "number": ln["number"], "company_id": ln["company_id"],
                                       "period": ln["period"], "status": ln["status"], "currency": cur, "total_minor": 0,
                                       "total_php_minor": 0})
        runs[ln["run_id"]]["total_minor"] += ln.get("amount_minor") or 0
        runs[ln["run_id"]]["total_php_minor"] += conv["amount_minor"]
    rows = sorted(reps.values(), key=lambda r: (-r["earned_php_minor"], -r["pending_php_minor"]))
    for r in rows:
        r["worked_share_pct"] = pct(r["worked_php_minor"], r["worked_php_minor"] + r["windfall_php_minor"])
        best = {}
        for a in r["attainment"]:
            best[a["period"]] = a["pct"]
        r["attainment_pct"] = round(sum(best.values()) / len(best), 1) if best else None
    totals = {k: sum(r[k] for r in rows) for k in ("earned_php_minor", "worked_php_minor", "windfall_php_minor",
                                                   "accelerator_php_minor", "incentives_php_minor", "pending_php_minor",
                                                   "deals")}
    return {"period": p, "rows": rows, "totals": totals, "runs": list(runs.values())}


@api.get("/incentives")
async def incentives(user: dict = Depends(require("kpi")), period: str | None = None, company_id: str | None = None):
    return await incentive_rows(user, _period(period), company_id)


@api.get("/incentives/export")
async def incentives_export(user: dict = Depends(require("kpi", "export")), period: str | None = None,
                            company_id: str | None = None):
    p = _period(period)
    data = await incentive_rows(user, p, company_id)
    cols = [("employee.name", "Rep"), ("department", "Department"), ("deals", "Deals"),
            ("earned_php_minor", "Earned (PHP)", "money"), ("worked_php_minor", "Worked commission (PHP)", "money"),
            ("windfall_php_minor", "Windfall commission (PHP)", "money"),
            ("accelerator_php_minor", "Accelerator (PHP)", "money"),
            ("incentives_php_minor", "Adjustments (PHP)", "money"),
            ("pending_php_minor", "Awaiting approval (PHP)", "money"),
            ("worked_share_pct", "Worked share %"), ("attainment_pct", "Target attainment %")]
    for r in data["rows"]:
        r["currency"] = "PHP"
        if r["attainment_pct"] is None:
            r["attainment_pct"] = "n/a"  # no sales target (non-sales staff with an adjustment)
    body = to_csv(data["rows"], cols)
    return Response(body, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="incentives-{p["label"]}.csv"'})


router.include_router(api)
router.include_router(commissions_router)


async def ensure_indexes():
    from app.modules.kpi.commissions import ensure_indexes as commission_indexes
    await commission_indexes()
