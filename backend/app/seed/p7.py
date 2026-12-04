"""P7 seed orchestrator. Each slice runs until it reports it seeded (returns True), then its marker
`seed_runs {_id: "p7_<slice>"}` stops it running again. `scripts/reset_p7.py` removes the markers and the P7 rows.
Order: forecast history first, then machine logs, then competitor/market data."""

from app.core.ids import now
from app.seed import p7_forecast, p7_intel, p7_machines

SLICES = (("p7_forecast", p7_forecast), ("p7_machines", p7_machines), ("p7_intel", p7_intel))


async def seed_p7(db):
    for key, mod in SLICES:
        if await db.seed_runs.find_one({"_id": key}):
            continue
        if await mod.seed(db):
            await db.seed_runs.update_one({"_id": key}, {"$set": {"at": now()}}, upsert=True)
