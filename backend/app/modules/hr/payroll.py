"""HR-03/HR-04 payroll runs per company and period.

draft -> computed (attendance, unpaid leave, approved overtime and every pending payroll input of the company dated on
or before the run's period) -> pending_approval (approvals doc type "payroll") -> approved (finance hooks post the
payroll journal) -> paid (net pay leaves the bank; inputs marked paid). Cancelling a run that was not approved puts its
inputs back to pending; a rejected run releases them too. A run covers the active employees not already in another
live run of the same cycle, or a chosen subset (off-cycle or a new hire), so an employee is never paid twice for one
cycle: each (company, period, cycle, employee) is claimed in `payroll_coverage` (unique `_id`) before the run is
inserted, and released when the run is cancelled or rejected. Compute only books inputs it moved pending -> in_run
itself, and the approved -> paid step is a single conditional update, so concurrent requests can't double-pay."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.core import approvals, audit, fx, seq
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import company_currency, ensure_company, out
from app.modules.finance import hooks
from app.modules.finance import queries as books
from app.modules.hr import inputs as pin
from app.core.dates import local_today
from app.modules.hr.common import month_bounds, payroll_cfg, working_days
from app.modules.hr.statutory import payslip as compute_slip
from app.modules.hr.time import month_summary

router = APIRouter()
HOLDING = ("draft", "computed", "pending_approval", "approved", "paid")  # statuses that hold payroll coverage
EDITABLE = ("draft", "computed", "rejected")
FINANCE_ROLES = ["finance_manager", "accountant"]
TOTAL_KEYS = ("gross_minor", "commission_minor", "reimbursement_minor", "employee_contrib_minor",
              "employer_contrib_minor", "withholding_minor", "other_deductions_minor", "advance_deductions_minor",
              "net_minor")

register(Dataset("payroll_runs", "Payroll runs", "payroll_runs", "hr",
                 [("number", "Run"), ("company_id", "Company"), ("period", "Period"), ("cycle", "Cycle"),
                  ("pay_date", "Pay date"), ("status", "Status"), ("employee_count", "Employees"),
                  ("totals.gross_minor", "Gross", "money"), ("totals.net_minor", "Net", "money")],
                 scoped=True, sort=[("period", -1), ("company_id", 1)]))
register(Dataset("payslips", "Payslips", "payslips", "hr",
                 [("run_number", "Run"), ("period", "Period"), ("employee.employee_no", "Employee number"),
                  ("employee.name", "Employee"), ("department", "Department"), ("gross_minor", "Gross", "money"),
                  ("employee_contrib_minor", "Employee contributions", "money"),
                  ("withholding_minor", "Withholding", "money"), ("net_minor", "Net", "money"), ("status", "Status")],
                 scoped=True, sort=[("period", -1), ("employee.name", 1)]))


def cycle_bounds(period: str, cycle: int) -> tuple[date, date, float]:
    start, end = month_bounds(period)
    if cycle == 1:
        return start, start.replace(day=15), 0.5
    if cycle == 2:
        return start.replace(day=16), end, 0.5
    return start, end, 1.0


class RunIn(BaseModel):
    company_id: str
    period: str = Field(pattern=r"^\d{4}-\d{2}$")
    cycle: int | None = Field(None, ge=0, le=2)
    pay_date: str | None = None
    employee_ids: list[str] | None = None
    note: str | None = None


EARLIEST_PERIOD = "2000-01"
MONTHS_AHEAD = 12


def check_period(period: str):
    """Payroll periods from 2000-01 up to 12 months after the current month (placeholder window)."""
    start, _ = month_bounds(period)
    t = local_today()
    latest = date(t.year + (t.month - 1 + MONTHS_AHEAD) // 12, (t.month - 1 + MONTHS_AHEAD) % 12 + 1, 1)
    if period < EARLIEST_PERIOD or start > latest:
        raise HTTPException(400, f"Pick a payroll period between {EARLIEST_PERIOD} and {latest.isoformat()[:7]}")


def _cov_id(company_id: str, period: str, cycle: int, employee_id: str) -> str:
    return f"{company_id}:{period}:{cycle}:{employee_id}"


async def claim_coverage(run: dict, employee_ids: list[str]) -> list[str]:
    """Claim each employee's (company, period, cycle) slot for this run. Returns the employees this run now holds
    (newly claimed or already its own), in the given order; the rest belong to another run."""
    got = []
    for eid in employee_ids:
        cid = _cov_id(run["company_id"], run["period"], run["cycle"], eid)
        try:
            await db.payroll_coverage.insert_one({"_id": cid, "run_id": run["_id"], "company_id": run["company_id"],
                                                  "period": run["period"], "cycle": run["cycle"], "employee_id": eid,
                                                  "created_at": now()})
            got.append(eid)
        except DuplicateKeyError:
            held = await db.payroll_coverage.find_one({"_id": cid}, {"run_id": 1})
            if held and held["run_id"] == run["_id"]:
                got.append(eid)
    return got


async def release_coverage(run_id: str):
    await db.payroll_coverage.delete_many({"run_id": run_id})
    for coll in ("leave_requests", "overtime_requests"):  # P28 (FLOW4-5): what this run took goes back to the pool
        await db[coll].update_many({"payroll_run_id": run_id}, {"$unset": {"payroll_run_id": ""}})


async def _late_requests(by_id: dict, start: date, run_id: str) -> dict:
    """P28 (FLOW4-5, R5): unpaid leave and overtime approved *after* the payslip of their cycle was computed (so no run
    has them) and dated before this cycle. They are paid or deducted in this run, once: each is marked with the run
    that took it (`payroll_run_id`) and put back when that run is cancelled or rejected."""
    out = {"leave": [], "overtime": []}
    first = start.isoformat()

    async def missed(eid: str, day: str, decided) -> bool:
        if not decided:
            return False
        async for s in db.payslips.find({"employee_id": eid, "start": {"$lte": day}, "end": {"$gte": day},
                                         "run_id": {"$ne": run_id}}, {"run_id": 1, "created_at": 1}):
            if await db.payroll_coverage.find_one({"run_id": s["run_id"], "employee_id": eid}, {"_id": 1}) \
                    and s["created_at"] < decided:
                return True
        return False

    pool = {"payroll_run_id": {"$in": [None, run_id]}}
    async for lv in db.leave_requests.find({"employee_id": {"$in": list(by_id)}, "status": "approved", "paid": False,
                                            "end": {"$lt": first}, **pool}):
        if await missed(lv["employee_id"], lv["end"], lv.get("decided_at")):
            out["leave"].append(lv)
    async for o in db.overtime_requests.find({"employee_id": {"$in": list(by_id)}, "status": "approved",
                                              "date": {"$lt": first}, **pool}):
        if await missed(o["employee_id"], o["date"], o.get("decided_at")):
            out["overtime"].append(o)
    return out


async def backfill_coverage():
    """Coverage rows for runs created before `payroll_coverage` existed (first one wins on old duplicates)."""
    async for r in db.payroll_runs.find({"status": {"$in": list(HOLDING)}},
                                        {"company_id": 1, "period": 1, "cycle": 1, "employee_ids": 1}):
        for eid in r.get("employee_ids") or []:
            cid = _cov_id(r["company_id"], r["period"], r["cycle"], eid)
            try:
                await db.payroll_coverage.update_one({"_id": cid}, {"$setOnInsert": {
                    "run_id": r["_id"], "company_id": r["company_id"], "period": r["period"], "cycle": r["cycle"],
                    "employee_id": eid, "created_at": now()}}, upsert=True)
            except DuplicateKeyError:
                pass


async def create_run(body: RunIn, user: dict) -> dict:
    check_period(body.period)
    if body.employee_ids is not None and not body.employee_ids:
        raise HTTPException(400, "Choose at least one employee, or leave employee_ids out for a regular run")
    cfg = await payroll_cfg(body.company_id)
    semi = cfg["frequency"] == "semi_monthly"
    cycle = body.cycle if body.cycle is not None else (1 if semi else 0)
    if semi and cycle not in (1, 2):
        raise HTTPException(400, "This company is paid semi-monthly: pick cycle 1 (1st-15th) or 2 (16th-end)")
    if not semi and cycle != 0:
        raise HTTPException(400, "This company is paid monthly: cycle must be 0")
    start, end, _ = cycle_bounds(body.period, cycle)
    f = {"company_id": body.company_id, "status": "active",
         "$or": [{"hire_date": {"$lte": end.isoformat()}}, {"hire_date": None}, {"hire_date": {"$exists": False}}]}
    if body.employee_ids:
        f["_id"] = {"$in": body.employee_ids}
    emps = [e["_id"] async for e in db.employees.find(f, {"_id": 1}).sort("employee_no", 1)]
    if body.employee_ids and len(emps) != len(set(body.employee_ids)):
        raise HTTPException(400, "Some employees are not active in this company or start after the period")
    run_id = new_id("pr")
    claimed = await claim_coverage({"_id": run_id, "company_id": body.company_id, "period": body.period,
                                    "cycle": cycle}, emps)
    if body.employee_ids and len(claimed) != len(emps):
        await release_coverage(run_id)
        raise HTTPException(409, f"{len(emps) - len(claimed)} of these employees already have a payroll run for "
                                 f"{body.period} cycle {cycle}")
    emps = claimed
    if not emps:
        raise HTTPException(409, f"Every employee already has a payroll run for {body.period}"
                                 + (f" cycle {cycle}" if semi else ""))
    doc = {"_id": run_id, "number": await seq.next_number("PAY", body.company_id), "company_id": body.company_id,
           "currency": await company_currency(body.company_id), "period": body.period, "cycle": cycle,
           "frequency": cfg["frequency"], "start": start.isoformat(), "end": end.isoformat(),
           "pay_date": body.pay_date or end.isoformat(), "kind": "partial" if body.employee_ids else "regular",
           "employee_ids": emps, "employee_count": len(emps), "status": "draft", "note": body.note,
           "totals": {k: 0 for k in TOTAL_KEYS}, "by_department": {}, "warnings": [], "input_ids": [],
           "created_by": {"id": user["_id"], "name": user.get("name")}, "created_at": now(), "updated_at": now()}
    try:
        await db.payroll_runs.insert_one(doc)
    except Exception:
        await release_coverage(run_id)
        raise
    await audit.log(user, "payroll.created", "payroll_run", doc["_id"], after=doc, company_id=body.company_id)
    return doc


async def _claim_input(run_id: str, iid: str) -> bool:
    """pending -> in_run for this run, atomically. True when this run holds the input (newly or already)."""
    prev = await db.payroll_inputs.find_one_and_update(
        {"_id": iid, "$or": [{"status": "pending"}, {"status": "in_run", "run_id": run_id}]},
        {"$set": {"status": "in_run", "run_id": run_id, "updated_at": now()}})
    if not prev:
        return False  # another run claimed it (or it was cancelled) since we read it
    if prev["status"] == "pending":
        await pin.status_changed({**prev, "status": "in_run", "run_id": run_id}, "in_run")
    return True


async def release_inputs(run: dict, keep: list[str] | None = None):
    async for i in db.payroll_inputs.find({"run_id": run["_id"], "status": "in_run", "_id": {"$nin": keep or []}}):
        await db.payroll_inputs.update_one({"_id": i["_id"]}, {"$set": {"status": "pending", "run_id": None,
                                                                         "updated_at": now()}})
        await pin.status_changed({**i, "status": "pending", "run_id": None}, "pending")


async def compute(run_id: str, user: dict) -> dict:
    """Compute under a short lease on the run so two computes of one run don't interleave their payslips."""
    run = await db.payroll_runs.find_one_and_update(
        {"_id": run_id, "status": {"$in": list(EDITABLE)},
         "$or": [{"computing_at": None}, {"computing_at": {"$lt": now() - timedelta(minutes=2)}}]},
        {"$set": {"computing_at": now()}}, return_document=ReturnDocument.AFTER)
    if not run:
        cur = await db.payroll_runs.find_one({"_id": run_id}, {"status": 1})
        if not cur:
            raise HTTPException(404, "Payroll run not found")
        if cur["status"] not in EDITABLE:
            raise HTTPException(409, f"A {cur['status'].replace('_', ' ')} run can't be recomputed")
        raise HTTPException(409, "This run is being computed; try again in a moment")
    try:
        return await _compute(run, user)
    finally:
        await db.payroll_runs.update_one({"_id": run_id}, {"$unset": {"computing_at": ""}})


