"""Small helpers shared by the business modules (P1+)."""

import re
from datetime import date, datetime

from fastapi import HTTPException

from app.core.dates import local_today
from app.core.db import db
from app.core import fx
from app.core.rbac import scope_filter


def out(doc: dict | None) -> dict | None:
    if doc is None:
        return None
    d = dict(doc)
    d["id"] = d.pop("_id")
    return d


def search(q: str | None, *fields: str) -> dict:
    if not q:
        return {}
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    return {"$or": [{f: rx} for f in fields]}


async def get_scoped(collection: str, doc_id: str, user: dict, label: str = "Record") -> dict:
    doc = await db[collection].find_one({"_id": doc_id, **scope_filter(user)})
    if not doc:
        raise HTTPException(404, f"{label} not found")
    return doc


async def page(collection: str, q: dict, sort: list[tuple], limit: int = 200, skip: int = 0) -> dict:
    total = await db[collection].count_documents(q)
    items = [out(d) async for d in db[collection].find(q).sort(sort).skip(skip).limit(limit)]
    return {"items": items, "total": total}


# Acts for the AI in module functions that expect a user (audit actor type "ai"; sees every company).
AI_USER = {"_id": "ai-gateway", "name": "JB Elite AI", "kind": "ai", "role_ids": [], "company_ids": ["*"]}


def actor(user: dict) -> dict:
    return {"id": user["_id"], "name": user.get("name")}


def as_date(v: date | datetime | str | None) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return str(v)[:10]


def ensure_company(user: dict, company_id: str):
    companies = user.get("company_ids") or []
    if "*" not in companies and company_id not in companies:
        raise HTTPException(403, f"You don't have access to {company_id}")


def narrow_company(user: dict, f: dict, company_id: str | None) -> dict:
    """A list's optional ?company_id= (P21 D: Command Deck tiles carry it when one company is in view)."""
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    return f


class PhpConverter:
    """Converts minor units to PHP minor units at today's BSP rate, one rate lookup per currency."""

    def __init__(self):
        self.rates: dict[str, float | None] = {"PHP": 1.0}

    async def __call__(self, minor: int | None, currency: str | None) -> int:
        cur = currency or "PHP"
        if cur not in self.rates:
            try:
                self.rates[cur] = (await fx.convert(10 ** 8, cur, "PHP", local_today()))["amount_minor"] / 10 ** 8
            except (LookupError, KeyError, ValueError):
                self.rates[cur] = None
        rate = self.rates[cur]
        return int(round((minor or 0) * rate)) if rate is not None else 0


def pct(a, b) -> float | None:
    """a as a percentage of b, one decimal; None when b is 0 (no basis, not 0%)."""
    return round(100 * a / b, 1) if b else None


CURRENCY_OF = {"JBE-PH": "PHP", "JBE-TH": "THB", "JBE-SG": "SGD", "JBE-US": "USD"}  # fallback before setup


async def company_currency(company_id: str, *, required: bool = False) -> str:
    """The company's functional currency. `required` refuses an unknown company (404) instead of falling back."""
    co = await db.companies.find_one({"_id": company_id}, {"currency": 1})
    if not co and required:
        raise HTTPException(404, "Company not found")
    return (co or {}).get("currency") or CURRENCY_OF.get(company_id, "PHP")
