"""KPI-04/05 commission runs: per company per month, computed from the rules engine (`commission_plan` for the
standard rate and windfall multiplier, `commission_policy` for basis, category rates and the accelerator).

Lifecycle: draft (computed, editable, recomputable) -> submitted (approval doc_type "commission") -> approved
(posted through finance.hooks.commission_approved, one payroll input per rep) -> in_payroll -> paid, as payroll
reports back through hr.inputs. A draft can be cancelled and a submitted run rejected; either frees its deals.

A deal (sales order) is commissioned once: `commission_deals` holds one lock per sales order naming the run that
owns it, so a second run for the same month (a supplementary run for late deals) only picks up what is left."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints
from pymongo.errors import BulkWriteError, DuplicateKeyError, OperationFailure

from app.core import approvals, audit, fx, jobs, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import actor, company_currency, ensure_company, out, PhpConverter
from app.modules.field.common import DEFAULT_COMMISSION
from app.modules.finance import hooks
from app.modules.finance import queries as books
from app.modules.hr import inputs
from app.modules.kpi import metrics
from app.modules.kpi.rules import DEFAULT_POLICY
from app.rules import get

router = APIRouter(prefix="/kpi/commissions", tags=["kpi"])
SYSTEM = {"type": "system", "id": "system", "name": "System"}
ACTIVE = ("draft", "submitted", "approved", "in_payroll", "paid")
FREED = ("cancelled", "rejected")
PENDING = ("draft", "submitted")  # computed but not approved yet: "awaiting approval", not earned
EARNED = ("approved", "in_payroll", "paid")
MAX_ADJUSTMENT_MINOR = 10 ** 12  # 10 billion in major units: far above any real incentive, far below int64

register(Dataset("commission_runs", "Commission runs", "commission_runs", "kpi",
                 [("number", "Run"), ("company_id", "Company"), ("period", "Month"), ("status", "Status"),
                  ("basis", "Basis"), ("reps", "Reps"), ("deals", "Deals"), ("total_minor", "Total", "money"),
                  ("currency", "Currency"), ("approved_on", "Approved", "date")],
                 scoped=True, sort=[("period", -1), ("number", -1)]))
register(Dataset("commission_lines", "Incentive report (commission per rep)", "commission_lines", "kpi",
                 [("number", "Run"), ("company_id", "Company"), ("period", "Month"), ("status", "Status"),
                  ("employee.name", "Rep"), ("department", "Department"), ("deals", "Deals"),
                  ("worked_base_minor", "Worked deal value", "money"), ("windfall_base_minor", "Windfall deal value", "money"),
                  ("worked_minor", "Worked commission", "money"), ("windfall_minor", "Windfall commission", "money"),
                  ("accelerator_minor", "Accelerator", "money"), ("adjustments_minor", "Adjustments", "money"),
                  ("amount_minor", "Commission earned", "money"), ("currency", "Currency"),
                  ("attainment_pct", "Target attainment %")],
                 scoped=True, sort=[("period", -1), ("number", -1), ("employee.name", 1)]))


# ---------- policy ----------

async def policy() -> dict:
    plan = {**DEFAULT_COMMISSION, **(await get("commission_plan", DEFAULT_COMMISSION) or {})}
    pol = {**DEFAULT_POLICY, **(await get("commission_policy", DEFAULT_POLICY) or {})}
    acc = {**DEFAULT_POLICY["accelerator"], **(pol.get("accelerator") or {})}
    versions = {r["_id"]: r.get("version", 1) async for r in db.rules.find(
        {"_id": {"$in": ["commission_plan", "commission_policy"]}}, {"version": 1})}
    placeholder = await db.rules.count_documents({"_id": {"$in": ["commission_plan", "commission_policy"]},
                                                  "placeholder": True}) > 0
    return {"rate_pct": float(plan["rate_pct"]), "windfall_multiplier": float(plan["windfall_multiplier"]),
            "basis": pol.get("basis") or "po_value", "category_rates": pol.get("category_rates") or {},
            "accelerator": acc, "versions": versions, "placeholder": placeholder}


def treatment(deal_type: str, rate_pct: float, mult: float) -> str:
    if deal_type == "windfall":
        return f"Windfall: {rate_pct:g}% x {mult:g} = {rate_pct * mult:g}%"
    return f"Worked: {rate_pct:g}%"


def deal_rate(so: dict, pol: dict) -> float:
    """Standard rate, or the line-weighted category rates when the policy sets any."""
    cats = pol["category_rates"]
    lines = so.get("lines") or []
    total = sum(int(ln.get("line_total_minor") or 0) for ln in lines)
    if not cats or not total:
        return pol["rate_pct"]
    w = sum(int(ln.get("line_total_minor") or 0) * float(cats.get(ln.get("category"), pol["rate_pct"])) for ln in lines)
    return round(w / total, 4)


# ---------- deals ----------

async def candidate_orders(company_id: str, period: str, basis: str) -> list[dict]:
    p = metrics.parse_period(period)
    base = {"company_id": company_id, "status": {"$ne": "cancelled"},
            "deal.type": {"$in": ["worked", "windfall"]}, "deal.rep.id": {"$ne": None}}
    fields = {"number": 1, "customer_code": 1, "customer_name": 1, "po_date": 1, "currency": 1, "total_minor": 1,
              "lines.category": 1, "lines.line_total_minor": 1, "deal": 1, "company_id": 1}
    if basis == "collected":
        # fully paid in the month: its invoices are all paid (void ones ignored) and the last payment falls in it
        paid = {}
        async for inv in db.invoices.find({"company_id": company_id, "so_id": {"$ne": None}, "status": {"$ne": "void"}},
                                          {"so_id": 1, "status": 1, "paid_date": 1}):
            row = paid.setdefault(inv["so_id"], {"all": True, "last": None})
            row["all"] &= inv["status"] == "paid"
            row["last"] = max(filter(None, [row["last"], inv.get("paid_date")]), default=None)
        ids = [so for so, r in paid.items() if r["all"] and r["last"] and p["start"] <= r["last"] < p["end"]]
        return [s async for s in db.sales_orders.find({**base, "_id": {"$in": ids}}, fields).sort("po_date", 1)]
    return [s async for s in db.sales_orders.find({**base, "po_date": {"$gte": p["start"], "$lt": p["end"]}},
                                                  fields).sort("po_date", 1)]


async def lock_deals(run: dict, so_ids: list[str]) -> set[str]:
    """Take the lock on each order for this run; orders another live run holds are left out."""
    await db.commission_deals.delete_many({"run_id": run["_id"]})
    if so_ids:
        docs = [{"_id": s, "run_id": run["_id"], "company_id": run["company_id"], "period": run["period"], "at": now()}
                for s in so_ids]
        try:
            await db.commission_deals.insert_many(docs, ordered=False)
        except BulkWriteError:
            pass  # held by another run
    return {d["_id"] async for d in db.commission_deals.find({"run_id": run["_id"]}, {"_id": 1})}


async def release_deals(run_id: str) -> int:
    return (await db.commission_deals.delete_many({"run_id": run_id})).deleted_count


# ---------- compute ----------

async def _department(uid: str) -> str:
    emp = await db.employees.find_one({"user_id": uid}, {"department": 1})
    if emp and emp.get("department"):
        return emp["department"]
    u = await db.users.find_one({"_id": uid}, {"department": 1})
    return (u or {}).get("department") or "Sales"


async def _attainment(uid: str, period: str) -> float | None:
    """Rep's PO value in the month (every company, PHP) against their sales target; None for people without one."""
    u = await db.users.find_one({"_id": uid}, {"role_ids": 1})
    if "sales_rep" not in ((u or {}).get("role_ids") or []):
        return None
    p = metrics.parse_period(period)
    php = PhpConverter()
    total = 0
    async for so in db.sales_orders.find({"deal.rep.id": uid, "status": {"$ne": "cancelled"},
                                          "po_date": {"$gte": p["start"], "$lt": p["end"]}},
                                         {"total_minor": 1, "currency": 1}):
        total += await php(so.get("total_minor"), so.get("currency"))
    target = await metrics.sales_target(uid, 1)
    return round(100 * total / target, 1) if target else None


