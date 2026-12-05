
from app.core import fx
from app.core.dates import local_today


async def seed_fx(db):
    if await db.fx_rates.count_documents({}):
        return
    await fx.refresh(local_today(), days_back=400)