async def _compute(run: dict, user: dict) -> dict:
    run_id = run["_id"]
    warnings = []
    # a rejected run gave its coverage back; take it again (employees another run took meanwhile drop out)
    held = await claim_coverage(run, run["employee_ids"])
    if len(held) != len(run["employee_ids"]):
        lost = len(run["employee_ids"]) - len(held)
        if not held:
            raise HTTPException(409, "Every employee of this run is now in another payroll run for the same cycle; "
                                     "cancel this run")
        warnings.append(f"{lost} employee(s) dropped: they are now in another payroll run for this cycle")
        run["employee_ids"] = held
        await db.payroll_runs.update_one({"_id": run_id}, {"$set": {"employee_ids": held}})
    cfg = await payroll_cfg(run["company_id"])
    start, end, fraction = cycle_bounds(run["period"], run["cycle"])
    emps = await db.employees.find({"_id": {"$in": run["employee_ids"]}}).to_list(5000)
    by_user = {e["user_id"]: e for e in emps if e.get("user_id")}
    by_id = {e["_id"]: e for e in emps}
    att = await month_summary(list(by_id), start, end)
    # unpaid leave days inside the cycle
    unpaid = {e: 0 for e in by_id}
    async for lv in db.leave_requests.find({"employee_id": {"$in": list(by_id)}, "status": "approved", "paid": False,
                                            "start": {"$lte": end.isoformat()}, "end": {"$gte": start.isoformat()}}):
        s, e = max(date.fromisoformat(lv["start"]), start), min(date.fromisoformat(lv["end"]), end)
        unpaid[lv["employee_id"]] += len(await working_days(s, e))
    ot = {e: {} for e in by_id}
    in_window = []
    async for o in db.overtime_requests.find({"employee_id": {"$in": list(by_id)}, "status": "approved",
                                              "date": {"$gte": start.isoformat(), "$lte": end.isoformat()}}):
        k = o.get("kind") or "regular"
        ot[o["employee_id"]][k] = round(ot[o["employee_id"]].get(k, 0) + float(o["hours"]), 2)
        in_window.append(o["_id"])
    late = await _late_requests(by_id, start, run_id)
    for lv in late["leave"]:
        unpaid[lv["employee_id"]] += len(await working_days(date.fromisoformat(lv["start"]), date.fromisoformat(lv["end"])))
    for o in late["overtime"]:
        k = o.get("kind") or "regular"
        ot[o["employee_id"]][k] = round(ot[o["employee_id"]].get(k, 0) + float(o["hours"]), 2)
    if late["leave"] or late["overtime"]:
        warnings.append(f"{len(late['overtime'])} overtime and {len(late['leave'])} unpaid leave request(s) approved after "
                        "their cycle's payroll are included in this run")
    for coll, rows in (("overtime_requests", [{"_id": i} for i in in_window] + late["overtime"]),
                       ("leave_requests", late["leave"])):
        if rows:
            await db[coll].update_many({"_id": {"$in": [r["_id"] for r in rows]}, "payroll_run_id": {"$in": [None, run_id]}},
                                       {"$set": {"payroll_run_id": run_id}})
    # payroll inputs (reimbursements, commissions, advance deductions) queued up to this period
    keep, per_emp = [], {e: [] for e in by_id}
    q = {"company_id": run["company_id"], "period": {"$lte": run["period"]},
         "$or": [{"status": "pending"}, {"status": "in_run", "run_id": run_id}]}
    orphans = 0
    async for i in db.payroll_inputs.find(q).sort("created_at", 1):
        emp = by_id.get(i.get("employee_id")) or by_user.get((i.get("employee") or {}).get("id"))
        if not emp:
            if not await db.employees.find_one({"$or": [{"_id": i.get("employee_id")},
                                                        {"user_id": (i.get("employee") or {}).get("id")}]}, {"_id": 1}):
                orphans += 1
            continue
        amt, cur = int(i["amount_minor"]), i.get("currency") or run["currency"]
        if cur != run["currency"]:
            try:
                amt = (await fx.convert(amt, cur, run["currency"], end))["amount_minor"]
            except LookupError:
                warnings.append(f"No {cur} rate for {i['label']} ({emp['name']}); left for the next run")
                continue
        if not await _claim_input(run_id, i["_id"]):
            continue  # only inputs this run holds go on its payslips
        per_emp[emp["_id"]].append({"id": i["_id"], "kind": i["kind"], "amount_minor": amt,
                                    "label": i["label"] + (f" ({cur} converted)" if cur != run["currency"] else "")})
        keep.append(i["_id"])
    if orphans:
        warnings.append(f"{orphans} queued payroll input(s) belong to people with no employee record")
    await release_inputs(run, keep)

    totals = {k: 0 for k in TOTAL_KEYS}
    by_dept: dict = {}
    slips = []
    for eid, emp in by_id.items():
        a = att[eid]
        r = compute_slip(cfg=cfg, employee=emp, fraction=fraction,
                         attendance={"absent_days": a.get("absent", 0), "unpaid_leave_days": unpaid[eid],
                                     "late_minutes": a.get("late_minutes", 0)},
                         ot_hours=ot[eid], inputs=per_emp[eid])
        if r["net_minor"] < 0:
            warnings.append(f"{emp['name']}: deductions exceed pay (net {r['net_minor'] / 100:,.2f})")
        dept = emp.get("department") or "Unassigned"
        d = by_dept.setdefault(dept, {"gross_minor": 0, "employer_minor": 0})
        d["gross_minor"] += r["gross_minor"]
        d["employer_minor"] += r["employer_contrib_minor"]
        for k in TOTAL_KEYS:
            totals[k] += r[k]
        slips.append({"_id": new_id("ps"), "run_id": run_id, "run_number": run["number"], "company_id": run["company_id"],
                      "period": run["period"], "cycle": run["cycle"], "start": start.isoformat(), "end": end.isoformat(),
                      "pay_date": run["pay_date"], "currency": run["currency"], "employee_id": eid,
                      "user_id": emp.get("user_id"),
                      "employee": {"id": eid, "name": emp["name"], "employee_no": emp.get("employee_no"),
                                   "position": emp.get("position")},
                      "department": dept, "attendance": {**a, "unpaid_leave_days": unpaid[eid], "ot": ot[eid]},
                      "status": "computed", "created_at": now(), **r})
    upd = {"status": "computed", "totals": totals, "by_department": by_dept, "warnings": warnings, "input_ids": keep,
           "employee_count": len(slips), "computed_at": now(), "updated_at": now()}
    res = await db.payroll_runs.update_one({"_id": run_id, "status": {"$in": list(EDITABLE)}}, {"$set": upd})
    if not res.modified_count:  # cancelled while computing: give back what this compute took
        cur = await db.payroll_runs.find_one({"_id": run_id})
        await release_inputs(cur)
        await release_coverage(run_id)
        raise HTTPException(409, f"The run was {cur['status']} while computing")
    await db.payslips.delete_many({"run_id": run_id})
    if slips:
        await db.payslips.insert_many(slips)
    await audit.log(user, "payroll.computed", "payroll_run", run_id, after={"totals": totals, "inputs": len(keep)},
                    company_id=run["company_id"])
    return await db.payroll_runs.find_one({"_id": run_id})