async def _to_company(amount: int, cur: str, company_cur: str, on: str | None) -> int:
    if cur == company_cur:
        return int(amount)
    try:
        return int((await fx.convert(int(amount), cur, company_cur, date.fromisoformat(on) if on else None))["amount_minor"])
    except (LookupError, KeyError, ValueError):
        return int((await fx.convert(int(amount), cur, company_cur))["amount_minor"])


async def compute(run: dict) -> dict:
    """(Re)build the run's lines from the rules and the deals it can lock. Adjustments are kept."""
    pol = await policy()
    orders = await candidate_orders(run["company_id"], run["period"], pol["basis"])
    held = await lock_deals(run, [o["_id"] for o in orders])
    mult = pol["windfall_multiplier"]
    acc = pol["accelerator"]
    lines: dict[str, dict] = {}
    for so in orders:
        if so["_id"] not in held:
            continue
        rep = so["deal"]["rep"]
        line = lines.get(rep["id"])
        if not line:
            line = lines[rep["id"]] = {
                "employee": {"id": rep["id"], "name": rep.get("name")}, "department": await _department(rep["id"]),
                "worked_base_minor": 0, "windfall_base_minor": 0, "worked_minor": 0, "windfall_minor": 0,
                "accelerator_minor": 0, "adjustments_minor": 0, "amount_minor": 0,
                "attainment_pct": await _attainment(rep["id"], run["period"]), "accelerated": False,
                "deals": [], "adjustments": []}
        kind = so["deal"]["type"]
        base = await _to_company(so.get("total_minor") or 0, so.get("currency") or run["currency"], run["currency"],
                                 so.get("po_date"))
        rate = deal_rate(so, pol)
        eff = rate * (mult if kind == "windfall" else 1.0)
        comm = int(round(base * eff / 100))
        line[f"{kind}_base_minor"] += base
        line[f"{kind}_minor"] += comm
        line["deals"].append({"so_id": so["_id"], "number": so.get("number"), "customer_name": so.get("customer_name"),
                              "po_date": so.get("po_date"), "type": kind, "override": bool(so["deal"].get("override")),
                              "evidence": len(so["deal"].get("evidence") or []),
                              "order_currency": so.get("currency"), "order_total_minor": so.get("total_minor"),
                              "base_minor": base, "rate_pct": rate, "multiplier": mult if kind == "windfall" else 1.0,
                              "effective_pct": round(eff, 4), "commission_minor": comm,
                              "treatment": treatment(kind, rate, mult)})
    for line in lines.values():
        att = line["attainment_pct"]
        if acc.get("enabled") and att is not None and att >= float(acc["threshold_pct"]):
            line["accelerated"] = True
            line["accelerator_minor"] = int(round(line["worked_minor"] * (float(acc["multiplier"]) - 1)))
    for adj in run.get("adjustments") or []:
        uid = adj["employee"]["id"]
        line = lines.get(uid)
        if not line:
            line = lines[uid] = {"employee": adj["employee"], "department": await _department(uid),
                                 "worked_base_minor": 0, "windfall_base_minor": 0, "worked_minor": 0,
                                 "windfall_minor": 0, "accelerator_minor": 0, "adjustments_minor": 0, "amount_minor": 0,
                                 "attainment_pct": await _attainment(uid, run["period"]), "accelerated": False,
                                 "deals": [], "adjustments": []}
        line["adjustments"].append(adj)
        line["adjustments_minor"] += int(adj["amount_minor"])
    for line in lines.values():
        line["amount_minor"] = (line["worked_minor"] + line["windfall_minor"] + line["accelerator_minor"]
                                + line["adjustments_minor"])
    ordered = sorted(lines.values(), key=lambda ln: (-ln["amount_minor"], ln["employee"]["name"] or ""))
    upd = {"lines": ordered, "policy": pol, "basis": pol["basis"], "reps": len(ordered),
           "deals": sum(len(ln["deals"]) for ln in ordered),
           "total_minor": sum(ln["amount_minor"] for ln in ordered),
           "worked_minor": sum(ln["worked_minor"] for ln in ordered),
           "windfall_minor": sum(ln["windfall_minor"] for ln in ordered),
           "computed_at": now(), "updated_at": now()}
    # only onto the run as it was read (draft, or submitting for submit): a nightly recompute must not rewrite
    # the lines of a run that was submitted or cancelled meanwhile
    res = await db.commission_runs.update_one({"_id": run["_id"], "status": run["status"]}, {"$set": upd})
    if not res.matched_count:
        raise HTTPException(409, "The run changed while computing; reload it")
    run = await db.commission_runs.find_one({"_id": run["_id"]})
    await sync_lines(run)
    return run


