"""Calls to the model go through here: usage is recorded per call (AI-10) and failures are counted and
alerted (TMS-12). A failed call returns None so the caller can route the work to a person instead."""

import logging
from datetime import timedelta

from app.ai.provider import ProviderError, get_provider
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify

log = logging.getLogger(__name__)
FAILURE_ALERT_COUNT = 3  # failures in FAILURE_WINDOW before admins are alerted
FAILURE_WINDOW = timedelta(minutes=15)


async def _record(task: str, res: dict | None, *, company_id: str | None, ref: str | None, error: str | None = None):
    p = get_provider()
    usage = (res or {}).get("usage") or {}
    await db.ai_usage.insert_one({
        "_id": new_id("aiu"), "task": task, "provider": p.name, "model": (res or {}).get("model", getattr(p, "model", None)),
        "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
        "ok": error is None, "error": error, "company_id": company_id, "ref": ref, "at": now(),
    })


async def record_failure(source: str, error: str, context: dict | None = None):
    """Processing or sign-in failure (model, Graph, webhook). Alerts super admins when they pile up."""
    await db.ai_failures.insert_one({"_id": new_id("aif"), "source": source, "error": error, "context": context or {},
                                     "at": now()})
    recent = await db.ai_failures.count_documents({"source": source, "at": {"$gte": now() - FAILURE_WINDOW}})
    if recent == FAILURE_ALERT_COUNT:
        await notify(title=f"Repeated failures: {source}", body=f"{recent} failures in 15 minutes. Last: {error}",
                     tier="urgent", roles=["super_admin"], link="/admin/ai", entity="ai_failure")


async def structured(task: str, system: str, prompt: str, schema: dict, *, fast: bool = False,
                     company_id: str | None = None, ref: str | None = None,
                     images: list[dict] | None = None) -> dict | None:
    """images: optional [{"media_type", "data" (bytes)}] the model should look at (e.g. a receipt photo or PDF)."""
    try:
        extra = {"images": images} if images else {}
        res = await get_provider().structured(task, system, prompt, schema, fast=fast, **extra)
    except ProviderError as e:
        await _record(task, None, company_id=company_id, ref=ref, error=str(e))
        await record_failure("model", str(e), {"task": task, "ref": ref})
        return None
    await _record(task, res, company_id=company_id, ref=ref)
    return res["data"]


async def complete(task: str, system: str, prompt: str, *, fast: bool = False, company_id: str | None = None,
                   ref: str | None = None) -> str | None:
    try:
        res = await get_provider().complete(system, prompt, fast=fast)
    except ProviderError as e:
        await _record(task, None, company_id=company_id, ref=ref, error=str(e))
        await record_failure("model", str(e), {"task": task, "ref": ref})
        return None
    await _record(task, res, company_id=company_id, ref=ref)
    return res["text"]


async def tool_call(task: str, system: str, messages: list[dict], tools: list[dict], *,
                    company_id: str | None = None, ref: str | None = None) -> dict | None:
    try:
        res = await get_provider().tool_call(task, system, messages, tools)
    except ProviderError as e:
        await _record(task, None, company_id=company_id, ref=ref, error=str(e))
        await record_failure("model", str(e), {"task": task, "ref": ref})
        return None
    await _record(task, res, company_id=company_id, ref=ref)
    return res


async def usage_summary(days: int = 30) -> dict:
    since = now() - timedelta(days=days)
    rows = [r async for r in db.ai_usage.aggregate([
        {"$match": {"at": {"$gte": since}}},
        {"$group": {"_id": {"task": "$task", "model": "$model"}, "calls": {"$sum": 1},
                    "failed": {"$sum": {"$cond": ["$ok", 0, 1]}},
                    "input_tokens": {"$sum": "$input_tokens"}, "output_tokens": {"$sum": "$output_tokens"}}},
        {"$sort": {"calls": -1}},
    ])]
    p = get_provider()
    return {"provider": p.name, "days": days,
            "rows": [{"task": r["_id"]["task"], "model": r["_id"]["model"], **{k: v for k, v in r.items() if k != "_id"}}
                     for r in rows]}
