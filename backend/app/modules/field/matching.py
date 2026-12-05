"""SAL-10 visit-to-PO matching. Each customer PO (sales order) is compared with the field work behind it:
a visit to that customer, a forecast signal from visit minutes, or a visit-sourced opportunity within the
match window before the PO date makes it a *worked* deal; otherwise it is a *windfall* deal and the sales
manager is told. Rule `visit_match_window_days` (PLACEHOLDER). KPI-05 commission treatment reads `deal.type`."""

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, jobs
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, out
from app.modules.common import PhpConverter
from app.modules.field.common import DEFAULT_MATCH_WINDOW_DAYS, is_manager
from app.rules import get

router = APIRouter(prefix="/field/matching", tags=["field"])
SO_FIELDS = {"number": 1, "customer_code": 1, "customer_name": 1, "customer_po": 1, "po_date": 1, "total_minor": 1,
             "currency": 1, "status": 1, "company_id": 1, "deal": 1, "opportunity_id": 1, "created_at": 1}


def _day(d: str) -> datetime:
    return datetime.combine(date.fromisoformat(d[:10]), time.min, tzinfo=timezone.utc)


async def _rep_for(so: dict) -> dict | None:
    """Who gets credit: the opportunity owner, else the customer's account owner, else whoever recorded the PO."""
    if so.get("opportunity_id"):
        opp = await db.opportunities.find_one({"_id": so["opportunity_id"]}, {"owner": 1})
        if opp and opp.get("owner"):
            return opp["owner"]
    cust = await db.customers.find_one({"code": so["customer_code"]}, {"account_owner_email": 1})
    if cust and cust.get("account_owner_email"):
        u = await db.users.find_one({"email": cust["account_owner_email"]}, {"name": 1})
        if u:
            return actor(u)
    return so.get("created_by")


async def evidence_for(so: dict, window_days: int) -> list[dict]:
    po_day = _day(so.get("po_date") or so["created_at"].date().isoformat())
    since, until = po_day - timedelta(days=window_days), po_day + timedelta(days=1)
    code = so["customer_code"]
    ev = [{"kind": "visit", "id": v["_id"], "number": v["number"], "at": v["checkin"]["at"], "by": v["rep"]["name"]}
          async for v in db.visits.find({"customer_code": code, "status": {"$in": ["checked_in", "completed"]},
                                         "checkin.at": {"$gte": since, "$lt": until},
                                         "checkin.in_radius": {"$ne": False}},  # an off-site check-in is no evidence
                                        {"number": 1, "checkin.at": 1, "rep": 1}).sort("checkin.at", -1).limit(5)]
    ev += [{"kind": "forecast", "id": s["_id"], "number": s.get("visit_number"), "at": s["created_at"],
            "by": s["rep"]["name"]}
           async for s in db.forecast_signals.find({"customer_code": code, "created_at": {"$gte": since, "$lt": until}},
                                                   {"visit_number": 1, "created_at": 1, "rep": 1}).limit(5)]
    if so.get("opportunity_id"):
        opp = await db.opportunities.find_one({"_id": so["opportunity_id"], "source": "visit"},
                                              {"number": 1, "created_at": 1, "owner": 1})
        if opp:
            ev.append({"kind": "visit_opportunity", "id": opp["_id"], "number": opp["number"], "at": opp["created_at"],
                       "by": (opp.get("owner") or {}).get("name")})
    return ev


async def classify(so: dict, *, alert: bool = False, window_days: int | None = None) -> dict:
    """Store `deal` on the sales order. Manual overrides are kept."""
    if (so.get("deal") or {}).get("override"):
        return so["deal"]
    window = window_days or int(await get("visit_match_window_days", DEFAULT_MATCH_WINDOW_DAYS) or DEFAULT_MATCH_WINDOW_DAYS)
    ev = await evidence_for(so, window)
    deal = {"type": "worked" if ev else "windfall", "evidence": ev, "rep": await _rep_for(so), "window_days": window,
            "classified_at": now()}
    await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"deal": deal}})
    if alert and deal["type"] == "windfall" and (so.get("deal") or {}).get("type") != "windfall":
        await notify(title=f"PO with no visit or forecast: {so['number']}",
                     body=f"{so['customer_name']} sent PO {so.get('customer_po')} with no visit or forecast in the "
                          f"last {window} days (windfall deal).",
                     tier="standard", roles=["sales_manager"], link="/field/matching", entity="sales_order",
                     entity_id=so["_id"])
    return deal


async def classify_quietly(so: dict):
    """Called when a PO is recorded; a matching problem must never block the sale."""
    try:
        await classify(so, alert=True)
    except Exception as e:  # noqa: BLE001 - logged, retried by the nightly job
        from app.ai.llm import record_failure
        await record_failure("deal_matching", str(e), {"so": so.get("_id")})


