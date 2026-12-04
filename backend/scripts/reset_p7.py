"""Dev only: wipe P7 data (forecast snapshots, supplier flags, machine logs, competitor and market data, digests,
briefs) so the P7 seed runs again on the next backend start.

    cd backend && .venv/bin/python -m scripts.reset_p7

Removes the P7 collections, every `seed: "p7"` row in shared collections (e.g. seeded closed opportunities) and the
`seed_runs` markers."""

import asyncio

from app.core.db import db

P7 = ["forecast_snapshots", "supplier_flags", "machine_logs", "machine_uploads", "competitors", "competitor_equipment",
      "installed_base_events", "product_specs", "market_signals", "market_briefs", "digests", "machine_health", "cross_sell_claims", "competitor_extractions", "forecast_task_claims"]
SHARED = ["opportunities", "sales_orders", "purchase_orders", "tasks", "tickets", "shipments", "service_reports"]


async def main():
    for c in P7:
        r = await db[c].delete_many({})
        print(f"{c}: {r.deleted_count}")
    for c in SHARED:
        r = await db[c].delete_many({"seed": "p7"})
        if r.deleted_count:
            print(f"{c} (seed p7): {r.deleted_count}")
    from app.core.files import bucket
    n = 0
    async for f in db["files.files"].find({"metadata.entity": "machine_upload"}, {"_id": 1}):
        await bucket.delete(f["_id"])
        n += 1
    print(f"machine upload files: {n}")
    await db.seed_runs.delete_many({"_id": {"$regex": "^p7"}})
    print("P7 marker cleared; restart the backend to reseed.")


if __name__ == "__main__":
    asyncio.run(main())