def check_balance(run: dict) -> dict:
    t, dept = run["totals"], run.get("by_department") or {}
    dr = (sum(v["gross_minor"] for v in dept.values()) + sum(v["employer_minor"] for v in dept.values())
          + t["commission_minor"] + t["reimbursement_minor"])
    cr = (t["employee_contrib_minor"] + t["employer_contrib_minor"] + t["withholding_minor"]
          + t["other_deductions_minor"] + t["advance_deductions_minor"] + t["net_minor"])
    return {"debit_minor": dr, "credit_minor": cr, "balanced": dr == cr}


async def submit(run_id: str, user: dict) -> dict:
    run = await db.payroll_runs.find_one({"_id": run_id})
    if not run:
        raise HTTPException(404, "Payroll run not found")
    if run["status"] not in ("computed", "rejected"):
        raise HTTPException(409, "Compute the run before submitting it")
    if run["status"] == "rejected":
        run = await compute(run_id, user)
    if not check_balance(run)["balanced"]:
        raise HTTPException(409, "The run's totals don't balance; recompute it")
    # claim the run first: one conditional update, so a recompute or cancel in flight can't be overwritten
    claimed = await db.payroll_runs.update_one(
        {"_id": run_id, "status": "computed", "computed_at": run.get("computed_at"),
         "$or": [{"computing_at": None}, {"computing_at": {"$lt": now() - timedelta(minutes=2)}}]},
        {"$set": {"status": "pending_approval", "approval_id": None, "submitted_at": now(), "updated_at": now()}})
    if not claimed.modified_count:
        raise HTTPException(409, "The run changed while submitting (recomputed or cancelled); reload it")
    try:
        apr = await approvals.request(
            doc_type="payroll", doc_id=run_id, requester=user, amount_minor=max(run["totals"]["net_minor"], 0),
            currency=run["currency"], company_id=run["company_id"], department="Finance",
            title=f"Payroll {run['number']} {run['period']}" + (f" cycle {run['cycle']}" if run["cycle"] else "")
                  + f" ({run['employee_count']} employees)",
            link=f"/hr/payroll/{run_id}")
    except BaseException:
        await db.payroll_runs.update_one({"_id": run_id, "status": "pending_approval", "approval_id": None},
                                         {"$set": {"status": "computed", "updated_at": now()}})
        raise
    linked = await db.payroll_runs.update_one({"_id": run_id, "status": "pending_approval"},
                                              {"$set": {"approval_id": apr["_id"]}})
    if not linked.modified_count:  # cancelled while the approval was being raised: withdraw it
        await db.approvals.update_one({"_id": apr["_id"], "status": "pending"}, {"$set": {"status": "cancelled"}})
        raise HTTPException(409, "The run was cancelled while submitting")
    await audit.log(user, "payroll.submitted", "payroll_run", run_id, before={"status": run["status"]},
                    after={"status": "pending_approval"}, company_id=run["company_id"])
    if apr["status"] == "approved":
        await _decided(apr)
    return await db.payroll_runs.find_one({"_id": run_id})


