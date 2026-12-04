"""CEO-06: one daily summary of every sales after-meeting report (visit minutes) and every engineer after-work
report, built from the records themselves (no manual reports). The day is the company timezone's calendar day.

`GET /dashboard/digest?date=` builds it live for the caller's scope. Job `ceo_daily_digest` stores the
company-wide digest for today in `digests` (unique on `date`, so a second run the same day does nothing) and
notifies the CEO with a link."""

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError

from app.core import audit, jobs
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import can, require, scope_filter
from app.modules.common import AI_USER
from app.modules.dashboard.common import peso, source
from app.modules.hr.common import TZ, local_today

router = APIRouter(tags=["dashboard"])


def _utc_range(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=TZ)
    return start, start + timedelta(days=1)


def _visit_item(v: dict) -> dict:
    m = v.get("minutes") or {}
    made = v.get("created_items") or {}
    return {"id": v["_id"], "number": v.get("number"), "customer_name": v.get("customer_name"),
            "customer_code": v.get("customer_code"), "rep": (v.get("rep") or {}).get("name"), "company_id": v.get("company_id"),
            "purpose": v.get("purpose"), "summary": m.get("summary") or "", "decisions": (m.get("decisions") or [])[:3],
            "opportunities": len(m.get("opportunities") or []), "action_items": len(m.get("action_items") or []),
            "forecast_signals": len(m.get("forecast") or []), "status": v.get("minutes_status"),
            "created": {k: len(made.get(k) or []) for k in ("opportunity_ids", "task_ids", "forecast_signal_ids")},
            "link": f"/field/visits/{v['_id']}"}


async def visit_items(day: date, scope: dict) -> list[dict]:
    s, e = _utc_range(day)
    rng = {"$gte": s, "$lt": e}
    q = {**scope, "minutes": {"$ne": None},
         "$or": [{"minutes.confirmed_at": rng}, {"checkout_at": rng}, {"minutes.drafted_at": rng}]}
    return [_visit_item(v) async for v in db.visits.find(q, {"transcript": 0, "checkin": 0, "recording": 0}).sort("updated_at", -1)]


def _highlights(visits: list[dict], service: list[dict], signals_minor: int) -> list[str]:
    out = []
    if visits:
        opps = sum(v["opportunities"] for v in visits)
        conf = sum(v["status"] == "confirmed" for v in visits)
        out.append(f"{len(visits)} customer visits reported ({conf} with confirmed minutes), {opps} quotation requests raised.")
        if signals_minor:
            out.append(f"Visit forecast signals worth {peso(signals_minor)} logged.")
        dec = next((d for v in visits for d in v["decisions"]), None)
        if dec:
            out.append(f"Decision at {next(v['customer_name'] for v in visits if dec in v['decisions'])}: {dec}")
    else:
        out.append("No visit reports filed.")
    if service:
        fixed = sum(1 for r in service if r["fixed"])
        crit = [r for r in service if r.get("severity") == "critical"]
        out.append(f"{len(service)} engineer after-work reports: {fixed} fixed, {len(service) - fixed} need follow up.")
        if crit:
            out.append(f"Critical: {crit[0]['customer_name']} ({crit[0]['number']}).")
    else:
        out.append("No engineer after-work reports filed.")
    return out


async def build(day: date, user: dict) -> dict:
    scope = scope_filter(user)
    see_field = await can(user, "field", "view") or "ceo" in (user.get("role_ids") or []) or user is AI_USER
    see_service = await can(user, "service", "view") or "ceo" in (user.get("role_ids") or []) or user is AI_USER
    visits = await visit_items(day, scope) if see_field else []
    service = []
    if see_service:
        from app.modules.service import reports  # late import: service imports sales
        service = await reports.digest_items(day.isoformat(), scope)
        for r in service:
            r["engineer"] = r["engineer"].get("name") if isinstance(r.get("engineer"), dict) else r.get("engineer")
            r["link"] = source("service_report", r["id"], r["number"], work_order_id=r.get("work_order_id"),
                               ticket_id=r.get("ticket_id"))["link"]
    from app.modules.field.common import PhpConverter
    php, signals = PhpConverter(), 0
    s, e = _utc_range(day)
    async for sg in db.forecast_signals.find({**scope, "created_at": {"$gte": s, "$lt": e}}, {"value_minor": 1, "currency": 1}):
        signals += await php(sg.get("value_minor"), sg.get("currency"))
    sources = [source("visit", v["id"], f"{v['number']} {v['customer_name']}") for v in visits]
    sources += [{"type": "service_report", "id": r["id"], "label": f"{r['number']} {r['customer_name']}", "link": r["link"]}
                for r in service]
    return {"date": day.isoformat(), "visits": visits, "service": service,
            "highlights": _highlights(visits, service, signals), "sources": sources,
            "counts": {"visits": len(visits), "service": len(service), "forecast_signals_minor": signals}}


def _parse(d: str | None) -> date:
    if not d:
        return local_today()
    try:
        day = date.fromisoformat(d)
    except ValueError:
        raise HTTPException(400, "date must look like 2026-12-04")
    if not 2000 <= day.year <= 2100:
        raise HTTPException(400, "date must be between 2000 and 2100")
    return day


@router.get("/dashboard/digest")
async def digest(user: dict = Depends(require("dashboard")), date_: str | None = Query(None, alias="date")):
    day = _parse(date_)
    res = await build(day, user)
    stored = await db.digests.find_one({"date": day.isoformat()}, {"_id": 1, "at": 1})
    return {**res, "stored": bool(stored), "stored_at": stored.get("at") if stored else None}


async def daily() -> dict:
    """Job: store today's company-wide digest and tell the CEO. Idempotent per day (unique `date`)."""
    day = local_today()
    if await db.digests.find_one({"date": day.isoformat()}, {"_id": 1}):
        return {"date": day.isoformat(), "status": "exists"}
    res = await build(day, AI_USER)
    doc = {"_id": new_id("dig"), **res, "at": now()}
    try:
        await db.digests.insert_one(doc)
    except DuplicateKeyError:
        return {"date": day.isoformat(), "status": "exists"}
    n = await notify(title=f"Daily digest for {day.isoformat()}", body=" ".join(res["highlights"])[:300],
                     roles=["ceo"], link=f"/dashboard?digest={day.isoformat()}", entity="digest", entity_id=doc["_id"])
    await audit.log({"id": "ai-gateway", "name": "JB Elite AI"}, "dashboard.digest_stored", "digest", doc["_id"],
                    after=res["counts"], actor_type="ai")
    return {"date": day.isoformat(), "status": "stored", "visits": len(res["visits"]), "service": len(res["service"]),
            "notified": n}


jobs.register("ceo_daily_digest", daily, description="CEO daily digest of visit and after-work reports (CEO-06)",
              hour=19, minute=0)
