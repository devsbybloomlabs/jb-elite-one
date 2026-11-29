"""/api/expenses (P5): receipts and claims, approvals view, cash advances, petty cash and liquidation."""

from fastapi import APIRouter

from app.core import jobs
from app.core.db import db
from app.core.export import Dataset, register
from app.modules.expenses import advances, claims

router = APIRouter()
for r in (claims.router, advances.router):
    router.include_router(r)


async def _liquidation_job() -> dict:
    return await advances.sweep()


jobs.register("expense_liquidation", _liquidation_job, hour=6, minute=15,
              description="Cash advance liquidation reminders, overdue marking and payroll deductions (EXP-07)")

# Exported under Finance: company-wide lists are Finance's, while staff only see their own claims.
register(Dataset("expense_claims", "Expense claims", "expense_claims", "finance", [
    ("number", "Claim"), ("date", "Receipt date"), ("employee.name", "Employee"), ("department", "Department"),
    ("company_id", "Company"), ("merchant", "Merchant"), ("category", "Category"), ("original.amount_minor", "Original amount", "money"),
    ("original.currency", "Original currency"), ("amount_minor", "Amount", "money"), ("currency", "Currency"),
    ("settle_via", "Paid via"), ("ai.status", "AI check"), ("budget.over", "Over budget"), ("status", "Status"),
    ("approved_on", "Approved on")], scoped=True, sort=[("created_at", -1)], base_filter={"status": {"$ne": "cancelled"}}))
register(Dataset("cash_advances", "Cash advances", "cash_advances", "finance", [
    ("number", "Advance"), ("employee.name", "Employee"), ("department", "Department"), ("company_id", "Company"),
    ("purpose", "Purpose"), ("amount_minor", "Amount", "money"), ("currency", "Currency"), ("status", "Status"),
    ("released_on", "Released"), ("due_on", "Due"), ("cutoff_on", "Cutoff"), ("totals.spent_minor", "Liquidated", "money"),
    ("totals.returned_minor", "Returned", "money"), ("totals.outstanding_minor", "Outstanding", "money")],
    scoped=True, sort=[("created_at", -1)]))


async def ensure_indexes():
    await db.expense_claims.create_index([("employee.id", 1), ("created_at", -1)])
    await db.expense_claims.create_index([("company_id", 1), ("status", 1), ("date", 1)])
    await db.expense_claims.create_index("receipt.hash", sparse=True)
    await db.expense_claims.create_index("advance_id", sparse=True)
    await db.cash_advances.create_index([("employee.id", 1), ("status", 1)])
    await db.cash_advances.create_index([("status", 1), ("cutoff_on", 1)])
    await db.expense_receipts.create_index("hash")
    await db.petty_cash_funds.create_index([("company_id", 1), ("active", 1)])