@approvals.on_decided("payroll")
async def _decided(apr: dict):
    run = await db.payroll_runs.find_one({"_id": apr["doc_id"]})
    if not run or run["status"] != "pending_approval" or run.get("approval_id") not in (None, apr["_id"]):
        return
    last = next((s["decided_by"] for s in reversed(apr.get("steps") or []) if s.get("decided_by")), None)
    if apr["status"] == "approved":
        res = await db.payroll_runs.update_one({"_id": run["_id"], "status": "pending_approval"}, {"$set": {
            "status": "approved", "approved_on": local_today().isoformat(), "approved_by": last, "updated_at": now()}})
        if not res.modified_count:
            return
        await db.payslips.update_many({"run_id": run["_id"]}, {"$set": {"status": "approved"}})
        await hooks.payroll_approved(run["_id"], by=last)
        # P25 (FLOW2-10): finance opens the books (the accountant has no People Hub access); the journal is there
        await notify(title=f"Payroll {run['number']} approved and posted", roles=FINANCE_ROLES,
                     body=f"{run['company_id']} {run['period']}: net pay {run['currency']} "
                          f"{run['totals']['net_minor'] / 100:,.2f} is due on {run['pay_date']}.",
                     link="/finance/journal-entries", entity="payroll_run", entity_id=run["_id"])
    else:
        res = await db.payroll_runs.update_one({"_id": run["_id"], "status": "pending_approval"}, {"$set": {
            "status": "rejected", "updated_at": now(), "input_ids": [],
            "rejected_comment": next((s.get("comment") for s in apr["steps"] if s["status"] == "rejected"), None)}})
        if not res.modified_count:
            return
        # a rejected run holds nothing: its inputs go back to the queue and its employees can go in another run.
        # Resubmitting recomputes it, which claims both again.
        await release_inputs(run)
        await release_coverage(run["_id"])


