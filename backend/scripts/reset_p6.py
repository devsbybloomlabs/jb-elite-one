"""Dev only: wipe P6 data (service tickets, work orders, reports, contracts, PM schedules) so the P6 seed runs again on
the next backend start.

    cd backend && .venv/bin/python -m scripts.reset_p6

Removes every `seed: "p6"` row, the P6 collections, tickets P6 created (any source other than teams/history), the PM
parts quotations (releasing their stock reservations) and the P6 approvals. Teams tickets (P2) and history tickets
(P5) stay; their P6 fields (SLA, work orders, reports) are cleared."""

import asyncio

from app.core.db import db
from app.modules.inventory import stock

P6 = ["work_orders", "service_reports", "service_contracts", "pm_schedules", "engineer_positions"]
P6_FIELDS = ["sla", "work_order_ids", "report_ids", "first_time_fix", "needs_follow_up", "resolution", "ai",
             "machine", "contract_id", "started_at"]


async def main():
    for c in P6:
        r = await db[c].delete_many({})
        print(f"{c}: {r.deleted_count}")
    r = await db.tickets.delete_many({"$or": [{"seed": "p6"}, {"source": {"$nin": ["teams", "history"]}}]})
    print(f"tickets (P6): {r.deleted_count}")
    r = await db.tickets.update_many({}, {"$unset": {f: "" for f in P6_FIELDS}})
    print(f"tickets (P6 fields cleared): {r.modified_count}")
    qids = [q["_id"] async for q in db.quotations.find({"source.type": "pm"}, {"_id": 1})]
    for qid in qids:
        await stock.release(qid, by={"id": "system", "name": "reset_p6"}, reason="reset_p6")
    r = await db.quotations.delete_many({"_id": {"$in": qids}})
    print(f"quotations (PM parts): {r.deleted_count}")
    r = await db.approvals.delete_many({"doc_type": {"$in": ["pm_parts_quote"]}})
    print(f"approvals (pm_parts_quote): {r.deleted_count}")
    r = await db.ai_reviews.delete_many({"action": {"$in": ["ticket_triage", "false_urgency", "technical_query"]}}) \
        if "ai_reviews" in await db.list_collection_names() else None
    if r:
        print(f"ai_reviews (service actions): {r.deleted_count}")
    print("done; restart the backend to reseed P6")


if __name__ == "__main__":
    asyncio.run(main())
