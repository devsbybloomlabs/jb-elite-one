"""Shared P5 contract between Expenses, KPI and Payroll (HR-04, EXP-06, KPI-04).

Other modules never write payroll runs. They queue *payroll inputs* here: one row per amount an employee should be
paid (or have deducted) on the next payroll of their company. The payroll run picks up every `pending` input for its
company whose `period` is on or before the run's period, marks them `in_run`, and `paid` once the run is paid.

payroll_inputs: {_id, company_id, currency, employee: {id (user id), name}, employee_id (employees._id or None),
                 kind: reimbursement | commission | advance_deduction | adjustment, amount_minor (> 0; deductions are
                 positive amounts with a deduction kind), label, period "YYYY-MM", source: {type, id, number},
                 status: pending | in_run | paid | cancelled, run_id, created_at, updated_at}
Unique per (source.type, source.id, kind), so queueing is idempotent.

When payroll moves inputs to `in_run` or `paid` it calls `status_changed`, which runs the handler the source module
registered with `@on_status("<source.type>")` (e.g. expenses marks the claim reimbursed when its input is paid).
"""


from pymongo.errors import DuplicateKeyError

from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now

KINDS = ("reimbursement", "commission", "advance_deduction", "adjustment")
EARNING_KINDS = ("reimbursement", "commission", "adjustment")
DEDUCTION_KINDS = ("advance_deduction",)


ON_STATUS: dict = {}


def on_status(source_type: str):
    """Register `async fn(input_doc, status)` for inputs of this source type."""
    def wrap(fn):
        ON_STATUS[source_type] = fn
        return fn
    return wrap


async def status_changed(inp: dict, status: str):
    fn = ON_STATUS.get((inp.get("source") or {}).get("type"))
    if fn:
        await fn(inp, status)


async def employee_for_user(user_id: str) -> dict | None:
    return await db.employees.find_one({"user_id": user_id})


async def queue(*, company_id: str, currency: str, user: dict, kind: str, amount_minor: int, label: str,
                source: dict, period: str | None = None) -> dict | None:
    """Queue an amount for the employee's next payroll. `user` is {id, name} or a user doc. Returns the input
    (the existing one when this source was already queued)."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if int(amount_minor) <= 0:
        return None
    uid = user.get("id") or user.get("_id")
    emp = await employee_for_user(uid)
    doc = {"_id": new_id("pin"), "company_id": company_id, "currency": currency,
           "employee": {"id": uid, "name": user.get("name")}, "employee_id": emp["_id"] if emp else None,
           "kind": kind, "amount_minor": int(amount_minor), "label": label,
           "period": period or local_today().isoformat()[:7], "source": source, "status": "pending", "run_id": None,
           "created_at": now(), "updated_at": now()}
    try:
        await db.payroll_inputs.insert_one(doc)
    except DuplicateKeyError:
        return await db.payroll_inputs.find_one({"source.type": source["type"], "source.id": source["id"], "kind": kind})
    return doc


async def cancel(source_type: str, source_id: str) -> int:
    """Withdraw pending inputs for a source (e.g. a claim reversed before payroll). In-run/paid inputs stay."""
    res = await db.payroll_inputs.update_many(
        {"source.type": source_type, "source.id": source_id, "status": "pending"},
        {"$set": {"status": "cancelled", "updated_at": now()}})
    return res.modified_count


async def ensure_indexes():
    await db.payroll_inputs.create_index([("source.type", 1), ("source.id", 1), ("kind", 1)], unique=True)
    await db.payroll_inputs.create_index([("company_id", 1), ("status", 1), ("period", 1)])
    await db.employees.create_index("user_id", unique=True, partialFilterExpression={"user_id": {"$type": "string"}})