async def sync_lines(run: dict):
    """Flat per-rep rows behind the incentive report export (KPI-07)."""
    rows = [{"_id": f"{run['_id']}:{ln['employee']['id']}", "run_id": run["_id"], "number": run["number"],
             "company_id": run["company_id"], "period": run["period"], "status": run["status"],
             "currency": run["currency"], "employee": ln["employee"], "department": ln.get("department"),
             "deals": len(ln.get("deals") or []), **{k: ln.get(k, 0) for k in (
                 "worked_base_minor", "windfall_base_minor", "worked_minor", "windfall_minor", "accelerator_minor",
                 "adjustments_minor", "amount_minor")},
             "attainment_pct": ln.get("attainment_pct"), "accelerated": ln.get("accelerated", False)}
            for ln in run.get("lines") or []]
    # upsert by id, then drop rows no longer in the run (a parallel delete+insert raised duplicate keys)
    keep = [r["_id"] for r in rows] if run["status"] not in FREED else []
    for r in rows if keep else []:
        await db.commission_lines.replace_one({"_id": r["_id"]}, r, upsert=True)
    await db.commission_lines.delete_many({"run_id": run["_id"], "_id": {"$nin": keep}})


def _dup_draft(company_id: str, period: str) -> HTTPException:
    return HTTPException(409, f"{company_id} already has a draft run for {period}; recompute it instead")


