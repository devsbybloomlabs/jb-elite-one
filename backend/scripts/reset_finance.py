"""Dev only: wipe P4 finance data so the finance seed runs again on the next backend start.

    cd backend && .venv/bin/python -m scripts.reset_finance

Leaves sales, purchasing and logistics records alone (it only removes the finance links on them)."""

import asyncio

from app.core.db import db

FINANCE = ["journal_entries", "journal_requests", "accounts", "invoices", "receipts", "ap_payments", "bank_accounts",
           "bank_statements", "bank_lines", "budgets", "finance_insights", "finance_hook_failures", "periods"]


async def main():
    for c in FINANCE:
        r = await db[c].delete_many({})
        print(f"{c}: {r.deleted_count}")
    hist = [d["_id"] async for d in db.supplier_invoices.find({"history": True}, {"_id": 1})]
    await db.purchase_orders.update_many({}, {"$pull": {"invoice_ids": {"$in": hist}}})
    await db.supplier_invoices.delete_many({"history": True})
    await db.supplier_invoices.update_many({}, {"$unset": {"ap": ""}})
    await db.sales_orders.update_many({}, {"$unset": {"billing": ""}})
    await db.payments.update_many({}, {"$unset": {"finance_status": "", "receipt_id": "", "applied_invoice": ""}})
    print("done; restart the backend to reseed P4")


if __name__ == "__main__":
    asyncio.run(main())
