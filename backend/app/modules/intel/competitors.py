"""Competitor intelligence (P7, Agent C): CMI-01 competitor equipment by customer, country, brand and model; CMI-02
changes in each customer's competitor installed base (every add, removal and quantity change is an
`installed_base_events` row); CMI-03 comparison sheets; CMI-04 competitor analysis; CMI-07 target accounts with
penetration plans. Visit notes and transcripts feed the installed base through `llm.structured("competitor_extract")`
and `gateway.decide("competitor_extract")`, on demand or by the `competitor_visit_sweep` job (idempotent per visit).

`opportunity_summary(scope)` is the CEO-04 seam the CEO view reads."""

import re
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from pymongo.errors import DuplicateKeyError

from app.ai import gateway, llm, safety
from app.core import audit, jobs
from app.core.db import db
from app.core.dates import plural
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import actor, AI_USER, ensure_company, out, PhpConverter, search
from app.modules.field.common import visit_filter
from app.rules import get

router = APIRouter()

register(Dataset("competitors", "Competitors", "competitors", "intel",
                 [("name", "Name"), ("brands", "Brands"), ("hq_country", "HQ country"), ("strengths", "Strengths"),
                  ("weaknesses", "Weaknesses"), ("pricing_notes", "Pricing"), ("performance_notes", "Performance")],
                 sort=[("name", 1)]))
register(Dataset("competitor_equipment", "Competitor installed base", "competitor_equipment", "intel",
                 [("customer_name", "Account"), ("customer_code", "Customer code"), ("country", "Country"),
                  ("competitor_name", "Competitor"), ("brand", "Brand"), ("model", "Model"), ("qty", "Qty"),
                  ("status", "Status"), ("first_seen", "First seen", "date"), ("last_seen", "Last seen", "date"),
                  ("source", "Source")], scoped=True, sort=[("customer_name", 1)]))
register(Dataset("installed_base_events", "Installed base changes", "installed_base_events", "intel",
                 [("at", "When", "date"), ("customer_name", "Account"), ("country", "Country"),
                  ("competitor_name", "Competitor"), ("brand", "Brand"), ("model", "Model"), ("kind", "Change"),
                  ("qty_before", "Qty before"), ("qty_after", "Qty after"), ("source", "Source"), ("by.name", "By")],
                 scoped=True, sort=[("at", -1)]))

# CMI-03 spec rows: key, label, which way is better (higher | lower | None for text)
SPEC_FIELDS = [
    ("uph", "Throughput (units per hour)", "higher"),
    ("index_time_ms", "Index time (ms)", "lower"),
    ("sites", "Parallel test sites", "higher"),
    ("temp_range", "Temperature range", None),
    ("temp_span_c", "Temperature span (C)", "higher"),
    ("mtba_min", "Mean time between assists (min)", "higher"),
    ("kit_change_min", "Kit change time (min)", "lower"),
    ("footprint_m2", "Footprint (m2)", "lower"),
    ("lead_time_weeks", "Lead time (weeks)", "lower"),
    ("price_band", "Price band", None),
]
# CMI-07 ranking weights. PLACEHOLDER until JB Elite's targeting criteria arrive; the `market_feed` rule may carry a
# `target_weights` object that overrides these.
DEFAULT_TARGET_WEIGHTS = {"per_unit": 10, "units_cap": 50, "per_year_installed": 5, "age_cap": 25,
                          "existing_customer": 10, "recent_change": 10, "seen_on_visit": 10, "market_signal": 10,
                          "competitor_weakness": 5, "recent_days": 90, "trade_in_years": 4}
REMOVE_WORDS = re.compile(r"\b(replac\w*|remov\w*|decommission\w*|scrap\w*|retir\w*|phas\w* out)\b", re.I)

EXTRACT_SCHEMA = {"type": "object", "properties": {
    "mentions": {"type": "array", "items": {"type": "object", "properties": {
        "brand": {"type": "string"}, "model": {"type": "string"}, "qty": {"type": "integer"},
        "status": {"type": "string", "enum": ["installed", "removed"]}, "quote": {"type": "string"}},
        "required": ["brand", "status"]}},
    "confidence": {"type": "number"}}, "required": ["mentions", "confidence"]}
EXTRACT_SYSTEM = ("You read JB Elite field sales visit notes and transcripts and list competitor test equipment the "
                  "customer has: brand (one of the known brands), model, quantity, and whether it is installed or was "
                  "removed/replaced. Quote the sentence you used. Only list equipment from the known competitors. If "
                  "nothing is mentioned return an empty list. " + safety.UNTRUSTED_RULE)
COMPARE_SCHEMA = {"type": "object", "properties": {
    "summary": {"type": "string"}, "advantages": {"type": "array", "items": {"type": "string"}},
    "disadvantages": {"type": "array", "items": {"type": "string"}},
    "talking_points": {"type": "array", "items": {"type": "string"}}, "confidence": {"type": "number"}},
    "required": ["summary", "advantages", "disadvantages"]}
COMPARE_SYSTEM = ("You write a short product comparison for JB Elite sales reps from a spec table already computed. "
                  "Say where our model leads and where it trails, then 2-4 talking points. Use only the figures in "
                  "the table; never invent specs.")


