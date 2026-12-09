"""Recompute place labels on stored locations: attendance clock-ins and feed posts whose geo has no `place` yet (the old
"Near <office>, N km" style) or whose address lookup is still pending.

    cd backend && .venv/bin/python -m scripts.backfill_places [--limit 500] [--dry-run]

Safe to rerun. Reverse geocoding is cached by place and Nominatim is held to one request a second by the adapter, so a
large backfill is slow on purpose. Rows are never deleted; only the place keys inside the geo object change."""

import argparse
import asyncio

from app.core.db import db
from app.integrations import geocode
from app.modules.geo import place as places

PATHS = {"attendance": ["clock_geo", "clock_in_geo", "clock_out_geo"], "activity": ["geo"]}


async def _user_for(coll: str, doc: dict) -> dict:
    uid = (doc.get("actor") or {}).get("id") if coll == "activity" else None
    if coll == "attendance":
        emp = await db.employees.find_one({"_id": doc.get("employee_id")}, {"user_id": 1})
        uid = (emp or {}).get("user_id")
    u = await db.users.find_one({"_id": uid}, {"role_ids": 1, "company_ids": 1}) if uid else None
    return u or {"role_ids": []}


async def _company(coll: str, doc: dict, user: dict) -> str | None:
    c = doc.get("company_id")
    if c is None and coll == "attendance":
        emp = await db.employees.find_one({"_id": doc.get("employee_id")}, {"company_id": 1})
        c = (emp or {}).get("company_id")
    return c


async def run(limit: int, dry: bool) -> dict:
    stats = {"rows": 0, "labelled": 0, "coords": 0}
    for coll, paths in PATHS.items():
        q = {"$or": [{f"{p}.lat": {"$ne": None}, f"{p}.place": {"$exists": False}} for p in paths]
                    + [{f"{p}.place_pending": True} for p in paths]}
        async for doc in db[coll].find(q).limit(limit):
            user = await _user_for(coll, doc)
            company = await _company(coll, doc, user)
            sets = {}
            for p in paths:
                geo = doc.get(p)
                if not geo or geo.get("lat") is None or (geo.get("place") and not geo.get("place_pending")):
                    continue
                fields = await places.resolve(user, company, geo["lat"], geo["lng"], geo.get("accuracy_m"), timeout=10)
                fields.setdefault("place_pending", False)
                for k in places.PLACE_KEYS:  # drop the old "Near office, N km" keys, then write the new ones
                    sets[f"{p}.{k}"] = fields.get(k)
                stats["coords" if fields["place_kind"] == "coords" else "labelled"] += 1
            stats["rows"] += 1
            if sets and not dry:
                await db[coll].update_one({"_id": doc["_id"]}, {"$set": sets})
    return stats


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=500, help="rows per collection")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    print(f"provider={geocode.provider()}", await run(a.limit, a.dry_run))


if __name__ == "__main__":
    asyncio.run(main())
