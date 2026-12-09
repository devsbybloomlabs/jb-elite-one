"""P21 C: probation and contract end dates for People Hub's Overview. Probationary employees with no end date get hire
date + the `hr_probation_months` rule (PLACEHOLDER); two synthetic P5 people become fixed-term contracts ending within
the month, so the "Contracts and probations ending" card has something to show. Rows are only filled when empty, and
the marker `seed_runs {_id: "p21_hr_dates"}` stops it after the first full pass."""

from datetime import timedelta

from app.core.dates import local_today
from app.core.ids import now

CONTRACTS = {"maria@jbelite.demo": 12, "prasert@jbelite.demo": 26}  # days until the contract ends


async def seed(db):
    if await db.seed_runs.find_one({"_id": "p21_hr_dates"}):
        return
    if not await db.employees.find_one({"seed": "p5"}, {"_id": 1}):
        return  # P5 people are not seeded yet: try again next start
    from app.modules.hr.employees import default_probation_end
    async for e in db.employees.find({"employment_type": "probationary", "probation_end": None, "hire_date": {"$ne": None}}):
        end = await default_probation_end(e["hire_date"])
        await db.employees.update_one({"_id": e["_id"]}, {"$set": {"probation_end": end, "probation_end_default": True}})
    today = local_today()
    for email, days in CONTRACTS.items():
        await db.employees.update_one({"email": email, "seed": "p5", "contract_end": None}, {"$set": {
            "employment_type": "contractual", "contract_end": (today + timedelta(days=days)).isoformat(), "updated_at": now()}})
    await db.seed_runs.update_one({"_id": "p21_hr_dates"}, {"$set": {"at": now()}}, upsert=True)