async def create_run(company_id: str, period: str, by: dict) -> dict:
    """One live draft per company and month: the unique partial index on commission_runs (status draft) makes the
    insert itself the claim, so concurrent creates get one run and 409s. Runs after an approved one are supplementary."""
    try:
        metrics.check_period(period)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if len(period) != 7:
        raise HTTPException(400, "A commission run covers one month, e.g. 2026-11")
    if await db.commission_runs.find_one({"company_id": company_id, "period": period, "status": "draft"}, {"_id": 1}):
        raise _dup_draft(company_id, period)
    t = now()
    run = {"_id": new_id("cmr"), "number": None, "company_id": company_id,
           "currency": await company_currency(company_id, required=True), "period": period, "status": "draft", "lines": [],
           "adjustments": [], "total_minor": 0, "approval_id": None, "approved_on": None,
           "created_by": by if "type" in by else actor(by), "created_at": t, "updated_at": t,
           "events": [{"at": t, "type": "created", "by": by.get("name")}]}
    supplementary = await db.commission_runs.count_documents(
        {"company_id": company_id, "period": period, "status": {"$in": list(ACTIVE)}})
    run["supplementary"] = supplementary > 0
    try:
        await db.commission_runs.insert_one(run)
    except DuplicateKeyError:
        raise _dup_draft(company_id, period)
    # numbered only once the claim is won, so losing races leave no gaps in the CR sequence
    run["number"] = await seq.next_number("CR", company_id)
    await db.commission_runs.update_one({"_id": run["_id"]}, {"$set": {"number": run["number"]}})
    return await compute(run)


# ---------- approval and payroll ----------

async def _event(run_id: str, kind: str, by: str | None, note: str | None = None, **sets):
    await db.commission_runs.update_one({"_id": run_id}, {
        "$set": {**sets, "updated_at": now()},
        "$push": {"events": {"at": now(), "type": kind, "by": by, "note": note}}})


