"""MKT-05 / MKT-06: Bloom usage credits and the lifetime licence.

`bloom_credit_ledger` rows are {kind: used | reload, credits, product, campaign_id, event_id, at}. The balance is the
`bloom_credits` starting credits plus reloads minus use. The run-out date projects the last 90 days' daily burn.
When this month's use passes `warn_pct` of the monthly allowance (starting credits / months covered), or total use
passes `warn_pct` of everything available, marketing LEADs get one notification per calendar month
(`bloom_credit_warnings` `_id` = YYYY-MM, a unique insert, so concurrent events cannot send it twice)."""

from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from app import rules
from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify

DAYS_PER_MONTH = 30.44


def month_start(t=None):
    t = t or now()
    return t.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def _sum(match: dict) -> int:
    rows = await db.bloom_credit_ledger.aggregate([{"$match": match},
                                                   {"$group": {"_id": None, "n": {"$sum": "$credits"}}}]).to_list(1)
    return int(rows[0]["n"]) if rows else 0


async def lead_roles() -> list[str]:
    """Roles holding marketing LEAD (approve) explicitly."""
    out = []
    async for r in db.roles.find({}, {"permissions": 1}):
        acts = (r.get("permissions") or {}).get("marketing") or []
        if "approve" in acts or "*" in acts:
            out.append(r["_id"])
    return out


async def summary() -> dict:
    cfg = await rules.get("bloom_credits", {}) or {}
    rule_doc = await db.rules.find_one({"_id": "bloom_credits"}, {"placeholder": 1})
    t = now()
    starting = int(cfg.get("starting_credits") or 0)
    months = max(int(cfg.get("months_covered") or 1), 1)
    reloads = await _sum({"kind": "reload"})
    used = await _sum({"kind": "used"})
    used_month = await _sum({"kind": "used", "at": {"$gte": month_start(t)}})
    first = await db.bloom_credit_ledger.find_one({}, {"at": 1}, sort=[("at", 1)])
    start = first["at"] if first else t
    window_start = max(start, t - timedelta(days=90))
    window_days = max((t - window_start).total_seconds() / 86400, 1.0)
    daily = (await _sum({"kind": "used", "at": {"$gte": window_start}})) / window_days
    available = starting + reloads
    balance = available - used
    run_out = None if daily <= 0 else (t + timedelta(days=max(balance, 0) / daily)).date().isoformat()
    plan_end = (start + timedelta(days=months * DAYS_PER_MONTH)).date().isoformat()
    allowance = starting / months if months else 0
    warn_pct = int(cfg.get("warn_pct") or 80)
    month_pct = round(used_month / allowance * 100, 1) if allowance else 0
    total_pct = round(used / available * 100, 1) if available else 0
    warned = await db.bloom_credit_warnings.find_one({"_id": t.strftime("%Y-%m")})
    return {
        "starting_credits": starting, "reloaded_credits": reloads, "available_credits": available,
        "used_credits": used, "balance": balance, "used_this_month": used_month, "monthly_allowance": round(allowance),
        "month_pct": month_pct, "total_pct": total_pct, "warn_pct": warn_pct,
        "warning": month_pct >= warn_pct or total_pct >= warn_pct, "warned_this_month": bool(warned),
        "avg_daily": round(daily, 1), "avg_monthly": round(daily * DAYS_PER_MONTH),
        "projected_run_out": run_out, "months_covered": months, "plan_start": start.date().isoformat(),
        "plan_end": plan_end, "on_track": run_out is None or run_out >= plan_end,
        "reload_pack_credits": int(cfg.get("reload_pack_credits") or 0),
        "reload_price_minor": int(cfg.get("reload_price_minor") or 0), "currency": cfg.get("currency") or "PHP",
        "lifetime_license": bool(cfg.get("lifetime_license", True)), "license_note": cfg.get("license_note") or "",
        "placeholder": bool((rule_doc or {}).get("placeholder")),
        "by_product": {r["_id"] or "other": r["n"] for r in await db.bloom_credit_ledger.aggregate([
            {"$match": {"kind": "used", "at": {"$gte": month_start(t)}}},
            {"$group": {"_id": "$product", "n": {"$sum": "$credits"}}}]).to_list(10)},
    }


async def check_warning() -> bool:
    """Notify marketing LEADs once per month when use crosses warn_pct. Returns True if it fired now."""
    s = await summary()
    if not s["warning"]:
        return False
    key = now().strftime("%Y-%m")
    try:
        await db.bloom_credit_warnings.insert_one({"_id": key, "at": now(), "month_pct": s["month_pct"],
                                                   "total_pct": s["total_pct"], "balance": s["balance"]})
    except DuplicateKeyError:
        return False
    body = (f"{s['used_this_month']:,} credits used this month ({s['month_pct']}% of the monthly allowance), "
            f"{s['balance']:,} left. Projected run-out: {s['projected_run_out'] or 'not projected'}. "
            f"A reload pack is {s['reload_pack_credits']:,} credits.")
    await notify(title="Bloom credits running high", body=body, tier="standard", roles=await lead_roles(),
                 link="/marketing/credits", entity="bloom_credits", entity_id=key)
    await audit.log(None, "marketing.credit_warning", "bloom_credits", key, meta={"month_pct": s["month_pct"],
                                                                                "total_pct": s["total_pct"]})
    return True


async def record(kind: str, credits: int, *, product: str | None = None, campaign_id: str | None = None,
                 event_id: str | None = None, at=None, seed: str | None = None) -> dict:
    doc = {"_id": new_id("bcl"), "kind": kind, "credits": int(credits), "product": product, "campaign_id": campaign_id,
           "event_id": event_id, "at": at or now(), **({"seed": seed} if seed else {})}
    await db.bloom_credit_ledger.insert_one(doc)
    if seed:
        return {"ledger_id": doc["_id"]}
    return {"ledger_id": doc["_id"], "warned": await check_warning()}
