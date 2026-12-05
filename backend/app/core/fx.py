"""Multi-currency conversion at BSP daily reference rates (PLT-05).

Rates are stored per banking day as PHP per unit. Conversions use the latest rate on or
before the requested date and always report which rate date was used.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.core.money import BASE_CURRENCY, CURRENCIES, check
from app.integrations.fx import get_source


async def store_rates(on: date, rates: dict[str, Decimal], source: str) -> int:
    for cur, rate in rates.items():
        await db.fx_rates.update_one(
            {"_id": f"{on.isoformat()}:{cur}"},
            {"$set": {"date": on.isoformat(), "currency": cur, "php_per_unit": str(rate), "source": source, "fetched_at": now()}},
            upsert=True,
        )
    return len(rates)


async def refresh(on: date | None = None, days_back: int = 0) -> dict:
    """Pull rates for `on` (default today) and the `days_back` days before it."""
    src = get_source()
    on = on or local_today()
    stored = 0
    for i in range(days_back + 1):
        d = on - timedelta(days=i)
        stored += await store_rates(d, await src.fetch(d), src.name)
    return {"source": src.name, "stored": stored, "through": on.isoformat()}


async def rate_on(currency: str, on: date) -> tuple[Decimal, str]:
    if check(currency) == BASE_CURRENCY:
        return Decimal(1), on.isoformat()
    doc = await db.fx_rates.find_one({"currency": currency, "date": {"$lte": on.isoformat()}}, sort=[("date", -1)])
    if not doc:
        raise LookupError(f"No {currency} rate on or before {on}")
    return Decimal(doc["php_per_unit"]), doc["date"]


async def convert(amount_minor: int, from_cur: str, to_cur: str, on: date | None = None) -> dict:
    on = on or local_today()
    if from_cur == to_cur:
        return {"amount_minor": amount_minor, "currency": to_cur, "rate": "1", "rate_date": on.isoformat()}
    r_from, d_from = await rate_on(from_cur, on)
    r_to, d_to = await rate_on(to_cur, on)
    rate = r_from / r_to
    major = Decimal(amount_minor) / (10 ** CURRENCIES[from_cur]) * rate
    minor = int((major * (10 ** CURRENCIES[to_cur])).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
    return {
        "amount_minor": minor, "currency": to_cur, "rate": str(rate.quantize(Decimal("0.00000001"))),
        "rate_date": min(d_from, d_to),
    }
