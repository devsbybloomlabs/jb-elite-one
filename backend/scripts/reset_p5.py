"""Dev only: wipe P5 data (HR/payroll, expenses, KPI and commissions) so the P5 seed runs again on the next backend start.

    cd backend && .venv/bin/python -m scripts.reset_p5

Removes the seeded employees ("p5") and everything HR, expenses and KPI create, the P5 approvals and the journal
entries P5 posted. Leaves P0-P4 data alone. Employees created by tests or imports (no seed mark) stay."""

import asyncio

from app.core.db import db

HR = ["attendance", "leave_requests", "overtime_requests", "payroll_runs", "payslips", "employee_skills", "trainings",
      "certifications", "requisitions", "candidates", "onboarding", "company_assets", "admin_requests", "legacy_payroll",
      "departments"]
SHARED = ["payroll_inputs"]
EXPENSES = ["expense_claims", "expense_receipts", "cash_advances", "petty_cash_funds"]
KPI = ["commission_runs", "commission_lines", "commission_deals"]
P5_SOURCES = ["expense_claim", "cash_advance", "petty_cash_fund", "commission_run", "payroll_run"]
P5_APPROVALS = ["expense", "cash_advance", "leave", "overtime", "payroll", "commission", "admin_request"]


async def main():
    names = await db.list_collection_names()
    extra = [n for n in names if n.startswith(("petty_cash", "kpi_")) and n not in EXPENSES + KPI]
    for c in HR + SHARED + EXPENSES + KPI + extra:
        r = await db[c].delete_many({})
        print(f"{c}: {r.deleted_count}")
    r = await db.employees.delete_many({"seed": "p5"})
    print(f"employees (seed p5): {r.deleted_count}")
    r = await db.journal_entries.delete_many({"source.type": {"$in": P5_SOURCES}})
    print(f"journal_entries (P5 sources): {r.deleted_count}")
    r = await db.approvals.delete_many({"doc_type": {"$in": P5_APPROVALS}})
    print(f"approvals (P5 doc types): {r.deleted_count}")
    await db.finance_hook_failures.delete_many({"kind": {"$in": ["expense", "advance", "advance_return", "petty_cash",
                                                                 "commission", "payroll", "payroll_paid"]}})
    print("done; restart the backend to reseed P5")


if __name__ == "__main__":
    asyncio.run(main())