async def mark_paid(run_id: str, user: dict, paid_on: str | None = None) -> dict:
    on = paid_on or local_today().isoformat()
    try:
        day = date.fromisoformat(on)
    except ValueError:
        raise HTTPException(400, "Paid on must be a date (YYYY-MM-DD)")
    if day > local_today():
        raise HTTPException(400, "The payment date can't be in the future")
    accrual = await books.entry_by_key(f"pay:{run_id}")
    if accrual and on < accrual["date"]:
        raise HTTPException(400, f"The payment date can't be before the payroll was booked ({accrual['date']})")
    run = await db.payroll_runs.find_one_and_update(  # approved -> paid exactly once
        {"_id": run_id, "status": "approved"},
        {"$set": {"status": "paid", "paid_on": on, "paid_by": {"id": user["_id"], "name": user.get("name")},
                  "updated_at": now()}})
    if not run:
        if not await db.payroll_runs.find_one({"_id": run_id}, {"_id": 1}):
            raise HTTPException(404, "Payroll run not found")
        raise HTTPException(409, "Only an approved run can be marked paid")
    await db.payslips.update_many({"run_id": run_id}, {"$set": {"status": "paid", "paid_on": on}})
    await hooks.payroll_paid(run_id, by={"id": user["_id"], "name": user.get("name")}, on=on)
    async for i in db.payroll_inputs.find({"run_id": run_id, "status": "in_run"}):
        await db.payroll_inputs.update_one({"_id": i["_id"]}, {"$set": {"status": "paid", "updated_at": now()}})
        await pin.status_changed({**i, "status": "paid"}, "paid")
    await audit.log(user, "payroll.paid", "payroll_run", run_id, before={"status": "approved"},
                    after={"status": "paid", "paid_on": on}, company_id=run["company_id"])
    await notify(title=f"Payroll {run['number']} paid", roles=FINANCE_ROLES,
                 body=f"{run['company_id']} {run['period']} net pay released on {on}.", link="/finance/journal-entries",
                 entity="payroll_run", entity_id=run_id)
    for uid in [s["user_id"] async for s in db.payslips.find({"run_id": run_id, "user_id": {"$ne": None}}, {"user_id": 1})]:
        await notify(title=f"Your payslip for {run['period']} is ready", user_ids=[uid], link="/me/payslips",
                     entity="payroll_run", entity_id=run_id)
    return await db.payroll_runs.find_one({"_id": run_id})