# ISO 3166-1 alpha-2 codes (officially assigned). Competitor HQs and prospects can sit anywhere, but made-up codes
# such as "ZZ" are rejected.
ISO_COUNTRIES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC
CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD
GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH
KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW
MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC
SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY
UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW""".split())


def _country(v, required: bool = False):
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise ValueError("country is required")
        return None
    code = str(v).strip().upper()
    if code not in ISO_COUNTRIES:
        raise ValueError(f"{code} is not a known country code (use ISO codes such as PH, TH, SG, MY)")
    return code


def name_key(name: str) -> str:
    """Normalized competitor name: one competitor per name, whatever the case or spacing."""
    return " ".join((name or "").lower().split())


def model_key(model: str) -> str:
    return " ".join((model or "").lower().split())


# ---------- models ----------

def _clean_list(v):
    return [s.strip() for s in (v or []) if isinstance(s, str) and s.strip()]


class CompetitorIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    brands: list[str] = Field(..., min_length=1, max_length=20)
    hq_country: str | None = Field(None, max_length=2)
    strengths: list[str] = Field(default_factory=list, max_length=20)
    weaknesses: list[str] = Field(default_factory=list, max_length=20)
    pricing_notes: str | None = Field(None, max_length=2000)
    performance_notes: str | None = Field(None, max_length=2000)
    website: str | None = Field(None, max_length=300)

    @field_validator("brands", "strengths", "weaknesses", mode="after")
    @classmethod
    def _lists(cls, v):
        return _clean_list(v)

    @field_validator("name", mode="before")
    @classmethod
    def _strip(cls, v):
        return " ".join(v.split()) if isinstance(v, str) else v

    @field_validator("hq_country", mode="before")
    @classmethod
    def _hq(cls, v):
        return _country(v)


class EquipmentIn(BaseModel):
    customer_code: str | None = None          # an existing customer, or a prospect below
    prospect_name: str | None = Field(None, min_length=2, max_length=160)
    country: str | None = Field(None, min_length=2, max_length=2)
    company_id: str | None = None
    competitor_id: str
    brand: str | None = None                  # defaults to the competitor's first brand
    model: str = Field(..., min_length=1, max_length=80)
    qty: int = Field(1, ge=1, le=10_000)
    note: str | None = Field(None, max_length=1000)

    @field_validator("country", mode="before")
    @classmethod
    def _cty(cls, v):
        return _country(v)


class EquipmentPatch(BaseModel):
    qty: int | None = Field(None, ge=1, le=10_000)
    model: str | None = Field(None, min_length=1, max_length=80)
    note: str | None = Field(None, max_length=1000)


class RemoveIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)
    replaced_by: str | None = Field(None, max_length=120)  # e.g. our model or serial that replaced it


# ---------- helpers ----------

def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def account_key(customer_code: str | None, name: str) -> str:
    return customer_code or f"prospect:{slug(name)}"


def account_link(eq: dict) -> str:
    if eq.get("customer_code"):
        return f"/sales/customers/{eq['customer_code']}"
    return f"/intel/competitors?account={slug(eq.get('customer_name', ''))}"


async def _competitor(cid: str) -> dict:
    c = await db.competitors.find_one({"_id": cid})
    if not c:
        raise HTTPException(404, "Competitor not found")
    return c


async def _equipment(eid: str, user: dict) -> dict:
    eq = await db.competitor_equipment.find_one({"_id": eid, **scope_filter(user)})
    if not eq:
        raise HTTPException(404, "Competitor equipment not found")
    return eq


async def log_event(eq: dict, kind: str, who: dict, qty_before: int, qty_after: int, *, source: str = "manual",
                    visit_id: str | None = None, reason: str | None = None, at=None) -> dict:
    """CMI-02: one row per change in a customer's competitor installed base."""
    ev = {"_id": new_id("ibe"), "equipment_id": eq["_id"], "account_key": eq["account_key"],
          "customer_code": eq.get("customer_code"), "customer_name": eq["customer_name"], "company_id": eq["company_id"],
          "country": eq["country"], "competitor_id": eq["competitor_id"], "competitor_name": eq["competitor_name"],
          "brand": eq["brand"], "model": eq["model"], "kind": kind, "qty_before": qty_before, "qty_after": qty_after,
          "source": source, "visit_id": visit_id, "reason": reason, "by": who, "at": at or now()}
    if eq.get("seed"):
        ev["seed"] = eq["seed"]
    await db.installed_base_events.insert_one(ev)
    return ev


async def add_equipment(*, account: dict, competitor: dict, brand: str, model: str, qty: int, who: dict,
                        source: str = "manual", visit_id: str | None = None, note: str | None = None,
                        at=None, seed: str | None = None) -> dict:
    """account: {customer_code|None, customer_name, company_id, country, prospect}."""
    t = at or now()
    eq = {"_id": new_id("ceq"), "account_key": account_key(account.get("customer_code"), account["customer_name"]),
          "customer_code": account.get("customer_code"), "customer_name": account["customer_name"],
          "prospect": bool(account.get("prospect")), "company_id": account["company_id"], "country": account["country"],
          "competitor_id": competitor["_id"], "competitor_name": competitor["name"], "brand": brand, "model": model,
          "model_key": model_key(model), "qty": qty, "status": "installed", "first_seen": t, "last_seen": t, "source": source, "visit_id": visit_id,
          "note": note, "created_by": who, "created_at": t, "updated_at": t}
    if seed:
        eq["seed"] = seed
    await db.competitor_equipment.insert_one(eq)  # DuplicateKeyError when the account already has this model
    await log_event(eq, "added", who, 0, qty, source=source, visit_id=visit_id, at=t)
    return eq


def _who(user: dict) -> dict:
    return actor(user) if user.get("_id") != AI_USER["_id"] else {"id": AI_USER["_id"], "name": AI_USER["name"]}


# ---------- unique keys and duplicate cleanup (run before the unique indexes are built) ----------

CLEANUP_WHO = {"id": "system", "name": "System (duplicate cleanup)"}


async def _backfill_name_keys() -> None:
    """Rows written without name_key (older code, seeds) get it, so the unique index covers them."""
    async for c in db.competitors.find({"name_key": {"$exists": False}}, {"name": 1}):
        try:
            await db.competitors.update_one({"_id": c["_id"], "name_key": {"$exists": False}},
                                            {"$set": {"name_key": name_key(c["name"])}})
        except DuplicateKeyError:
            pass  # a same-name competitor already holds the key; merge_duplicates() folds it in on the next start


