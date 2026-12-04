"""Market intelligence (P7, Agent C): CMI-05 factory expansions, investments and new technologies from public sources
and approved feeds (INT-09, `app/integrations/market`, job `market_data_sweep`), and CMI-06 markets by country with
customers, prospects, competitor units, estimated potential and an untapped flag.

Market potential is a PLACEHOLDER formula until JB Elite gives its own: factories (customers + prospects) x
`market_feed.potential_per_factory_php_minor`, plus the value of market signals in the last year."""

from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core import audit, jobs
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require
from app.integrations.market import get_source
from app.integrations.market.base import KINDS
from app.modules.common import out, search
from app.modules.field.common import PhpConverter
from app.modules.intel.rules import DEFAULT_MARKET_FEED
from app.rules import get

router = APIRouter()

register(Dataset("market_signals", "Market signals", "market_signals", "intel",
                 [("at", "Date", "date"), ("kind", "Kind"), ("title", "Title"), ("company", "Company"),
                  ("country", "Country"), ("est_value_minor", "Est. value", "money"), ("source", "Source"),
                  ("url", "Link")], sort=[("at", -1)]))

COUNTRY_NAMES = {"PH": "Philippines", "TH": "Thailand", "SG": "Singapore", "MY": "Malaysia", "VN": "Vietnam",
                 "ID": "Indonesia", "JP": "Japan", "US": "United States", "CN": "China", "TW": "Taiwan",
                 "KR": "South Korea", "IN": "India", "DE": "Germany"}


async def sweep(sources: list[str] | None = None) -> dict:
    """Pull every enabled source and upsert by (source, external_id). Licensed feeds only run once approved."""
    feed = await get("market_feed", DEFAULT_MARKET_FEED) or DEFAULT_MARKET_FEED
    enabled = [s for s in feed.get("sources") or [] if s.get("enabled")]
    if sources:
        enabled = [s for s in enabled if s["key"] in sources]
    new = updated = 0
    errors = []
    for s in enabled:
        try:
            rows = await get_source(s["key"]).fetch()
        except NotImplementedError as e:
            errors.append(str(e))
            continue
        for r in rows:
            if r.get("kind") not in KINDS or not r.get("external_id"):
                continue
            t = now()
            res = await db.market_signals.update_one(
                {"source": r["source"], "external_id": r["external_id"]},
                {"$set": {k: r.get(k) for k in ("kind", "title", "company", "country", "est_value_minor", "currency",
                                                 "url", "summary")} | {"updated_at": t},
                 "$setOnInsert": {"_id": new_id("msg"), "at": r["at"], "licensed": bool(s.get("licensed")),
                                  "created_at": t}},
                upsert=True)
            new += 1 if res.upserted_id else 0
            updated += 0 if res.upserted_id else res.modified_count
    return {"sources": [s["key"] for s in enabled], "new": new, "updated": updated, "errors": errors}


async def sweep_job() -> dict:
    return await sweep()


jobs.register("market_data_sweep", sweep_job, hour=5, minute=45,
              description="Pull market signals from public sources and approved feeds (CMI-05, INT-09)")


@router.get("/market-trends")
async def market_trends(kind: str | None = None, country: str | None = None, since: str | None = None,
                        q: str | None = None, limit: int = Query(100, ge=1, le=500),
                        user: dict = Depends(require("intel"))):
    """CMI-05: expansions, investments, new technologies and prospects, newest first."""
    f = search(q, "title", "company", "summary")
    if kind:
        if kind not in KINDS:
            raise HTTPException(422, f"kind must be one of {', '.join(KINDS)}")
        f["kind"] = kind
    if country:
        f["country"] = country.upper()
    if since:
        try:
            f["at"] = {"$gte": datetime.combine(date.fromisoformat(since), time.min, tzinfo=timezone.utc)}
        except ValueError:
            raise HTTPException(422, "since must be a date like 2026-11-01")
    items = [out(s) async for s in db.market_signals.find(f).sort("at", -1).limit(limit)]
    by_kind = {r["_id"]: r["n"] async for r in db.market_signals.aggregate(
        [{"$match": f}, {"$group": {"_id": "$kind", "n": {"$sum": 1}}}])}
    feed = await get("market_feed", DEFAULT_MARKET_FEED) or DEFAULT_MARKET_FEED
    return {"items": items, "by_kind": by_kind, "total": await db.market_signals.count_documents(f),
            "sources": feed.get("sources") or []}


