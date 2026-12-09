"""SAL-11 customer heat map, territories and account penetration, with flagged missed opportunities;
SAL-12 sales targets against actuals per rep with a commission forecast. Rules: `missed_opportunity_rules`,
`sales_targets`, `commission_plan` (all PLACEHOLDER until the client rulebook, input 3)."""

import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, out, PhpConverter
from app.core.dates import local_today, period_range, utc_midnight
from app.modules.field.common import DEFAULT_COMMISSION, DEFAULT_MISSED, DEFAULT_TARGETS, day_words, is_manager
from app.rules import get

register(Dataset("territories", "Sales territories", "territories", "field",
                 [("name", "Territory"), ("company_id", "Company"), ("rep.name", "Rep"), ("countries", "Countries"),
                  ("customer_codes", "Customers")], scoped=True, sort=[("name", 1)]))

router = APIRouter(prefix="/field", tags=["field"])
CATEGORIES = ["handler", "kit", "part", "consumable"]
OPEN_STAGES = ["lead", "rfq", "quoted"]


class TerritoryIn(BaseModel):
    name: str = Field(..., min_length=2)
    company_id: str
    rep_id: str | None = None
    countries: list[str] = []
    customer_codes: list[str] = []
    color: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")


class TerritoryPatch(BaseModel):
    name: str | None = Field(None, min_length=2)
    rep_id: str | None = None
    countries: list[str] | None = None
    customer_codes: list[str] | None = None
    color: str | None = Field(None, pattern="^#[0-9A-Fa-f]{6}$")


async def _rep(rep_id: str | None, company_id: str) -> dict | None:
    if not rep_id:
        return None
    u = await db.users.find_one({"_id": rep_id, "active": True, "company_ids": {"$in": [company_id, "*"]}}, {"name": 1})
    if not u:
        raise HTTPException(400, "That person doesn't cover this territory's company")
    return actor(u)


async def _move_codes(codes: list[str], company_id: str, keep_id: str):
    """A customer sits in one territory: assigning it here takes it out of any other."""
    if codes:
        await db.territories.update_many({"company_id": company_id, "_id": {"$ne": keep_id}},
                                         {"$pull": {"customer_codes": {"$in": codes}}})


async def _unique_name(name: str, company_id: str, own_id: str | None = None):
    rx = {"$regex": f"^{re.escape(name.strip())}$", "$options": "i"}
    if await db.territories.find_one({"name": rx, "company_id": company_id, "_id": {"$ne": own_id}}):
        raise HTTPException(409, f"{company_id} already has a territory called {name.strip()}")


async def _check_codes(codes: list[str], company_id: str):
    if not codes:
        return
    found = {c["code"] async for c in db.customers.find({"code": {"$in": codes}, "company_id": company_id}, {"code": 1})}
    missing = sorted(set(codes) - found)
    if missing:
        raise HTTPException(400, f"Not customers of {company_id}: {', '.join(missing)}")


@router.get("/territories")
async def list_territories(user: dict = Depends(require("field"))):
    return {"items": [out(t) async for t in db.territories.find(scope_filter(user)).sort("name", 1)]}


@router.post("/territories")
async def create_territory(body: TerritoryIn, user: dict = Depends(require("field", "approve"))):
    ensure_company(user, body.company_id)
    await _check_codes(body.customer_codes, body.company_id)
    await _unique_name(body.name, body.company_id)
    t = now()
    doc = {"_id": new_id("ter"), **body.model_dump(exclude={"rep_id"}), "rep": await _rep(body.rep_id, body.company_id),
           "created_at": t, "updated_at": t}
    await db.territories.insert_one(doc)
    await _move_codes(body.customer_codes, body.company_id, doc["_id"])
    await audit.log(user, "territory.created", "territory", doc["_id"], after=doc, company_id=body.company_id)
    return out(doc)


@router.patch("/territories/{tid}")
async def update_territory(tid: str, body: TerritoryPatch, user: dict = Depends(require("field", "approve"))):
    ter = await db.territories.find_one({"_id": tid, **scope_filter(user)})
    if not ter:
        raise HTTPException(404, "Territory not found")
    changes = body.model_dump(exclude_none=True, exclude={"rep_id"})
    if "customer_codes" in changes:
        await _check_codes(changes["customer_codes"], ter["company_id"])
    if "name" in changes:
        await _unique_name(changes["name"], ter["company_id"], tid)
    if body.rep_id is not None:
        changes["rep"] = await _rep(body.rep_id or None, ter["company_id"])
    changes["updated_at"] = now()
    await db.territories.update_one({"_id": tid}, {"$set": changes})
    await _move_codes(changes.get("customer_codes") or [], ter["company_id"], tid)
    after = await db.territories.find_one({"_id": tid})
    await audit.log(user, "territory.updated", "territory", tid, before=ter, after=after, company_id=ter["company_id"])
    return out(after)


