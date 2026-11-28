from app.core.ids import now
from app.core.org import COMPANIES


async def seed_companies(db):
    if await db.companies.count_documents({}):
        return
    await db.companies.insert_many([
        {"_id": cid, "name": name, "country": country, "currency": cur, "active": True, "placeholder": True,
         "created_at": now()}
        for cid, name, country, cur in COMPANIES
    ])