async def merge_duplicates() -> dict:
    """Idempotent. Folds same-name competitors into the oldest one and same-model installed rows at one account into
    the oldest row (the rest are marked `merged`, with a `removed` event so the installed-base history still nets
    out). Called from intel.router.ensure_indexes before the unique indexes are created."""
    merged_cmp = merged_eq = 0
    groups: dict[str, list[dict]] = {}
    async for c in db.competitors.find({}, {"name": 1, "created_at": 1}).sort([("created_at", 1), ("_id", 1)]):
        groups.setdefault(name_key(c["name"]), []).append(c)
    for key, rows in groups.items():
        keep, dups = rows[0], rows[1:]
        for d in dups:
            await db.competitor_equipment.update_many({"competitor_id": d["_id"]},
                                                      {"$set": {"competitor_id": keep["_id"],
                                                                "competitor_name": keep["name"]}})
            await db.installed_base_events.update_many({"competitor_id": d["_id"]},
                                                       {"$set": {"competitor_id": keep["_id"],
                                                                 "competitor_name": keep["name"]}})
            await db.product_specs.update_many({"competitor_id": d["_id"]}, {"$set": {"competitor_id": keep["_id"]}})
            await db.competitors.delete_one({"_id": d["_id"]})
            merged_cmp += 1
        await db.competitors.update_one({"_id": keep["_id"]}, {"$set": {"name_key": key}})
    async for e in db.competitor_equipment.find({"model_key": {"$exists": False}}, {"model": 1}):
        await db.competitor_equipment.update_one({"_id": e["_id"]}, {"$set": {"model_key": model_key(e["model"])}})
    eq_groups: dict[tuple, list[dict]] = {}
    async for e in db.competitor_equipment.find({"status": "installed"}).sort([("created_at", 1), ("_id", 1)]):
        eq_groups.setdefault((e["account_key"], e["competitor_id"], e["model_key"]), []).append(e)
    for rows in eq_groups.values():
        if len(rows) < 2:
            continue
        keep, dups = rows[0], rows[1:]
        for d in dups:
            t = now()
            res = await db.competitor_equipment.update_one(
                {"_id": d["_id"], "status": "installed"},
                {"$set": {"status": "merged", "merged_into": keep["_id"], "removed_at": t, "updated_at": t,
                          "removed_reason": f"Duplicate of {keep['_id']}"}})
            if res.modified_count:
                await log_event(d, "removed", CLEANUP_WHO, d["qty"], 0, source="dedupe",
                                reason=f"Duplicate record merged into {keep['_id']}")
                merged_eq += 1
        top = max(r["qty"] for r in rows)
        if top != keep["qty"]:
            await set_qty(keep, top, CLEANUP_WHO, source="dedupe", reason="Duplicate records merged")
    return {"competitors": merged_cmp, "equipment": merged_eq}


# ---------- competitors (CMI-01, CMI-04) ----------

async def _unit_counts(f: dict) -> dict:
    rows = db.competitor_equipment.aggregate([
        {"$match": {**f, "status": "installed"}},
        {"$group": {"_id": "$competitor_id", "units": {"$sum": "$qty"}, "accounts": {"$addToSet": "$account_key"}}}])
    return {r["_id"]: {"units": r["units"], "accounts": len(r["accounts"])} async for r in rows}


@router.get("/competitors")
async def list_competitors(q: str | None = None, user: dict = Depends(require("intel"))):
    counts = await _unit_counts(scope_filter(user))
    items = []
    async for c in db.competitors.find(search(q, "name", "brands")).sort("name", 1).limit(200):
        d = out(c)
        d.update(counts.get(c["_id"], {"units": 0, "accounts": 0}))
        items.append(d)
    return {"items": items, "total": len(items)}


@router.post("/competitors")
async def create_competitor(body: CompetitorIn, user: dict = Depends(require("intel", "create"))):
    await _backfill_name_keys()
    if await db.competitors.find_one({"name_key": name_key(body.name)}, {"_id": 1}):
        raise HTTPException(409, "A competitor with that name already exists")
    t = now()
    doc = {"_id": new_id("cmp"), **body.model_dump(), "name_key": name_key(body.name), "created_by": actor(user),
           "created_at": t, "updated_at": t}
    try:
        await db.competitors.insert_one(doc)  # unique name_key: parallel creates of one name make one row
    except DuplicateKeyError:
        raise HTTPException(409, "A competitor with that name already exists")
    await audit.log(user, "competitor.created", "competitor", doc["_id"], after=body.model_dump())
    return out(doc)


@router.put("/competitors/{cid}")
async def update_competitor(cid: str, body: CompetitorIn, user: dict = Depends(require("intel", "edit"))):
    before = await _competitor(cid)
    await _backfill_name_keys()
    if await db.competitors.find_one({"_id": {"$ne": cid}, "name_key": name_key(body.name)}, {"_id": 1}):
        raise HTTPException(409, "A competitor with that name already exists")
    try:
        await db.competitors.update_one({"_id": cid}, {"$set": {**body.model_dump(), "name_key": name_key(body.name),
                                                                "updated_at": now()}})
    except DuplicateKeyError:
        raise HTTPException(409, "A competitor with that name already exists")
    if body.name != before["name"]:
        await db.competitor_equipment.update_many({"competitor_id": cid}, {"$set": {"competitor_name": body.name}})
    await audit.log(user, "competitor.updated", "competitor", cid,
                    before={k: before.get(k) for k in body.model_dump()}, after=body.model_dump())
    return out(await db.competitors.find_one({"_id": cid}))


@router.delete("/competitors/{cid}")
async def delete_competitor(cid: str, user: dict = Depends(require("intel", "delete"))):
    c = await _competitor(cid)
    if await db.competitor_equipment.count_documents({"competitor_id": cid}):
        raise HTTPException(409, "This competitor has installed-base records; remove those first")
    await db.competitors.delete_one({"_id": cid})
    await audit.log(user, "competitor.deleted", "competitor", cid, before={"name": c["name"]})
    return {"ok": True}


@router.get("/competitors/{cid}")
async def get_competitor(cid: str, user: dict = Depends(require("intel"))):
    c = await _competitor(cid)
    d = out(c)
    d.update((await _unit_counts(scope_filter(user))).get(cid, {"units": 0, "accounts": 0}))
    d["models"] = [out(s) async for s in db.product_specs.find({"competitor_id": cid}).sort("model", 1)]
    return d


