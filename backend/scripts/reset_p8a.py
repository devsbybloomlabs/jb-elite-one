"""Dev only: wipe P8a data (portal users, requests and invites, approved domains, marketing leads and Bloom events)
so the P8a seed runs again on the next backend start.

    cd backend && .venv/bin/python -m scripts.reset_p8a
"""

import asyncio

from app.core.db import db

P8A = ["portal_requests", "portal_invites", "marketing_leads", "bloom_events", "bloom_campaigns", "bloom_credit_usage"]
SHARED = ["opportunities", "customers", "contacts", "tickets", "activities"]


async def main():
    for c in P8A:
        r = await db[c].delete_many({})
        print(f"{c}: {r.deleted_count}")
    r = await db.users.delete_many({"kind": "customer"})
    print(f"portal users: {r.deleted_count}")
    r = await db.customers.update_many({"portal_domains": {"$exists": True}}, {"$unset": {"portal_domains": ""}})
    print(f"customers with portal domains: {r.modified_count}")
    for c in SHARED:
        r = await db[c].delete_many({"seed": "p8a"})
        if r.deleted_count:
            print(f"{c} (seed p8a): {r.deleted_count}")
    await db.seed_runs.delete_many({"_id": {"$regex": "^p8a"}})
    print("P8a markers cleared; restart the backend to reseed.")


if __name__ == "__main__":
    asyncio.run(main())