async def cancel(run_id: str, user: dict, reason: str | None) -> dict:
    run = await db.payroll_runs.find_one_and_update(
        {"_id": run_id, "status": {"$nin": ["approved", "paid", "cancelled"]}},
        {"$set": {"status": "cancelled", "cancel_reason": reason, "input_ids": [], "updated_at": now()}})
    if not run:
        cur = await db.payroll_runs.find_one({"_id": run_id}, {"status": 1})
        if not cur:
            raise HTTPException(404, "Payroll run not found")
        raise HTTPException(409, f"A {cur['status']} run can't be cancelled")
    await release_inputs(run)
    await release_coverage(run_id)
    if run.get("approval_id"):
        await db.approvals.update_one({"_id": run["approval_id"], "status": "pending"}, {"$set": {"status": "cancelled"}})
    await db.payslips.update_many({"run_id": run_id}, {"$set": {"status": "cancelled"}})
    await audit.log(user, "payroll.cancelled", "payroll_run", run_id, before={"status": run["status"]},
                    after={"status": "cancelled"}, reason=reason, company_id=run["company_id"])
    return await db.payroll_runs.find_one({"_id": run_id})


# ---------- routes ----------

async def _run(run_id: str, user: dict) -> dict:
    run = await db.payroll_runs.find_one({"_id": run_id, **scope_filter(user)})
    if not run:
        raise HTTPException(404, "Payroll run not found")
    return run


