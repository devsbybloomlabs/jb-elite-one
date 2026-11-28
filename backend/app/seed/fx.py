from datetime import date

from app.core import fx


async def seed_fx(db):
    if await db.fx_rates.count_documents({}):
        return
    await fx.refresh(date.today(), days_back=400)
