"""Mock bank feed: one charge line and the customer receipts already in the books but not yet reconciled,
so a sync shows both an auto-match and an item to handle."""


from app.core.dates import local_today
from app.core.db import db


class MockBank:
    name = "mock"

    async def fetch(self, account: dict, since: str) -> list[dict]:
        rows = []
        async for r in db.receipts.find({"company_id": account["company_id"], "currency": account["currency"],
                                         "reconciled": False, "date": {"$gte": since}}).limit(20):
            rows.append({"date": r["date"], "description": f"INWARD REMITTANCE {r['customer_name'][:40]}",
                         "reference": r.get("reference") or r["invoice_number"], "amount_minor": r["amount_minor"],
                         "balance_minor": None})
        rows.append({"date": local_today().isoformat(), "description": "SERVICE CHARGE", "reference": f"SC{local_today():%Y%m%d}",
                     "amount_minor": -15_000 if account["currency"] in ("PHP", "THB") else -2_500, "balance_minor": None})
        return rows