@router.get("/payroll/config/{company_id}")
async def config(company_id: str, user: dict = Depends(require("hr"))):
    ensure_company(user, company_id)
    return {"company_id": company_id, **(await payroll_cfg(company_id))}


@router.get("/payroll/runs")
async def list_runs(user: dict = Depends(require("hr")), company_id: str | None = None, status: str | None = None,
                    limit: int = Query(200, ge=1, le=1000)):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if status and status != "all":
        f["status"] = status
    return {"items": [out(r) async for r in db.payroll_runs.find(f, {"employee_ids": 0})
                      .sort([("period", -1), ("cycle", -1), ("created_at", -1)]).limit(limit)]}


@router.post("/payroll/runs")
async def new_run(body: RunIn, user: dict = Depends(require("hr", "create"))):
    ensure_company(user, body.company_id)
    return out(await create_run(body, user))


@router.get("/payroll/runs/{run_id}")
async def get_run(run_id: str, user: dict = Depends(require("hr"))):
    run = await _run(run_id, user)
    slips = [out(s) async for s in db.payslips.find({"run_id": run_id}, {"lines": 0}).sort("employee.name", 1)]
    ins = [out(i) async for i in db.payroll_inputs.find({"run_id": run_id})]
    journals = await books.entries_for("payroll_run", run_id)
    return out(run) | {"payslips": slips, "inputs": ins, "journals": journals, "balance": check_balance(run)}