@router.delete("/territories/{tid}")
async def delete_territory(tid: str, user: dict = Depends(require("field", "approve"))):
    ter = await db.territories.find_one({"_id": tid, **scope_filter(user)})
    if not ter:
        raise HTTPException(404, "Territory not found")
    await db.territories.delete_one({"_id": tid})
    await audit.log(user, "territory.deleted", "territory", tid, before=ter, company_id=ter["company_id"])
    return {"ok": True}


def _territory_of(cust: dict, territories: list[dict]) -> dict | None:
    for t in territories:
        if cust["code"] in (t.get("customer_codes") or []):
            return t
    for t in territories:
        if t["company_id"] == cust["company_id"] and cust.get("country") in (t.get("countries") or []) \
                and not t.get("customer_codes"):
            return t
    return None


@router.get("/map")
async def customer_map(user: dict = Depends(require("field")), company_id: str | None = None,
                       territory_id: str | None = None, country: str | None = None):
    """Every customer in scope with its map pin and account metrics, plus flagged missed opportunities."""
    today = local_today()
    f = {**scope_filter(user), "active": {"$ne": False}}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if country:
        f["country"] = country
    territories = [t async for t in db.territories.find(scope_filter(user))]
    customers = [c async for c in db.customers.find(f, {"code": 1, "name": 1, "company_id": 1, "country": 1, "lat": 1,
                                                        "lng": 1, "industry": 1, "account_owner_email": 1})]
    codes = [c["code"] for c in customers]
    since_12m = (today - timedelta(days=365)).isoformat()
    php = PhpConverter()
    revenue: dict[str, dict] = {}
    async for r in db.sales_orders.aggregate([
            # 3 years is enough for "last order" and the lapsed flag; keeps the scan bounded as history grows
            {"$match": {"customer_code": {"$in": codes}, "status": {"$ne": "cancelled"},
                        "po_date": {"$gte": (today - timedelta(days=3 * 365)).isoformat()}}},
            {"$group": {"_id": {"c": "$customer_code", "cur": "$currency"},
                        "total": {"$sum": {"$cond": [{"$gte": ["$po_date", since_12m]}, "$total_minor", 0]}},
                        "orders": {"$sum": {"$cond": [{"$gte": ["$po_date", since_12m]}, 1, 0]}},
                        "last": {"$max": "$po_date"}, "cats": {"$addToSet": "$lines.category"}}}]):
        row = revenue.setdefault(r["_id"]["c"], {"php_minor": 0, "orders": 0, "last": None, "cats": set()})
        row["php_minor"] += await php(r["total"], r["_id"]["cur"])
        row["orders"] += r["orders"]
        row["last"] = max(filter(None, [row["last"], r["last"]]), default=None)
        for lst in r["cats"]:
            row["cats"].update(x for x in (lst or []) if x)
    visits = {r["_id"]: r async for r in db.visits.aggregate([
        {"$match": {"customer_code": {"$in": codes}, "status": {"$in": ["checked_in", "completed"]}}},
        {"$group": {"_id": "$customer_code", "last": {"$max": "$checkin.at"},
                    "n90": {"$sum": {"$cond": [{"$gte": ["$checkin.at", utc_midnight(today - timedelta(days=90))]}, 1, 0]}}}}])}
    opps = {r["_id"]: r["n"] async for r in db.opportunities.aggregate([
        {"$match": {"customer_code": {"$in": codes}, "stage": {"$in": OPEN_STAGES}}},
        {"$group": {"_id": "$customer_code", "n": {"$sum": 1}}}])}
    quotes = {r["_id"]: r["n"] async for r in db.quotations.aggregate([
        {"$match": {"customer_code": {"$in": codes}, "status": "sent"}},
        {"$group": {"_id": "$customer_code", "n": {"$sum": 1}}}])}
    rules = {**DEFAULT_MISSED, **(await get("missed_opportunity_rules", DEFAULT_MISSED) or {})}
    due_by = (today + timedelta(days=int(rules["equipment_due_days"]))).isoformat()
    equipment = {r["_id"]: r async for r in db.installed_equipment.aggregate([
        {"$match": {"customer_code": {"$in": codes}}},
        {"$group": {"_id": "$customer_code", "n": {"$sum": 1},
                    "due": {"$sum": {"$cond": [{"$lte": ["$replacement_date", due_by]}, 1, 0]}}}}])}
    owners = {u["email"]: u["name"] async for u in db.users.find({}, {"email": 1, "name": 1})}

    points, missed = [], []
    for c in customers:
        rev = revenue.get(c["code"], {"php_minor": 0, "orders": 0, "last": None, "cats": set()})
        vis = visits.get(c["code"]) or {}
        last_visit = vis.get("last")
        days_since_visit = (now() - last_visit).days if last_visit else None  # timestamps, not UTC dates
        ter = _territory_of(c, territories)
        if territory_id and (not ter or ter["_id"] != territory_id):
            continue
        eq = equipment.get(c["code"]) or {}
        p = {"code": c["code"], "name": c["name"], "company_id": c["company_id"], "country": c.get("country"),
             "industry": c.get("industry"), "lat": c.get("lat"), "lng": c.get("lng"),
             "owner": owners.get(c.get("account_owner_email")), "territory": ter and {"id": ter["_id"], "name": ter["name"]},
             "revenue_12m_php_minor": rev["php_minor"], "orders_12m": rev["orders"], "last_order": rev["last"],
             "visits_90d": vis.get("n90", 0), "last_visit": last_visit, "days_since_visit": days_since_visit,
             "open_opportunities": opps.get(c["code"], 0), "open_quotations": quotes.get(c["code"], 0),
             "equipment": eq.get("n", 0), "equipment_due": eq.get("due", 0),
             "categories_bought": sorted(rev["cats"]),
             "penetration_pct": round(100 * len(rev["cats"] & set(CATEGORIES)) / len(CATEGORIES))}
        points.append(p)
    top_cut = sorted((p["revenue_12m_php_minor"] for p in points), reverse=True)[max(0, len(points) // 3 - 1)] \
        if points else 0
    for p in points:
        stale = p["days_since_visit"] if p["days_since_visit"] is not None else 10 ** 6  # never visited
        reasons = []
        if p["revenue_12m_php_minor"] and p["revenue_12m_php_minor"] >= top_cut and \
                stale > rules["top_customer_no_visit_days"]:
            reasons.append(f"Top-third customer by revenue with no visit in {rules['top_customer_no_visit_days']} days")
        if p["open_quotations"] and stale > rules["open_quote_no_visit_days"]:
            n = p["open_quotations"]
            reasons.append(f"{n} open quotation{'' if n == 1 else 's'} and no visit in {rules['open_quote_no_visit_days']} days")
        if p["equipment_due"] and not p["open_opportunities"]:
            n = p["equipment_due"]
            reasons.append(f"{n} machine{'' if n == 1 else 's'} due for replacement within {rules['equipment_due_days']} "
                           "days and no open opportunity")
        if p["last_order"] and p["last_order"] < (today - timedelta(days=int(rules["lapsed_order_days"]))).isoformat():
            reasons.append(f"No order since {day_words(p['last_order'])}")
        p["flags"] = reasons
        if reasons:
            missed.append({"code": p["code"], "name": p["name"], "owner": p["owner"], "reasons": reasons,
                           "revenue_12m_php_minor": p["revenue_12m_php_minor"]})
    missed.sort(key=lambda m: (-len(m["reasons"]), -m["revenue_12m_php_minor"]))
    by_territory: dict[str, dict] = {}
    for t in territories:  # empty territories still show
        if not territory_id or t["_id"] == territory_id:
            by_territory[t["name"]] = {"id": t["_id"], "color": t.get("color"), "name": t["name"], "customers": 0, "revenue_12m_php_minor": 0, "visits_90d": 0,
                                       "pen_sum": 0, "flagged": 0}
    for p in points:
        key = p["territory"]["name"] if p["territory"] else "Unassigned"
        t = by_territory.setdefault(key, {"name": key, "customers": 0, "revenue_12m_php_minor": 0, "visits_90d": 0,
                                          "pen_sum": 0, "flagged": 0})
        t["customers"] += 1
        t["revenue_12m_php_minor"] += p["revenue_12m_php_minor"]
        t["visits_90d"] += p["visits_90d"]
        t["pen_sum"] += p["penetration_pct"]
        t["flagged"] += 1 if p["flags"] else 0
    summary = [{**{k: v for k, v in t.items() if k != "pen_sum"},
                "penetration_pct": round(t["pen_sum"] / t["customers"]) if t["customers"] else 0}
               for t in sorted(by_territory.values(), key=lambda x: -x["revenue_12m_php_minor"])]
    return {"points": points, "missed": missed, "territories": summary,
            "unpinned": sum(1 for p in points if p["lat"] is None)}




@router.get("/targets")
async def targets(user: dict = Depends(require("field")), period: str | None = None):
    """SAL-12: per rep, target vs actual (POs in the period, in PHP), weighted pipeline and commission forecast."""
    try:
        start, end, months, label = period_range(period)
    except ValueError as e:
        raise HTTPException(400, str(e))
    today_s = local_today().isoformat()
    past, current = end <= today_s, start <= today_s < end
    tgt = {**DEFAULT_TARGETS, **(await get("sales_targets", DEFAULT_TARGETS) or {})}
    plan = {**DEFAULT_COMMISSION, **(await get("commission_plan", DEFAULT_COMMISSION) or {})}
    weights = {**DEFAULT_COMMISSION["pipeline_weights"], **(plan.get("pipeline_weights") or {})}
    rate = float(plan["rate_pct"]) / 100
    mult = float(plan["windfall_multiplier"])
    companies = user.get("company_ids") or []
    q = {"role_ids": "sales_rep", "active": True}
    if "*" not in companies:
        q["company_ids"] = {"$in": companies + ["*"]}
    if not await is_manager(user):
        q = {"_id": user["_id"]}
    people = [u async for u in db.users.find(q, {"name": 1, "company_ids": 1}).sort("name", 1)]
    # SALES-26: leave test accounts out of the team view, as the KPI dashboard does (kpi/router.py top_reps)
    people = [u for u in people if u["_id"] == user["_id"] or not str(u.get("name") or "").startswith("Test ")]
    php = PhpConverter()
    rows = []
    for u in people:
        worked = windfall = 0
        async for so in db.sales_orders.find({"deal.rep.id": u["_id"], "status": {"$ne": "cancelled"},
                                              "po_date": {"$gte": start, "$lt": end}, **scope_filter(user)},
                                             {"total_minor": 1, "currency": 1, "deal.type": 1}):
            v = await php(so.get("total_minor"), so.get("currency"))
            if so["deal"]["type"] == "windfall":
                windfall += v
            else:
                worked += v
        pipeline = 0
        if not past:  # a period that has ended has no pipeline left, only actuals
            close = [{"expected_close": {"$gte": start, "$lt": end}}]
            if current:  # undated deals are counted once, in the period we are in now
                close.append({"expected_close": None})
            async for o in db.opportunities.find({"owner.id": u["_id"], "stage": {"$in": OPEN_STAGES},
                                                  **scope_filter(user), "$or": close},
                                                 {"value_minor": 1, "currency": 1, "stage": 1}):
                pipeline += int(await php(o.get("value_minor"), o.get("currency")) * float(weights.get(o["stage"], 0)))
        target = int((tgt.get("by_user") or {}).get(u["_id"], tgt["monthly_php_minor"])) * months
        actual = worked + windfall
        earned = int(worked * rate + windfall * rate * mult)
        rows.append({"rep": {"id": u["_id"], "name": u["name"]}, "target_php_minor": target, "actual_php_minor": actual,
                     "worked_php_minor": worked, "windfall_php_minor": windfall, "pipeline_weighted_php_minor": pipeline,
                     "forecast_php_minor": actual + pipeline,
                     "attainment_pct": round(100 * actual / target, 1) if target else None,
                     "forecast_attainment_pct": round(100 * (actual + pipeline) / target, 1) if target else None,
                     "commission_earned_php_minor": earned,
                     "commission_forecast_php_minor": earned + int(pipeline * rate)})
    totals = {k: sum(r[k] for r in rows) for k in ("target_php_minor", "actual_php_minor", "worked_php_minor",
                                                   "windfall_php_minor", "pipeline_weighted_php_minor",
                                                   "forecast_php_minor", "commission_earned_php_minor",
                                                   "commission_forecast_php_minor")}
    return {"period": label, "start": start, "end": end, "last_day": (date.fromisoformat(end) - timedelta(days=1)).isoformat(),
            "months": months, "past": past, "rows": rows, "totals": totals,
            "plan": {"rate_pct": plan["rate_pct"], "windfall_multiplier": mult, "pipeline_weights": weights,
                     "placeholder": True}}