@approvals.on_decided("commission")
async def _decided(apr: dict):
    run = await db.commission_runs.find_one({"_id": apr["doc_id"]})
    if not run or run["status"] != "submitted" or run.get("approval_id") not in (None, apr["_id"]):
        return
    last = next((s.get("decided_by") for s in reversed(apr["steps"]) if s.get("decided_by")), None) or SYSTEM
    if apr["status"] != "approved":
        await release_deals(run["_id"])
        await _event(run["_id"], "rejected", last.get("name"), apr["steps"][apr["current"]].get("comment"),
                     status="rejected")
        await sync_lines(await db.commission_runs.find_one({"_id": run["_id"]}))
        await audit.log({**last, "type": "user"}, "commission_run.rejected", "commission_run", run["_id"],
                        company_id=run["company_id"])
        return
    await _event(run["_id"], "approved", last.get("name"), status="approved", approved_on=local_today().isoformat(),
                 approved_by=last)
    await hooks.commission_approved(run["_id"], by=last)
    for ln in run["lines"]:
        if ln["amount_minor"] > 0:
            await inputs.queue(company_id=run["company_id"], currency=run["currency"], user=ln["employee"],
                               kind="commission", amount_minor=ln["amount_minor"],
                               label=f"Commission {run['period']} ({run['number']})",
                               source={"type": "commission_run", "id": f"{run['_id']}:{ln['employee']['id']}",
                                       "number": run["number"], "run_id": run["_id"]},
                               period=run["period"])
    await sync_lines(await db.commission_runs.find_one({"_id": run["_id"]}))
    await audit.log({**last, "type": "user"}, "commission_run.approved", "commission_run", run["_id"],
                    after={"total_minor": run["total_minor"]}, company_id=run["company_id"])


@inputs.on_status("commission_run")
async def _payroll_status(inp: dict, status: str):
    """Payroll moved a rep's commission input: the run is in payroll while any is, paid when all are."""
    run_id = (inp.get("source") or {}).get("run_id") or (inp.get("source") or {}).get("id", "").split(":")[0]
    run = await db.commission_runs.find_one({"_id": run_id})
    if not run or run["status"] not in ("approved", "in_payroll", "paid"):
        return
    # the triggering input may not be saved yet, so its new status counts over what is stored
    states = [status if i["_id"] == inp.get("_id") else i["status"] async for i in db.payroll_inputs.find(
        {"source.type": "commission_run", "source.run_id": run_id, "status": {"$ne": "cancelled"}}, {"status": 1})]
    states = states or [status]
    new = "paid" if states and all(s == "paid" for s in states) else \
        "in_payroll" if any(s in ("in_run", "paid") for s in states) else "approved"
    if new != run["status"]:
        await _event(run_id, new, "Payroll", f"payroll input {status}", status=new)
        await db.commission_lines.update_many({"run_id": run_id}, {"$set": {"status": new}})


# ---------- routes ----------