@router.post("/payroll/runs/{run_id}/compute")
async def compute_run(run_id: str, user: dict = Depends(require("hr", "edit"))):
    await _run(run_id, user)
    return out(await compute(run_id, user))


@router.post("/payroll/runs/{run_id}/submit")
async def submit_run(run_id: str, user: dict = Depends(require("hr", "edit"))):
    await _run(run_id, user)
    return out(await submit(run_id, user))


class PaidIn(BaseModel):
    paid_on: str | None = None


@router.post("/payroll/runs/{run_id}/paid")
async def paid_run(run_id: str, body: PaidIn, user: dict = Depends(require("hr", "edit"))):
    await _run(run_id, user)
    return out(await mark_paid(run_id, user, body.paid_on))


class CancelIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)  # HR-03: a cancelled run always says why (audit trail)


@router.post("/payroll/runs/{run_id}/cancel")
async def cancel_run(run_id: str, body: CancelIn, user: dict = Depends(require("hr", "edit"))):
    await _run(run_id, user)
    return out(await cancel(run_id, user, body.reason))


@router.get("/payslips/{slip_id}")
async def get_payslip(slip_id: str, user: dict = Depends(require("hr"))):
    s = await db.payslips.find_one({"_id": slip_id, **scope_filter(user)})
    if not s:
        raise HTTPException(404, "Payslip not found")
    return out(s)


@router.get("/payroll/inputs")
async def list_inputs(user: dict = Depends(require("hr")), company_id: str | None = None, status: str | None = "pending"):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if status and status != "all":
        f["status"] = status
    items = [out(i) async for i in db.payroll_inputs.find(f).sort("created_at", -1).limit(1000)]
    if status == "pending":
        await held_reasons(items)
    return {"items": items, "held": sum(1 for i in items if i.get("held"))}


async def held_reasons(items: list[dict]) -> list[dict]:
    """FIN-23: why each pending input is still queued, in words HR can act on. `held` marks the ones no run will pick up
    until HR fixes something (no employee record, or the employee is inactive); the rest just wait for the next run."""
    if not items:
        return items
    eids = {i.get("employee_id") for i in items if i.get("employee_id")}
    uids = {(i.get("employee") or {}).get("id") for i in items if (i.get("employee") or {}).get("id")}
    emps = await db.employees.find({"$or": [{"_id": {"$in": list(eids)}}, {"user_id": {"$in": list(uids)}}]},
                                   {"status": 1, "user_id": 1, "name": 1}).to_list(5000)
    by_key = {e["_id"]: e for e in emps} | {e["user_id"]: e for e in emps if e.get("user_id")}
    for i in items:
        e = by_key.get(i.get("employee_id")) or by_key.get((i.get("employee") or {}).get("id"))
        i["employee_record_id"] = e["_id"] if e else None
        if not e:
            i["held"], i["held_reason"] = True, "No employee record for this person, so no run can pick it up"
        elif e.get("status") != "active":
            i["held"], i["held_reason"] = True, "The employee record is inactive, so no run includes them"
        else:
            i["held"], i["held_reason"] = False, f"Waits for the next payroll run (period {i.get('period')})"
    return items