async def analysis(cid: str, user: dict) -> dict:
    """CMI-04: strengths, weaknesses, pricing, performance and the installed units behind them, with sources."""
    c = await _competitor(cid)
    sf = scope_filter(user)
    eqs = [e async for e in db.competitor_equipment.find({**sf, "competitor_id": cid}).sort("qty", -1).limit(500)]
    installed = [e for e in eqs if e["status"] == "installed"]
    removed = [e for e in eqs if e["status"] == "removed"]
    by_country, by_model = {}, {}
    for e in installed:
        by_country[e["country"]] = by_country.get(e["country"], 0) + e["qty"]
        by_model[e["model"]] = by_model.get(e["model"], 0) + e["qty"]
    brands = [b for b in c.get("brands") or [] if b]
    tickets = []
    if brands:
        rx = {"$regex": "|".join(re.escape(b) for b in brands), "$options": "i"}
        async for t in db.tickets.find({**sf, "$or": [{"subject": rx}, {"description": rx}]},
                                       {"number": 1, "subject": 1, "customer_name": 1, "status": 1, "created_at": 1}
                                       ).sort("created_at", -1).limit(10):
            tickets.append({"id": t["_id"], "number": t.get("number"), "subject": t.get("subject"),
                            "customer_name": t.get("customer_name"), "status": t.get("status")})
    specs = [out(s) async for s in db.product_specs.find({"competitor_id": cid}).sort("model", 1)]
    since = now() - timedelta(days=180)
    events = [out(e) async for e in db.installed_base_events.find(
        {**sf, "competitor_id": cid, "at": {"$gte": since}}).sort("at", -1).limit(20)]
    sources = [{"type": "competitor", "id": cid, "label": c["name"], "link": f"/intel/competitors/{cid}"}]
    sources += [{"type": "competitor_equipment", "id": e["_id"],
                 "label": f"{e['customer_name']}: {e['qty']} x {e['brand']} {e['model']}", "link": account_link(e)}
                for e in installed[:10]]
    sources += [{"type": "ticket", "id": t["id"], "label": f"{t['number']} {t['subject']}",
                 "link": f"/service/tickets/{t['id']}"} for t in tickets[:5]]
    sources += [{"type": "product_spec", "id": s["id"], "label": f"{s['brand']} {s['model']} specs",
                 "link": f"/intel/comparison?theirs={s['model']}"} for s in specs]
    return {
        "competitor": out(c),
        "strengths": c.get("strengths") or [], "weaknesses": c.get("weaknesses") or [],
        "pricing": c.get("pricing_notes") or None,
        "performance": {"notes": c.get("performance_notes") or None, "tickets": tickets,
                        "replaced_units": sum(e["qty"] for e in removed),
                        "replaced_accounts": len({e["account_key"] for e in removed})},
        "installed": {"units": sum(e["qty"] for e in installed), "accounts": len({e["account_key"] for e in installed}),
                      "by_country": [{"country": k, "units": v} for k, v in sorted(by_country.items(), key=lambda x: -x[1])],
                      "by_model": [{"model": k, "units": v} for k, v in sorted(by_model.items(), key=lambda x: -x[1])],
                      "items": [out(e) for e in installed[:50]]},
        "specs": specs, "recent_changes": events, "sources": sources,
    }


@router.get("/competitors/{cid}/analysis")
async def get_analysis(cid: str, user: dict = Depends(require("intel"))):
    return await analysis(cid, user)


# ---------- installed base (CMI-01, CMI-02) ----------

@router.get("/competitor-equipment")
async def list_equipment(customer_code: str | None = None, country: str | None = None, brand: str | None = None,
                         competitor_id: str | None = None, status: str | None = "installed", account: str | None = None,
                         q: str | None = None, limit: int = Query(200, ge=1, le=500),
                         user: dict = Depends(require("intel"))):
    f = {**scope_filter(user), **search(q, "customer_name", "customer_code", "brand", "model", "competitor_name")}
    for k, v in (("customer_code", customer_code), ("country", country), ("competitor_id", competitor_id)):
        if v:
            f[k] = v
    if brand:
        f["brand"] = {"$regex": f"^{re.escape(brand)}$", "$options": "i"}
    if account:
        f["account_key"] = {"$in": [account, f"prospect:{account}"]}
    if status:
        f["status"] = status
    total = await db.competitor_equipment.count_documents(f)
    items = [out(e) async for e in db.competitor_equipment.find(f).sort([("customer_name", 1), ("brand", 1)]).limit(limit)]
    return {"items": items, "total": total}


async def _account_for(body: EquipmentIn, user: dict) -> dict:
    if body.customer_code:
        cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
        if not cust:
            raise HTTPException(404, "Customer not found")
        return {"customer_code": cust["code"], "customer_name": cust["name"], "company_id": cust["company_id"],
                "country": cust.get("country") or "", "prospect": False}
    if not (body.prospect_name and body.country and body.company_id):
        raise HTTPException(422, "Choose a customer, or give the prospect's name, country and the JB Elite company "
                                 "that covers it")
    ensure_company(user, body.company_id)
    if not await db.companies.find_one({"_id": body.company_id}):
        raise HTTPException(422, "Unknown company")
    return {"customer_code": None, "customer_name": body.prospect_name.strip(), "company_id": body.company_id,
            "country": body.country.upper(), "prospect": True}


@router.post("/competitor-equipment")
async def create_equipment(body: EquipmentIn, user: dict = Depends(require("intel", "create"))):
    comp = await _competitor(body.competitor_id)
    account = await _account_for(body, user)
    brand = (body.brand or (comp.get("brands") or [comp["name"]])[0]).strip()
    model = body.model.strip()
    clash = HTTPException(409, f"{account['customer_name']} already has {brand} {model} on record; change its "
                               f"quantity instead")
    if await db.competitor_equipment.find_one({
            "account_key": account_key(account["customer_code"], account["customer_name"]), "competitor_id": comp["_id"],
            "model_key": model_key(model), "status": "installed"}, {"_id": 1}):
        raise clash
    try:  # the partial unique index makes parallel adds of one model at one account produce one row
        eq = await add_equipment(account=account, competitor=comp, brand=brand, model=model, qty=body.qty,
                                 who=actor(user), note=body.note)
    except DuplicateKeyError:
        raise clash
    await audit.log(user, "competitor_equipment.added", "competitor_equipment", eq["_id"],
                    after={"account": eq["customer_name"], "brand": brand, "model": model, "qty": body.qty},
                    company_id=eq["company_id"])
    return out(eq)


async def set_qty(eq: dict, qty: int, who: dict, *, source: str = "manual", visit_id: str | None = None,
                  reason: str | None = None) -> dict | None:
    """Single conditional update on the quantity we read, so two edits can't both log the same change."""
    t = now()
    res = await db.competitor_equipment.update_one(
        {"_id": eq["_id"], "status": "installed", "qty": eq["qty"]},
        {"$set": {"qty": qty, "last_seen": t, "updated_at": t}})
    if not res.modified_count:
        return None
    return await log_event(eq, "qty_changed", who, eq["qty"], qty, source=source, visit_id=visit_id, reason=reason)


async def remove(eq: dict, who: dict, *, reason: str, replaced_by: str | None = None, source: str = "manual",
                 visit_id: str | None = None) -> dict | None:
    t = now()
    res = await db.competitor_equipment.update_one(
        {"_id": eq["_id"], "status": "installed"},
        {"$set": {"status": "removed", "removed_at": t, "removed_reason": reason, "replaced_by": replaced_by,
                  "last_seen": t, "updated_at": t}})
    if not res.modified_count:
        return None
    return await log_event(eq, "removed", who, eq["qty"], 0, source=source, visit_id=visit_id,
                           reason=reason + (f" (replaced by {replaced_by})" if replaced_by else ""))