async def run_all(unclassified_only: bool = False, full: bool = False) -> dict:
    """Classify unmatched orders, and re-check recent ones (a late-logged visit can still make them worked).
    Older orders keep their call unless full=True (seed, or after the match window rule changes)."""
    window = int(await get("visit_match_window_days", DEFAULT_MATCH_WINDOW_DAYS) or DEFAULT_MATCH_WINDOW_DAYS)
    q = {"status": {"$ne": "cancelled"}, "deal.override": {"$ne": True}}
    if unclassified_only:
        q["deal"] = None
    elif not full:
        recent = (local_today() - timedelta(days=window + 30)).isoformat()
        q["$or"] = [{"deal": None}, {"po_date": {"$gte": recent}}]
    n = {"worked": 0, "windfall": 0}
    async for so in db.sales_orders.find(q):
        n[(await classify(so, alert=False, window_days=window))["type"]] += 1
    return n


async def matching_job():
    return await run_all()


jobs.register("deal_matching", matching_job, description="Match POs to visits and forecasts (SAL-10)", hour=2, minute=30)


class OverrideIn(BaseModel):
    type: str = Field(..., pattern="^(worked|windfall|auto)$")  # auto = drop the correction, match again
    reason: str = Field(..., min_length=3)


@router.get("")
async def list_matches(user: dict = Depends(require("field")), type: str | None = None, rep_id: str | None = None,
                       since: str | None = None, limit: int = Query(200, ge=1, le=1000)):
    f = {**scope_filter(user), "status": {"$ne": "cancelled"}, "deal": {"$ne": None}}
    if type:
        f["deal.type"] = type
    if not await is_manager(user):
        f["deal.rep.id"] = user["_id"]
    elif rep_id:
        f["deal.rep.id"] = rep_id
    f["po_date"] = {"$gte": since or (local_today() - timedelta(days=365)).isoformat()}  # default: last 12 months
    php = PhpConverter()
    summary = {"worked": {"count": 0, "php_minor": 0}, "windfall": {"count": 0, "php_minor": 0}}
    # tiles cover both deal types whatever the table filter; one $group instead of reading every order
    async for r in db.sales_orders.aggregate([
            {"$match": {k: v for k, v in f.items() if k != "deal.type"}},
            {"$group": {"_id": {"t": "$deal.type", "cur": "$currency"}, "n": {"$sum": 1}, "v": {"$sum": "$total_minor"}}}]):
        s = summary.get(r["_id"]["t"])
        if s:
            s["count"] += r["n"]
            s["php_minor"] += await php(r["v"], r["_id"]["cur"])
    items = [{**out(so), "php_minor": await php(so.get("total_minor"), so.get("currency"))}
             async for so in db.sales_orders.find(f, SO_FIELDS).sort([("po_date", -1), ("created_at", -1)]).limit(limit)]
    total = await db.sales_orders.count_documents(f)
    unmatched = await db.sales_orders.count_documents({**scope_filter(user), "status": {"$ne": "cancelled"}, "deal": None})
    return {"items": items, "total": total, "summary": summary, "unclassified": unmatched, "since": f["po_date"]["$gte"]}


@router.post("/run")
async def run_now(user: dict = Depends(require("field", "approve"))):
    res = await run_all()
    await audit.log(user, "deal_matching.run", "sales_order", None, after=res)
    return res


@router.post("/{so_id}/override")
async def override(so_id: str, body: OverrideIn, user: dict = Depends(require("field", "approve"))):
    """A sales manager can correct the call (e.g. a phone campaign that never logged a visit), with a reason."""
    so = await db.sales_orders.find_one({"_id": so_id, **scope_filter(user)})
    if not so:
        raise HTTPException(404, "Sales order not found")
    before = so.get("deal")
    if body.type == "auto":
        await db.sales_orders.update_one({"_id": so_id}, {"$set": {"deal.override": False}})
        deal = await classify(await db.sales_orders.find_one({"_id": so_id}))
        await audit.log(user, "deal.override_cleared", "sales_order", so_id, before=before, after=deal,
                        reason=body.reason, company_id=so["company_id"])
        return out(await db.sales_orders.find_one({"_id": so_id}, SO_FIELDS))
    deal = {**(before or {"evidence": [], "rep": await _rep_for(so)}), "type": body.type, "override": True,
            "override_reason": body.reason, "override_by": actor(user), "classified_at": now()}
    await db.sales_orders.update_one({"_id": so_id}, {"$set": {"deal": deal}})
    await audit.log(user, "deal.override", "sales_order", so_id, before=before, after=deal, reason=body.reason,
                    company_id=so["company_id"])
    return out(await db.sales_orders.find_one({"_id": so_id}, SO_FIELDS))
