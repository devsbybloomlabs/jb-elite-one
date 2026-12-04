"""P8a seed orchestrator. Each slice runs until it reports it seeded (returns True), then its marker
`seed_runs {_id: "p8a_<slice>"}` stops it running again. `scripts/reset_p8a.py` removes the markers and the P8a rows."""

from app.core.ids import now
from app.seed import p8a_marketing, p8a_portal

SLICES = (("p8a_portal", p8a_portal), ("p8a_marketing", p8a_marketing))


async def seed_p8a(db):
    for key, mod in SLICES:
        if await db.seed_runs.find_one({"_id": key}):
            continue
        if await mod.seed(db):
            await db.seed_runs.update_one({"_id": key}, {"$set": {"at": now()}}, upsert=True)