@router.patch("/competitor-equipment/{eid}")
async def update_equipment(eid: str, body: EquipmentPatch, user: dict = Depends(require("intel", "edit"))):
    eq = await _equipment(eid, user)
    if eq["status"] != "installed":
        raise HTTPException(409, "This equipment was removed; add it again if it is back")
    if body.qty is not None and body.qty != eq["qty"]:
        if not await set_qty(eq, body.qty, actor(user)):
            raise HTTPException(409, "Someone changed this record at the same time; reload and try again")
    extra = {k: v.strip() for k, v in (("model", body.model), ("note", body.note)) if v is not None}
    if "model" in extra:
        if not extra["model"]:
            raise HTTPException(422, "Model can't be blank")
        extra["model_key"] = model_key(extra["model"])
        rename_clash = HTTPException(409, f"{eq['customer_name']} already has {eq['brand']} {extra['model']} on "
                                          f"record; change that row's quantity instead")
        if await db.competitor_equipment.find_one({"_id": {"$ne": eid}, "account_key": eq["account_key"],
                                                   "competitor_id": eq["competitor_id"], "status": "installed",
                                                   "model_key": extra["model_key"]}, {"_id": 1}):
            raise rename_clash
    if extra:
        try:
            await db.competitor_equipment.update_one({"_id": eid}, {"$set": {**extra, "updated_at": now()}})
        except DuplicateKeyError:
            raise rename_clash
    after = await db.competitor_equipment.find_one({"_id": eid})
    await audit.log(user, "competitor_equipment.updated", "competitor_equipment", eid,
                    before={k: eq.get(k) for k in ("qty", "model", "note")},
                    after={k: after.get(k) for k in ("qty", "model", "note")}, company_id=eq["company_id"])
    return out(after)


@router.post("/competitor-equipment/{eid}/remove")
async def remove_equipment(eid: str, body: RemoveIn, user: dict = Depends(require("intel", "edit"))):
    eq = await _equipment(eid, user)
    if not await remove(eq, actor(user), reason=body.reason, replaced_by=body.replaced_by):
        raise HTTPException(409, "This equipment is already removed")
    await audit.log(user, "competitor_equipment.removed", "competitor_equipment", eid, reason=body.reason,
                    after={"replaced_by": body.replaced_by}, company_id=eq["company_id"])
    return out(await db.competitor_equipment.find_one({"_id": eid}))


@router.get("/installed-base/changes")
async def changes(since: str | None = None, customer_code: str | None = None, competitor_id: str | None = None,
                  account: str | None = None, limit: int = Query(100, ge=1, le=500),
                  user: dict = Depends(require("intel"))):
    """CMI-02: adds, removals and quantity changes (default: the last 90 days)."""
    try:
        start = datetime.combine(date.fromisoformat(since), time.min, tzinfo=timezone.utc) if since \
            else now() - timedelta(days=90)
    except ValueError:
        raise HTTPException(422, "since must be a date like 2026-11-01")
    f = {**scope_filter(user), "at": {"$gte": start}}
    if customer_code:
        f["customer_code"] = customer_code
    if competitor_id:
        f["competitor_id"] = competitor_id
    if account:
        f["account_key"] = {"$in": [account, f"prospect:{account}"]}
    items = [out(e) async for e in db.installed_base_events.find(f).sort("at", -1).limit(limit)]
    return {"items": items, "since": start.date().isoformat(), "total": await db.installed_base_events.count_documents(f)}


# ---------- visit intelligence (CMI-01/02 from visits) ----------

async def _known() -> list[dict]:
    comps = [c async for c in db.competitors.find({}, {"name": 1, "brands": 1})]
    models = {}
    async for s in db.product_specs.find({"ours": False}, {"competitor_id": 1, "model": 1}):
        models.setdefault(s.get("competitor_id"), []).append(s["model"])
    return [{**c, "models": models.get(c["_id"], [])} for c in comps]


def _extract_prompt(v: dict, known: list[dict]) -> str:
    lines = ["Known competitors:"]
    lines += [f"- {c['name']}: brands {', '.join(c.get('brands') or [])}; models {', '.join(c['models']) or 'unknown'}"
              for c in known]
    lines.append(f"Customer: {v.get('customer_name')} ({v.get('customer_code')}), visit {v.get('number')}")
    text = "\n\n".join(x for x in (v.get("transcript"), v.get("notes")) if x)
    return "\n".join(lines) + "\n" + safety.untrusted(text, "visit notes")


def _match_competitor(brand: str, known: list[dict]) -> dict | None:
    b = (brand or "").strip().lower()
    for c in known:
        if b and (b == c["name"].lower() or b in [x.lower() for x in c.get("brands") or []]):
            return c
    return None


async def apply_mentions(v: dict, mentions: list[dict], who: dict) -> list[dict]:
    """Record visit mentions in the installed base: add new units, change quantities, mark removals."""
    known = await _known()
    cust = await db.customers.find_one({"code": v["customer_code"]}) or {}
    account = {"customer_code": v["customer_code"], "customer_name": v.get("customer_name") or cust.get("name", ""),
               "company_id": v["company_id"], "country": v.get("country") or cust.get("country") or "", "prospect": False}
    done = []
    for m in mentions or []:
        comp = _match_competitor(m.get("brand"), known)
        if not comp:
            continue
        comp = await db.competitors.find_one({"_id": comp["_id"]})
        model = (m.get("model") or "").strip() or "Unknown model"
        brand = next((b for b in comp.get("brands") or [] if b.lower() == (m.get("brand") or "").lower()),
                     (comp.get("brands") or [comp["name"]])[0])
        mf = {"account_key": account["customer_code"], "competitor_id": comp["_id"], "status": "installed",
              "model_key": model_key(model)}
        existing = await db.competitor_equipment.find_one(mf)
        qty = m.get("qty") if isinstance(m.get("qty"), int) and m.get("qty") > 0 else None
        if m.get("status") == "removed":
            if existing and await remove(existing, who, reason=f"Reported on visit {v.get('number')}",
                                         source="visit", visit_id=v["_id"]):
                done.append({"change": "removed", "equipment_id": existing["_id"], "brand": brand, "model": model})
            continue
        if existing:
            if qty and qty != existing["qty"]:
                if await set_qty(existing, qty, who, source="visit", visit_id=v["_id"],
                                 reason=f"Reported on visit {v.get('number')}"):
                    done.append({"change": "qty_changed", "equipment_id": existing["_id"], "brand": brand,
                                 "model": model, "qty": qty})
            else:
                await db.competitor_equipment.update_one({"_id": existing["_id"]}, {"$set": {"last_seen": now()}})
                done.append({"change": "confirmed", "equipment_id": existing["_id"], "brand": brand, "model": model})
            continue
        try:
            eq = await add_equipment(account=account, competitor=comp, brand=brand, model=model, qty=qty or 1, who=who,
                                     source="visit", visit_id=v["_id"], note=(m.get("quote") or "")[:300] or None)
        except DuplicateKeyError:  # added by someone else a moment ago: treat it as confirmed
            existing = await db.competitor_equipment.find_one(mf)
            if existing:
                done.append({"change": "confirmed", "equipment_id": existing["_id"], "brand": brand, "model": model})
            continue
        done.append({"change": "added", "equipment_id": eq["_id"], "brand": brand, "model": model, "qty": eq["qty"]})
    return done