@router.post("/market-trends/refresh")
async def refresh(user: dict = Depends(require("intel", "edit"))):
    res = await sweep()
    await audit.log(user, "market.sweep", "market_signals", None, after=res)
    return res


async def market_rows() -> dict:
    """CMI-06 by country. Counts are group-wide (aggregates only, no customer details), so a country one JB Elite
    company already serves is never shown as untapped to another company's staff."""
    feed = await get("market_feed", DEFAULT_MARKET_FEED) or DEFAULT_MARKET_FEED
    per_factory = int(feed.get("potential_per_factory_php_minor") or DEFAULT_MARKET_FEED["potential_per_factory_php_minor"])
    php = PhpConverter()
    year_ago = now() - timedelta(days=365)
    rows: dict[str, dict] = {}

    def row(c: str) -> dict:
        return rows.setdefault(c, {"country": c, "name": COUNTRY_NAMES.get(c, c), "customers": 0, "prospects": 0,
                                   "competitor_units": 0, "our_units": 0, "signals": 0, "signal_value_php_minor": 0,
                                   "_prospects": set(), "top_signals": []})

    cust_country = {}
    async for c in db.customers.find({"active": {"$ne": False}, "country": {"$nin": [None, ""]}},
                                     {"code": 1, "country": 1, "name": 1}):
        cust_country[c["code"]] = c["country"]
        row(c["country"])["customers"] += 1
    customer_names = {n.lower() async for n in _names()}
    async for r in db.installed_equipment.aggregate([{"$group": {"_id": "$customer_code", "n": {"$sum": 1}}}]):
        c = cust_country.get(r["_id"])
        if c:
            row(c)["our_units"] += r["n"]
    async for e in db.competitor_equipment.find({"status": "installed"}, {"country": 1, "qty": 1, "prospect": 1,
                                                                         "customer_name": 1}):
        if not e.get("country"):
            continue
        r = row(e["country"])
        r["competitor_units"] += e["qty"]
        if e.get("prospect"):
            r["_prospects"].add(e["customer_name"].lower())
    async for s in db.market_signals.find({"at": {"$gte": year_ago}, "country": {"$nin": [None, ""]}}).sort("at", -1):
        r = row(s["country"])
        r["signals"] += 1
        if s.get("est_value_minor"):
            r["signal_value_php_minor"] += await php(s["est_value_minor"], s.get("currency") or "USD")
        if s["kind"] in ("prospect", "expansion", "investment") and s.get("company") and \
                s["company"].lower() not in customer_names and s["company"] != "Industry report":
            r["_prospects"].add(s["company"].lower())
        if len(r["top_signals"]) < 3:
            r["top_signals"].append({"id": s["_id"], "title": s["title"], "kind": s["kind"], "company": s.get("company")})
    items = []
    for r in rows.values():
        r["prospects"] = len(r.pop("_prospects"))
        r["factories"] = r["customers"] + r["prospects"]
        r["est_potential_php_minor"] = r["factories"] * per_factory + r["signal_value_php_minor"]
        base = r["our_units"] + r["competitor_units"]
        r["our_share_pct"] = round(100 * r["our_units"] / base) if base else None
        r["untapped"] = r["customers"] == 0 and (r["prospects"] > 0 or r["signals"] > 0)
        r["sources"] = [{"type": "market_signal", "id": s["id"], "label": s["title"],
                         "link": f"/intel/markets?signal={s['id']}"} for s in r["top_signals"]]
        items.append(r)
    items.sort(key=lambda r: (-r["est_potential_php_minor"], r["country"]))
    return {"items": items, "placeholder": True,
            "formula": f"(customers + prospects) x PHP {per_factory / 100:,.0f} per factory + market signal values "
                       f"in the last 12 months",
            "per_factory_php_minor": per_factory}


async def _names():
    async for c in db.customers.find({}, {"name": 1}):
        if c.get("name"):
            yield c["name"]


@router.get("/markets")
async def markets(user: dict = Depends(require("intel"))):
    return await market_rows()


async def latest_signals(country: str | None = None, limit: int = 8) -> list[dict]:
    f = {"country": country} if country else {}
    return [s async for s in db.market_signals.find(f).sort("at", -1).limit(limit)]