class RunIn(BaseModel):
    company_id: str
    period: str = Field(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


class AdjustmentIn(BaseModel):
    user_id: str
    amount_minor: int = Field(..., ge=-MAX_ADJUSTMENT_MINOR, le=MAX_ADJUSTMENT_MINOR)
    # stripped first, so the 5 characters are visible ones
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


class ReasonIn(BaseModel):
    reason: str | None = Field(None, max_length=500)


async def _run(run_id: str, user: dict) -> dict:
    run = await db.commission_runs.find_one({"_id": run_id, **scope_filter(user)})
    if not run:
        raise HTTPException(404, "Commission run not found")
    return run


def _summary(run: dict) -> dict:
    d = out(run)
    d.pop("lines", None)
    d.pop("events", None)
    return d


@router.get("/policy")
async def get_policy(user: dict = Depends(require("kpi"))):
    return await policy()


@router.get("/runs")
async def list_runs(user: dict = Depends(require("kpi")), company_id: str | None = None, period: str | None = None,
                    status: str | None = None, period_from: str | None = None, period_to: str | None = None,
                    limit: int = Query(100, ge=1, le=500)):
    """`status` may list several (comma separated); `period_from`/`period_to` (YYYY-MM, inclusive) let Command Deck's
    "Commissions earned" open the runs it adds up (P21 D)."""
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if period:
        f["period"] = period
    elif period_from or period_to:
        f["period"] = {**({"$gte": period_from} if period_from else {}), **({"$lte": period_to} if period_to else {})}
    if status:
        f["status"] = {"$in": status.split(",")}
    items = [_summary(r) async for r in db.commission_runs.find(f).sort([("period", -1), ("created_at", -1)]).limit(limit)]
    return {"items": items}


@router.post("/runs")
async def new_run(body: RunIn, user: dict = Depends(require("kpi", "create"))):
    ensure_company(user, body.company_id)
    run = await create_run(body.company_id, body.period, user)
    await audit.log(user, "commission_run.created", "commission_run", run["_id"],
                    after={"number": run["number"], "period": run["period"], "total_minor": run["total_minor"]},
                    company_id=run["company_id"])
    return out(run)


@router.get("/runs/{run_id}")
async def get_run(run_id: str, user: dict = Depends(require("kpi"))):
    run = await _run(run_id, user)
    apr = await db.approvals.find_one({"_id": run["approval_id"]}, {"status": 1, "steps": 1, "current": 1}) \
        if run.get("approval_id") else None
    pins = [out(i) async for i in db.payroll_inputs.find({"source.type": "commission_run", "source.run_id": run_id},
                                                         {"employee": 1, "amount_minor": 1, "status": 1, "run_id": 1})]
    return {**out(run), "approval": out(apr) if apr else None, "payroll_inputs": pins,
            "journal": await books.entry_by_key(f"comm:{run_id}")}


@router.post("/runs/{run_id}/recompute")
async def recompute(run_id: str, user: dict = Depends(require("kpi", "edit"))):
    run = await _run(run_id, user)
    if run["status"] != "draft":
        raise HTTPException(409, f"Only a draft can be recomputed (this run is {run['status']})")
    before = {"total_minor": run["total_minor"], "deals": run.get("deals")}
    run = await compute(run)
    await _event(run_id, "recomputed", user.get("name"))
    await audit.log(user, "commission_run.recomputed", "commission_run", run_id, before=before,
                    after={"total_minor": run["total_minor"], "deals": run.get("deals")}, company_id=run["company_id"])
    return out(await db.commission_runs.find_one({"_id": run_id}))


@router.post("/runs/{run_id}/adjustments")
async def add_adjustment(run_id: str, body: AdjustmentIn, user: dict = Depends(require("kpi", "edit"))):
    run = await _run(run_id, user)
    if run["status"] != "draft":
        raise HTTPException(409, "Adjustments can only be made on a draft run")
    if body.amount_minor == 0:
        raise HTTPException(400, "An adjustment needs an amount")
    who = await db.users.find_one({"_id": body.user_id, "active": True,
                                   "company_ids": {"$in": [run["company_id"], "*"]}}, {"name": 1})
    if not who:
        raise HTTPException(400, f"That person isn't in {run['company_id']}")
    adj = {"id": new_id("cma"), "employee": actor(who), "amount_minor": body.amount_minor, "reason": body.reason.strip(),
           "by": actor(user), "at": now()}
    res = await db.commission_runs.update_one({"_id": run_id, "status": "draft"}, {"$push": {"adjustments": adj}})
    if not res.matched_count:
        raise HTTPException(409, "Adjustments can only be made on a draft run")
    run = await compute(await db.commission_runs.find_one({"_id": run_id}))
    await audit.log(user, "commission_run.adjusted", "commission_run", run_id, after=adj, reason=body.reason,
                    company_id=run["company_id"])
    return out(run)


@router.delete("/runs/{run_id}/adjustments/{adj_id}")
async def remove_adjustment(run_id: str, adj_id: str, user: dict = Depends(require("kpi", "edit"))):
    run = await _run(run_id, user)
    if run["status"] != "draft":
        raise HTTPException(409, "Adjustments can only be changed on a draft run")
    adj = next((a for a in run.get("adjustments") or [] if a["id"] == adj_id), None)
    if not adj:
        raise HTTPException(404, "Adjustment not found")
    res = await db.commission_runs.update_one({"_id": run_id, "status": "draft"}, {"$pull": {"adjustments": {"id": adj_id}}})
    if not res.matched_count:
        raise HTTPException(409, "Adjustments can only be changed on a draft run")
    run = await compute(await db.commission_runs.find_one({"_id": run_id}))
    await audit.log(user, "commission_run.adjustment_removed", "commission_run", run_id, before=adj,
                    company_id=run["company_id"])
    return out(run)


@router.post("/runs/{run_id}/submit")
async def submit(run_id: str, user: dict = Depends(require("kpi", "edit"))):
    run = await _run(run_id, user)
    if run["status"] != "draft":
        raise HTTPException(409, f"This run is already {run['status']}")
    # draft -> submitting exactly once: adjustments and parallel submits are refused from here on
    if not await db.commission_runs.find_one_and_update({"_id": run_id, "status": "draft"},
                                                        {"$set": {"status": "submitting", "updated_at": now()}}):
        raise HTTPException(409, "This run is already being submitted")
    try:
        run = await compute(await db.commission_runs.find_one({"_id": run_id}))  # submit what the rules say now
        if not run["lines"] or run["total_minor"] <= 0:
            raise HTTPException(400, "Nothing to pay in this run")
        neg = [ln["employee"]["name"] for ln in run["lines"] if ln["amount_minor"] < 0]
        if neg:
            raise HTTPException(400, f"Commission can't be negative for {', '.join(neg)}; fix the adjustments")
        apr = await approvals.request(doc_type="commission", doc_id=run_id,
                                      title=f"Commission run {run['number']} ({run['company_id']}, {run['period']})",
                                      requester=user, amount_minor=run["total_minor"], currency=run["currency"],
                                      company_id=run["company_id"], link=f"/kpi/commissions/{run_id}",
                                      # KPI-04 segregation of duties: the submitter never approves their own run.
                                      # Their own tier is skipped only when no one else holds it (then the next
                                      # tier, the CEO, decides); a second finance manager would decide instead.
                                      department="Sales", skip_own_role="sole")
    except Exception:
        await db.commission_runs.update_one({"_id": run_id, "status": "submitting"}, {"$set": {"status": "draft"}})
        raise
    await _event(run_id, "submitted", user.get("name"), status="submitted", approval_id=apr["_id"], submitted_by=actor(user))
    await sync_lines(await db.commission_runs.find_one({"_id": run_id}))
    await audit.log(user, "commission_run.submitted", "commission_run", run_id,
                    after={"approval_id": apr["_id"], "total_minor": run["total_minor"]}, company_id=run["company_id"])
    if apr["status"] == "approved":  # an empty chain approves at once
        await _decided(apr)
    return out(await db.commission_runs.find_one({"_id": run_id}))


@router.post("/runs/{run_id}/reopen")
async def reopen(run_id: str, user: dict = Depends(require("kpi", "edit"))):
    """P28 (FLOW4-13): a rejected run goes back to draft with its adjustments (as a rejected payroll run is recomputed and
    resubmitted in place): its deals are locked and priced again by the rules as they stand now, then it can be submitted."""
    run = await _run(run_id, user)
    if run["status"] != "rejected":
        raise HTTPException(409, f"Only a rejected run can be reopened (this run is {run['status']})")
    try:  # one live draft per company and month: the unique partial index makes this the claim
        won = await db.commission_runs.update_one({"_id": run_id, "status": "rejected"}, {"$set": {
            "status": "draft", "approval_id": None, "updated_at": now()}})
    except DuplicateKeyError:
        raise _dup_draft(run["company_id"], run["period"])
    if not won.modified_count:
        raise HTTPException(409, "The run changed meanwhile; reload it")
    await _event(run_id, "reopened", user.get("name"))
    run = await compute(await db.commission_runs.find_one({"_id": run_id}))
    await sync_lines(run)
    await audit.log(user, "commission_run.reopened", "commission_run", run_id, company_id=run["company_id"])
    return out(await db.commission_runs.find_one({"_id": run_id}))


@router.post("/runs/{run_id}/cancel")
async def cancel(run_id: str, body: ReasonIn, user: dict = Depends(require("kpi", "edit"))):
    await _run(run_id, user)
    # draft -> cancelled in one conditional update, so a submit in flight keeps its deal locks
    if not await db.commission_runs.find_one_and_update({"_id": run_id, "status": "draft"},
                                                        {"$set": {"status": "cancelled", "updated_at": now()}}):
        raise HTTPException(409, "Only a draft can be cancelled; a submitted run is rejected in Approvals")
    run = await db.commission_runs.find_one({"_id": run_id})
    freed = await release_deals(run_id)
    await _event(run_id, "cancelled", user.get("name"), body.reason, status="cancelled")
    await sync_lines(await db.commission_runs.find_one({"_id": run_id}))
    await audit.log(user, "commission_run.cancelled", "commission_run", run_id, reason=body.reason,
                    after={"deals_freed": freed}, company_id=run["company_id"])
    return out(await db.commission_runs.find_one({"_id": run_id}))


# ---------- nightly draft (KPI-07) ----------

async def draft_current_month() -> dict:
    """Keep a draft for this month in every company: recompute it, or open one when new deals are waiting."""
    period = local_today().isoformat()[:7]
    pol = await policy()
    res = {"recomputed": 0, "created": 0}
    async for co in db.companies.find({}, {"_id": 1}):
        run = await db.commission_runs.find_one({"company_id": co["_id"], "period": period, "status": "draft"})
        if run:
            try:
                await compute(run)
                res["recomputed"] += 1
            except HTTPException:  # submitted or cancelled while recomputing
                pass
            continue
        orders = await candidate_orders(co["_id"], period, pol["basis"])
        held = {d["_id"] async for d in db.commission_deals.find({"_id": {"$in": [o["_id"] for o in orders]}}, {"_id": 1})}
        if any(o["_id"] not in held for o in orders):
            try:
                run = await create_run(co["_id"], period, SYSTEM)
            except HTTPException:  # someone opened the draft meanwhile
                continue
            await audit.log(SYSTEM, "commission_run.created", "commission_run", run["_id"],
                            after={"number": run["number"], "period": period, "by": "nightly job"},
                            company_id=co["_id"])
            res["created"] += 1
    return res


jobs.register("kpi_commission_draft", draft_current_month,
              description="Draft this month's commission run per company from the rules (KPI-04/07)", hour=2, minute=15)


async def _cancel_duplicate_drafts():
    """Before the one-draft index existed, racing creates could leave several drafts for a month: keep the oldest."""
    dups = db.commission_runs.aggregate([
        {"$match": {"status": "draft"}}, {"$sort": {"created_at": 1}},
        {"$group": {"_id": {"c": "$company_id", "p": "$period"}, "ids": {"$push": "$_id"}, "n": {"$sum": 1}}},
        {"$match": {"n": {"$gt": 1}}}])
    async for g in dups:
        for rid in g["ids"][1:]:
            await release_deals(rid)
            await _event(rid, "cancelled", "System", "duplicate draft for the month", status="cancelled")
            await sync_lines(await db.commission_runs.find_one({"_id": rid}))


async def ensure_indexes():
    await db.commission_runs.create_index([("company_id", 1), ("period", -1), ("status", 1)])
    await _cancel_duplicate_drafts()
    try:
        await db.commission_runs.create_index([("company_id", 1), ("period", 1)], name="one_draft_per_period",
                                              unique=True, partialFilterExpression={"status": "draft"})
    except OperationFailure:  # a duplicate slipped in between the sweep and the build; next start retries
        pass
    await db.commission_deals.create_index("run_id")
    await db.commission_lines.create_index([("employee.id", 1), ("period", -1)])
    await db.commission_lines.create_index("run_id")