async def extract_from_visit(v: dict, user: dict) -> dict:
    """Idempotent per visit: the `competitor_extractions` row (keyed by visit id) is the claim."""
    prev = await db.competitor_extractions.find_one({"_id": v["_id"]})
    if prev:
        return out(prev)
    if not (v.get("notes") or v.get("transcript")):
        raise HTTPException(409, "This visit has no notes or transcript to read yet")
    t = now()
    claim = {"_id": v["_id"], "visit_number": v.get("number"), "customer_code": v.get("customer_code"),
             "customer_name": v.get("customer_name"), "company_id": v["company_id"], "status": "running", "at": t}
    try:
        await db.competitor_extractions.insert_one(claim)
    except DuplicateKeyError:
        return out(await db.competitor_extractions.find_one({"_id": v["_id"]}))
    known = await _known()
    data = await llm.structured("competitor_extract", EXTRACT_SYSTEM, _extract_prompt(v, known), EXTRACT_SCHEMA,
                                fast=True, company_id=v["company_id"], ref=v["_id"])
    if data is None:
        await db.competitor_extractions.delete_one({"_id": v["_id"], "status": "running"})  # let a later run retry
        raise HTTPException(502, "The AI couldn't read this visit right now; try again later")
    mentions = [m for m in data.get("mentions") or [] if _match_competitor(m.get("brand"), known)][:20]
    upd = {"mentions": mentions, "confidence": data.get("confidence"), "changes": [], "done_at": now()}
    if not mentions:
        upd["status"] = "none"
    else:
        dec = await gateway.decide("competitor_extract", confidence=data.get("confidence"),
                                   proposed={"visit_id": v["_id"], "mentions": mentions},
                                   context={"visit_id": v["_id"], "customer_code": v.get("customer_code")},
                                   company_id=v["company_id"],
                                   summary=f"Visit {v.get('number')} {v.get('customer_name')}: "
                                           f"{plural(len(mentions), 'competitor mention')}")
        upd["outcome"] = dec["outcome"]
        if dec["outcome"] == "auto":
            upd["changes"] = await apply_mentions(v, mentions, {"id": AI_USER["_id"], "name": AI_USER["name"]})
            upd["status"] = "applied"
        else:
            upd["status"] = "in_review"
            upd["review_id"] = dec.get("review_id")
    await db.competitor_extractions.update_one({"_id": v["_id"]}, {"$set": upd})
    await audit.log(AI_USER if user is AI_USER else user, "competitor.visit_extracted", "visit", v["_id"],
                    after={"status": upd["status"], "mentions": len(mentions)}, company_id=v["company_id"],
                    actor_type="ai" if user is AI_USER else "user")
    return out(await db.competitor_extractions.find_one({"_id": v["_id"]}))


@gateway.on_resolved("competitor_extract")
async def _on_review(review: dict, approved: bool, final, user: dict):
    vid = (review.get("context") or {}).get("visit_id")
    v = await db.visits.find_one({"_id": vid}) if vid else None
    if not v:
        return None
    if not approved:
        await db.competitor_extractions.update_one({"_id": vid, "status": "in_review"},
                                                   {"$set": {"status": "rejected", "done_at": now()}})
        return None
    res = await db.competitor_extractions.update_one({"_id": vid, "status": "in_review"},
                                                     {"$set": {"status": "applying"}})
    if not res.modified_count:
        return None
    mentions = (final or {}).get("mentions") if isinstance(final, dict) else None
    changes = await apply_mentions(v, mentions or [], actor(user))
    await db.competitor_extractions.update_one({"_id": vid}, {"$set": {"status": "applied", "changes": changes,
                                                                        "done_at": now()}})
    return {"changes": changes}


@router.post("/competitor-equipment/from-visit/{visit_id}")
async def from_visit(visit_id: str, user: dict = Depends(require("intel", "create"))):
    v = await db.visits.find_one({"_id": visit_id, **await visit_filter(user)})
    if not v:
        raise HTTPException(404, "Visit not found")
    if v.get("status") not in ("checked_in", "completed"):
        raise HTTPException(409, "Only visits that took place can be read for competitor equipment")
    return await extract_from_visit(v, user)


@router.get("/visit-intel")
async def visit_intel(q: str | None = None, limit: int = Query(20, ge=1, le=100), user: dict = Depends(require("intel"))):
    """Recent visits with notes or a transcript, and whether they were read for competitor equipment."""
    f = {**await visit_filter(user), "status": {"$in": ["checked_in", "completed"]},
         "$and": [{"$or": [{"notes": {"$nin": [None, ""]}}, {"transcript": {"$nin": [None, ""]}}]}]}
    if q:
        f["$and"].append(search(q, "number", "customer_name", "customer_code"))
    visits = [v async for v in db.visits.find(f, {"number": 1, "customer_code": 1, "customer_name": 1, "status": 1,
                                                   "rep": 1, "checkout_at": 1, "updated_at": 1}
                                              ).sort("updated_at", -1).limit(limit)]
    ex = {e["_id"]: e async for e in db.competitor_extractions.find({"_id": {"$in": [v["_id"] for v in visits]}})}
    items = []
    for v in visits:
        d = out(v)
        e = ex.get(v["_id"])
        d["extraction"] = {"status": e["status"], "mentions": len(e.get("mentions") or []),
                           "changes": e.get("changes") or [], "review_id": e.get("review_id")} if e else None
        items.append(d)
    return {"items": items}


