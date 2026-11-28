"""Human-readable document numbers, e.g. QT-PH-2026-0001, from an atomic counter per prefix/company/year."""

from pymongo import ReturnDocument

from app.core.db import db
from app.core.ids import now


async def next_number(prefix: str, company_id: str | None = None) -> str:
    year = now().year
    country = (company_id or "JBE-XX").split("-")[-1]
    key = f"{prefix}-{country}-{year}"
    doc = await db.counters.find_one_and_update({"_id": key}, {"$inc": {"n": 1}}, upsert=True,
                                                return_document=ReturnDocument.AFTER)
    return f"{key}-{doc['n']:04d}"
