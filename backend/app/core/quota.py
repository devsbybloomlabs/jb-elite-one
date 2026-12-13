"""Per-person quotas for routes that call a model, a geocoder or hold a long connection (P28, SEC4-5).

A fixed-window counter in Mongo (`quotas`, shared by every worker, expired by a TTL index). `limit(name, n)` is a
FastAPI dependency; `hit(user, name, n)` is the same check for a route that only sometimes needs it. Model quotas are
skipped while the provider is the offline mock (no money, no network). The whole company also has a daily model-call
ceiling (`AI_DAILY_CEILING`, default 3000) so a leaked account cannot run the bill up even across many people."""

import os
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException

from app.core.auth import current_user
from app.core.db import db

DEFAULT_DAILY_CEILING = 3000


def _bucket(window_s: int) -> tuple[int, datetime]:
    t = int(datetime.now(timezone.utc).timestamp())
    start = t - t % window_s
    return start, datetime.fromtimestamp(start + window_s + 60, timezone.utc).replace(tzinfo=None)


async def _count(key: str, window_s: int) -> int:
    start, expires = _bucket(window_s)
    doc = await db.quotas.find_one_and_update({"_id": f"{key}:{start}"}, {"$inc": {"n": 1}, "$setOnInsert": {"expires_at": expires}},
                                              upsert=True, return_document=True)
    return int(doc["n"])


def _mock() -> bool:
    try:
        from app.ai.provider import get_provider
        return get_provider().name == "mock"
    except Exception:
        return False


async def hit(user: dict, name: str, limit: int, window_s: int = 3600, *, model: bool = False):
    """Count one use of `name` by this person; 429 when they are over `limit` in the window."""
    if model and _mock():
        return
    if await _count(f"u:{name}:{user['_id']}", window_s) > limit:
        raise HTTPException(429, "You have used this a lot in the last hour. Please wait a while and try again.")
    if model:
        ceiling = int(os.environ.get("AI_DAILY_CEILING") or DEFAULT_DAILY_CEILING)
        if await _count("org:model", 86400) > ceiling:
            raise HTTPException(429, "The company's daily AI allowance is used up. It resets tomorrow; ask an admin to raise it.")


def limit(name: str, n: int, window_s: int = 3600, *, model: bool = False):
    async def dep(user: dict = Depends(current_user)) -> dict:
        await hit(user, name, n, window_s, model=model)
        return user
    return dep