async def visit_sweep() -> dict:
    """Job: read completed visits (last 30 days) not read yet. Capped per run; idempotent per visit."""
    since = now() - timedelta(days=30)
    done_ids = await db.competitor_extractions.distinct("_id", {"at": {"$gte": since - timedelta(days=1)}})
    f = {"status": "completed", "updated_at": {"$gte": since}, "_id": {"$nin": done_ids},
         "$or": [{"notes": {"$nin": [None, ""]}}, {"transcript": {"$nin": [None, ""]}}]}
    n = applied = 0
    async for v in db.visits.find(f).sort("updated_at", -1).limit(50):
        try:
            r = await extract_from_visit(v, AI_USER)
        except HTTPException:
            continue
        n += 1
        applied += r.get("status") == "applied"
    return {"visits": n, "applied": applied}


jobs.register("competitor_visit_sweep", visit_sweep, hour=19, minute=15,
              description="Record competitor equipment mentioned in completed visit notes (CMI-01/02)")


# ---------- comparison sheets (CMI-03) ----------

@router.get("/product-specs")
async def list_specs(ours: bool | None = None, user: dict = Depends(require("intel"))):
    f = {} if ours is None else {"ours": ours}
    return {"items": [out(s) async for s in db.product_specs.find(f).sort([("ours", -1), ("brand", 1), ("model", 1)])],
            "fields": [{"key": k, "label": lbl, "better": b} for k, lbl, b in SPEC_FIELDS]}


def spec_rows(ours: dict, theirs: dict) -> list[dict]:
    rows = []
    for key, lbl, better in SPEC_FIELDS:
        a, b = (ours.get("specs") or {}).get(key), (theirs.get("specs") or {}).get(key)
        if a is None and b is None:
            continue
        lead = None
        if better and isinstance(a, (int, float)) and isinstance(b, (int, float)):
            lead = "equal" if a == b else ("ours" if (a > b) == (better == "higher") else "theirs")
        rows.append({"key": key, "label": lbl, "ours": a, "theirs": b, "better": lead})
    return rows


def _fmt(v):
    return "n/a" if v is None else (f"{v:,}" if isinstance(v, (int, float)) else str(v))


@router.get("/comparison")
async def comparison(ours: str, theirs: str | None = None, user: dict = Depends(require("intel"))):
    """CMI-03: spec table plus an AI summary written only from the table."""
    a = await db.product_specs.find_one({"model": ours, "ours": True})
    if not a:
        raise HTTPException(404, f"No spec sheet for our model {ours}")
    b = await db.product_specs.find_one({"model": theirs, "ours": False}) if theirs else \
        await db.product_specs.find_one({"ours": False, "counterpart": ours}, sort=[("model", 1)])
    if not b:
        raise HTTPException(404, f"No spec sheet for competitor model {theirs}" if theirs else
                                 f"No competitor model is mapped against {ours}; choose one")
    rows = spec_rows(a, b)
    facts = [f"Our model: {a['brand']} {a['model']}", f"Competitor model: {b['brand']} {b['model']}", "Spec table:"]
    facts += [f"- {r['label']}: ours {_fmt(r['ours'])}, theirs {_fmt(r['theirs'])}, better: {r['better'] or 'n/a'}"
              for r in rows]
    comp = await db.competitors.find_one({"_id": b.get("competitor_id")}) if b.get("competitor_id") else None
    if comp:
        facts += [f"Competitor weakness: {w}" for w in (comp.get("weaknesses") or [])[:3]]
    res = await llm.structured("comparison_summary", COMPARE_SYSTEM, "\n".join(facts), COMPARE_SCHEMA, fast=True,
                               ref=f"{a['model']}:{b['model']}")
    sources = [{"type": "product_spec", "id": s["_id"], "label": f"{s['brand']} {s['model']} spec sheet",
                "link": f"/intel/comparison?ours={a['model']}&theirs={b['model']}"} for s in (a, b)]
    if comp:
        sources.append({"type": "competitor", "id": comp["_id"], "label": comp["name"],
                        "link": f"/intel/competitors/{comp['_id']}"})
    return {"ours": out(a), "theirs": out(b), "rows": rows, "placeholder": bool(a.get("placeholder") or b.get("placeholder")),
            "summary": (res or {}).get("summary") or "The AI summary is unavailable; the table above is current.",
            "advantages": (res or {}).get("advantages") or [], "disadvantages": (res or {}).get("disadvantages") or [],
            "talking_points": (res or {}).get("talking_points") or [], "ai_ok": res is not None, "sources": sources}


# ---------- targets (CMI-07) and the CEO seam ----------

async def _list_prices_php() -> dict:
    """Our models' list price in PHP minor units (from the spec sheet's list_price_usd)."""
    php = PhpConverter()
    prices = {}
    async for s in db.product_specs.find({"ours": True}, {"model": 1, "list_price_usd": 1}):
        if s.get("list_price_usd"):
            prices[s["model"]] = await php(int(s["list_price_usd"] * 100), "USD")
    return prices


