"""Dev only: wipe the P11 activity feed (posts and comments) so the backfill runs again on the next backend start.

    cd backend && .venv/bin/python -m scripts.reset_p11
"""

import asyncio

from app.core.db import db


async def main():
    for c in ("activity", "activity_comments"):
        r = await db[c].delete_many({})
        print(f"{c}: {r.deleted_count}")
    await db.seed_runs.delete_one({"_id": "p11_activity"})
    print("seed marker removed; restart the backend to backfill")


if __name__ == "__main__":
    asyncio.run(main())
