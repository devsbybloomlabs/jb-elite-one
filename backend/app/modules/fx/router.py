from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core import fx, jobs
from app.core.db import db
from app.core.money import CURRENCIES
from app.core.rbac import require
from app.modules.auth.deps import current_user
from app.modules.common import out


async def fx_job():
    return await fx.refresh(days_back=3)  # re-pull a few days in case a bulletin was late


jobs.register("fx_rates", fx_job, description="Pull BSP daily reference rates", hour="9,18", minute=15)

router = APIRouter(prefix="/fx", tags=["fx"])


@router.get("/currencies")
async def currencies(user: dict = Depends(current_user)):
    return {"currencies": list(CURRENCIES), "base": "PHP"}


@router.get("/rates")
async def rates(user: dict = Depends(current_user), currency: str | None = None,
                since: date | None = None, limit: int = Query(60, le=1000)):
    q: dict = {}
    if currency:
        q["currency"] = currency
    if since:
        q["date"] = {"$gte": since.isoformat()}
    items = [out(r) async for r in db.fx_rates.find(q).sort([("date", -1), ("currency", 1)]).limit(limit)]
    return {"items": items}


@router.get("/convert")
async def convert(amount_minor: int, from_currency: str = Query(alias="from"), to_currency: str = Query(alias="to"),
                  on: date | None = None, user: dict = Depends(current_user)):
    try:
        return await fx.convert(amount_minor, from_currency, to_currency, on)
    except (LookupError, ValueError, KeyError) as e:
        raise HTTPException(400, str(e))


@router.post("/refresh")
async def refresh(user: dict = Depends(require("admin", "edit"))):
    return await jobs.run_job("fx_rates", triggered_by=user["_id"])