async def rank_targets(f: dict, limit: int = 50) -> list[dict]:
    """CMI-07: rank competitor accounts by units, age, movement, visit and market evidence. Deterministic."""
    w = {**DEFAULT_TARGET_WEIGHTS, **((await get("market_feed", {}) or {}).get("target_weights") or {})}
    t = now()
    recent = t - timedelta(days=int(w["recent_days"]))
    accounts: dict[str, dict] = {}
    async for e in db.competitor_equipment.find({**f, "status": "installed"}).limit(5000):
        a = accounts.setdefault(e["account_key"], {
            "account_key": e["account_key"], "customer_code": e.get("customer_code"),
            "customer_name": e["customer_name"], "prospect": bool(e.get("prospect")), "company_id": e["company_id"],
            "country": e["country"], "units": 0, "lines": [], "first_seen": e["first_seen"], "visit_ids": set(),
            "competitors": {}})
        a["units"] += e["qty"]
        a["lines"].append(e)
        a["first_seen"] = min(a["first_seen"], e["first_seen"])
        a["competitors"][e["competitor_id"]] = e["competitor_name"]
        if e.get("visit_id"):
            a["visit_ids"].add(e["visit_id"])
    if not accounts:
        return []
    moved = {r["_id"]: r["n"] async for r in db.installed_base_events.aggregate([
        {"$match": {"account_key": {"$in": list(accounts)}, "at": {"$gte": recent}, "kind": {"$ne": "added"}}},
        {"$group": {"_id": "$account_key", "n": {"$sum": 1}}}])}
    added_recent = {r["_id"]: r["n"] async for r in db.installed_base_events.aggregate([
        {"$match": {"account_key": {"$in": list(accounts)}, "at": {"$gte": recent}, "kind": "added",
                    "source": {"$ne": "manual"}}},
        {"$group": {"_id": "$account_key", "n": {"$sum": 1}}}])}
    names = [a["customer_name"] for a in accounts.values()]
    signals = {}
    async for s in db.market_signals.find({"company": {"$in": names}}).sort("at", -1):
        signals.setdefault(s["company"], s)
    comps = {c["_id"]: c async for c in db.competitors.find({"_id": {"$in": list({k for a in accounts.values()
                                                                                    for k in a["competitors"]})}})}
    counterparts = {s["model"]: s.get("counterpart") async for s in db.product_specs.find({"ours": False})}
    prices = await _list_prices_php()
    out_rows = []
    for a in accounts.values():
        years = max(0.0, (t - a["first_seen"]).days / 365.0)
        score, reasons = 0, []
        u = min(a["units"] * w["per_unit"], w["units_cap"])
        score += u
        reasons.append(f"{plural(a['units'], 'competitor unit')} installed")
        age = min(int(years * w["per_year_installed"]), w["age_cap"])
        if age:
            score += age
            reasons.append(f"oldest unit on record for {years:.1f} years")
        if not a["prospect"]:
            score += w["existing_customer"]
            reasons.append("existing JB Elite customer")
        if moved.get(a["account_key"]) or added_recent.get(a["account_key"]):
            score += w["recent_change"]
            reasons.append("installed base changed recently")
        if a["visit_ids"]:
            score += w["seen_on_visit"]
            reasons.append("confirmed on a sales visit")
        sig = signals.get(a["customer_name"])
        if sig:
            score += w["market_signal"]
            reasons.append(f"market news: {sig['title']}")
        weak = [x for cid in a["competitors"] for x in (comps.get(cid, {}).get("weaknesses") or [])]
        if weak:
            score += w["competitor_weakness"]
        lines = sorted(a["lines"], key=lambda e: (-e["qty"], e["first_seen"]))
        top = lines[0]
        ours = counterparts.get(top["model"])
        est = sum(prices.get(counterparts.get(e["model"]) or "", 0) * e["qty"] for e in lines)
        plan = []
        if a["prospect"]:
            plan.append(f"Introduce JB Elite to {a['customer_name']} and confirm the {a['units']} competitor units")
        else:
            plan.append(f"Book a visit with {a['customer_name']} to confirm the age and condition of the "
                        f"{top['qty']} {top['brand']} {top['model']} {'unit' if top['qty'] == 1 else 'units'}")
        if ours:
            plan.append(f"Share the {ours} vs {top['model']} comparison sheet")
        plan.append(f"Offer a trade-in on the oldest {top['brand']} units" if years >= w["trade_in_years"]
                    else f"Offer a pilot {ours or 'JB Elite'} unit on one line")
        if weak:
            plan.append(f"Lead with their pain point: {weak[0].rstrip('.')}")
        if not a["prospect"]:
            plan.append("Propose a service contract that covers the mixed fleet")
        sources = [{"type": "competitor_equipment", "id": e["_id"],
                    "label": f"{e['qty']} x {e['brand']} {e['model']}", "link": account_link(e)} for e in lines[:5]]
        sources += [{"type": "visit", "id": vid, "label": "Visit notes", "link": f"/field/visits/{vid}"}
                    for vid in sorted(a["visit_ids"])[:3]]
        if sig:
            sources.append({"type": "market_signal", "id": sig["_id"], "label": sig["title"],
                            "link": f"/intel/markets?signal={sig['_id']}"})
        out_rows.append({
            "account_key": a["account_key"], "customer_code": a["customer_code"], "customer_name": a["customer_name"],
            "prospect": a["prospect"], "company_id": a["company_id"], "country": a["country"], "units": a["units"],
            "competitors": sorted(a["competitors"].values()), "brand": top["brand"], "model": top["model"],
            "models": sorted({f"{e['brand']} {e['model']}" for e in lines}), "our_model": ours,
            "years_installed": round(years, 1), "score": score, "reasons": reasons, "plan": plan,
            "est_value_php_minor": est, "link": account_link(top), "sources": sources})
    out_rows.sort(key=lambda r: (-r["score"], -r["units"], r["customer_name"]))
    for i, r in enumerate(out_rows, 1):
        r["rank"] = i
    return out_rows[:limit]


@router.get("/targets")
async def targets(country: str | None = None, competitor_id: str | None = None, company_id: str | None = None,
                  limit: int = Query(25, ge=1, le=100), user: dict = Depends(require("intel"))):
    f = scope_filter(user)
    if country:
        f["country"] = country
    if competitor_id:
        f["competitor_id"] = competitor_id
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    items = await rank_targets(f, limit)
    w = {**DEFAULT_TARGET_WEIGHTS, **((await get("market_feed", {}) or {}).get("target_weights") or {})}
    return {"items": items, "weights": w, "placeholder": True}


def _scope_filter(scope: dict | None) -> dict:
    scope = scope or {}
    f = scope_filter(scope) if "company_ids" in scope else {}
    if scope.get("company_id"):
        f["company_id"] = scope["company_id"]
    if scope.get("country"):
        f["country"] = scope["country"]
    return f


async def opportunity_summary(scope: dict | None = None) -> dict:
    """CEO-04 seam (Agent D reads it). `scope` may be a user (its `company_ids` limit the data) and/or filters
    `{company_id, country}`. Returns {accounts, units, top:[{customer_code, customer_name, country, competitor, brand,
    model, units, score, est_value_php_minor, reason, link}]}; empty values until competitor data exists."""
    try:
        ranked = await rank_targets(_scope_filter(scope), limit=500)
    except Exception:  # the CEO view must not fail because of this panel
        return {"accounts": 0, "units": 0, "top": []}
    top = [{"customer_code": r["customer_code"], "customer_name": r["customer_name"], "country": r["country"],
            "competitor": ", ".join(r["competitors"]), "brand": r["brand"], "model": r["model"], "units": r["units"],
            "score": r["score"], "est_value_php_minor": r["est_value_php_minor"], "reason": "; ".join(r["reasons"][:3]),
            "link": r["link"]} for r in ranked[:5]]
    return {"accounts": len(ranked), "units": sum(r["units"] for r in ranked), "top": top}
