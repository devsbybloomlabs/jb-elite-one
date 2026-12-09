"""Cross-sell opportunities (FCT-06): equipment replacement, conversion kits, spare parts and service contracts,
found from installed equipment, purchase history and service contracts. Rule `cross_sell_policy` (PLACEHOLDER).

Candidate keys are stable (`replacement:<serial>`, `kit:<customer>`, `spares:<customer>`, `contract:<customer>`) so
turning one into an opportunity is idempotent: a claim row in `cross_sell_claims` (_id = key) is taken first. A claim
only holds while its opportunity is live: once that opportunity is lost (or won more than CLAIM_WON_DAYS ago) the
claim is released and the candidate comes back."""

from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import DuplicateKeyError

from app.core import audit
from app.core.dates import day_words, local_today, plural
from app.core.db import db
from app.core.ids import now
from app.core.rbac import can, require, scope_filter
from app.modules.common import actor, ensure_company, out
from app.modules.intel import catalog
from app.modules.intel.rules import DEFAULT_CROSS_SELL
from app.modules.sales.pipeline import new_opportunity
from app.rules import get

router = APIRouter(prefix="/cross-sell", tags=["intel"])
TYPES = ("replacement", "kit", "spares", "contract")
# PLACEHOLDER defaults not in the seeded rule: kits per handler, wear parts per machine and contract value
EXTRA_DEFAULTS = {"kits_per_machine": 1, "spares_basket": {"SPR-VAC-PAD": 2, "SPR-SUCTION": 4, "SPR-BELT-TH": 1,
                                                           "PIN-POGO-38": 2},
                  "contract_value_per_machine_php_minor": 12_000_000}  # PHP 120,000 per machine per year
OPEN_STAGES = ["lead", "rfq", "quoted"]
CLAIM_WON_DAYS = 365      # a won cross-sell deal blocks the same candidate for a year (PLACEHOLDER)
CLAIM_STALE_SECONDS = 120  # a claim with no opportunity after this long is a crashed attempt and can be retaken


def _live(o: dict | None) -> bool:
    """Does this cross-sell opportunity still hold its candidate?"""
    if not o or o.get("stage") == "lost":
        return False
    if o.get("stage") == "won":
        at = o.get("stage_changed_at") or o.get("updated_at") or o.get("created_at")
        if at is not None and at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        return at is None or at >= now() - timedelta(days=CLAIM_WON_DAYS)
    return True


async def _live_opp(key: str, extra: dict | None = None) -> dict | None:
    async for o in db.opportunities.find({"cross_sell_key": key, **(extra or {})}).sort("created_at", -1):
        if _live(o):
            return o
    return None


async def policy() -> dict:
    return {**DEFAULT_CROSS_SELL, **EXTRA_DEFAULTS, **(await get("cross_sell_policy", DEFAULT_CROSS_SELL) or {})}


async def _rep_only(user: dict) -> bool:
    from app.modules.intel.forecast import rep_only
    return await rep_only(user)


async def candidates(user: dict, type_: str | None = None, company_id: str | None = None,
                     customer_code: str | None = None) -> dict:
    pol = await policy()
    today = local_today()
    cf = {**scope_filter(user), "active": {"$ne": False}}
    if company_id:
        ensure_company(user, company_id)
        cf["company_id"] = company_id
    if customer_code:
        cf["code"] = customer_code
    if await _rep_only(user):
        cf["account_owner_email"] = user.get("email") or "__none__"
    eq_by_cust: dict[str, list[dict]] = {}
    async for e in db.installed_equipment.find({**({"company_id": company_id} if company_id else scope_filter(user)),
                                                **({"customer_code": customer_code} if customer_code else {})},
                                               {"serial_no": 1, "customer_code": 1, "model": 1, "replacement_date": 1,
                                                "warranty_end": 1, "install_date": 1}):
        eq_by_cust.setdefault(e["customer_code"], []).append(e)
    if not eq_by_cust:
        return {"items": [], "total": 0, "policy": pol, "placeholder": True}
    customers = {c["code"]: c async for c in db.customers.find({**cf, "code": {"$in": list(eq_by_cust)}},
                                                               {"code": 1, "name": 1, "company_id": 1, "country": 1,
                                                                "account_owner_email": 1})}
    codes = list(customers)
    owners = {u["email"]: actor(u) async for u in db.users.find(
        {"email": {"$in": list({c.get("account_owner_email") for c in customers.values()} - {None})}},
        {"name": 1, "email": 1})}
    since_kit = (today - timedelta(days=365)).isoformat()
    since_spare = (today - timedelta(days=int(pol["spares_gap_days"]))).isoformat()
    bought: dict[str, dict] = {}
    async for r in db.sales_orders.aggregate([
            {"$match": {"customer_code": {"$in": codes}, "status": {"$ne": "cancelled"},
                        "po_date": {"$gte": min(since_kit, since_spare)}}},
            {"$unwind": "$lines"},
            {"$group": {"_id": {"c": "$customer_code", "cat": "$lines.category"}, "last": {"$max": "$po_date"}}}]):
        bought.setdefault(r["_id"]["c"], {})[r["_id"]["cat"]] = r["last"]
    contracts: dict[str, dict] = {}
    async for sc in db.service_contracts.find({"customer_code": {"$in": codes}, "status": "active",
                                               "end": {"$gte": today.isoformat()}}, {"customer_code": 1, "serials": 1}):
        c = contracts.setdefault(sc["customer_code"], {"all": False, "serials": set()})
        if not sc.get("serials"):
            c["all"] = True
        c["serials"].update(sc.get("serials") or [])
    open_keys = {}
    async for o in db.opportunities.find({"customer_code": {"$in": codes}, "cross_sell_key": {"$exists": True}},
                                         {"cross_sell_key": 1, "number": 1, "stage": 1, "stage_changed_at": 1,
                                          "updated_at": 1, "created_at": 1}).sort("created_at", 1):
        if _live(o):
            open_keys[o["cross_sell_key"]] = o
    kit_skus = [s for s, info in (await catalog._load())["skus"].items()
                if info["category"] in (pol.get("kit_categories") or ["kit"]) and s.startswith("KIT-")]
    kit_prices = sorted([await catalog.price_php(s) for s in kit_skus]) or [0]
    kit_price = kit_prices[len(kit_prices) // 2]
    spares_basket = sum([await catalog.price_php(s) * q for s, q in (pol["spares_basket"] or {}).items()])
    due_by = (today + timedelta(days=int(pol["replacement_within_days"]))).isoformat()

    items = []

    def add(key, typ, cust, reason, value, serials, items_=None):
        if type_ and typ != type_:
            return
        o = open_keys.get(key)
        items.append({"key": key, "type": typ, "customer_code": cust["code"], "customer_name": cust["name"],
                      "company_id": cust["company_id"], "country": cust.get("country"),
                      "rep": owners.get(cust.get("account_owner_email")), "reason": reason,
                      "est_value_minor": int(value), "currency": "PHP", "serials": serials,
                      "items": items_ or [],
                      "opportunity": {"id": o["_id"], "number": o["number"], "stage": o["stage"]} if o else None,
                      "sources": [{"type": "customer", "id": cust["code"], "label": cust["name"],
                                   "link": f"/sales/customers/{cust['code']}"}]
                      + [{"type": "machine", "id": s, "label": s, "link": f"/service/machines/{s}"} for s in serials]})

    for code, cust in customers.items():
        eqs = eq_by_cust.get(code, [])
        for e in eqs:
            if e.get("replacement_date") and e["replacement_date"] <= due_by:
                sku = catalog.model_sku(e.get("model"))
                when = "was due" if e["replacement_date"] < today.isoformat() else "is due"
                add(f"replacement:{e['serial_no']}", "replacement", cust,
                    f"{e.get('model') or 'Machine'} {e['serial_no']} {when} for replacement on {day_words(e['replacement_date'])}",
                    await catalog.price_php(sku) if sku else 0, [e["serial_no"]],
                    [{"sku": sku, "qty": 1}] if sku else [])
        cats = bought.get(code, {})
        n = len(eqs)
        last_kit = max([v for k, v in cats.items() if k in (pol.get("kit_categories") or ["kit"])], default=None)
        if not last_kit or last_kit < since_kit:
            add(f"kit:{code}", "kit", cust,
                f"{plural(n, 'handler')} installed and no conversion kit bought in 12 months",
                kit_price * n * int(pol["kits_per_machine"]), [e["serial_no"] for e in eqs][:5],
                [{"sku": kit_skus[0], "qty": n}] if kit_skus else [])
        last_spare = max([v for k, v in cats.items() if k in ("part", "consumable", "spare")], default=None)
        if not last_spare or last_spare < since_spare:
            add(f"spares:{code}", "spares", cust,
                f"{plural(n, 'machine')} and " + (f"no spare parts ordered since {day_words(last_spare)} " if last_spare else "no spare parts ever ordered ") +
                f"(gap rule {pol['spares_gap_days']} days)",
                spares_basket * n, [e["serial_no"] for e in eqs][:5],
                [{"sku": s, "qty": q * n} for s, q in (pol["spares_basket"] or {}).items()])
        cov = contracts.get(code) or {"all": False, "serials": set()}
        uncovered = [e["serial_no"] for e in eqs if not cov["all"] and e["serial_no"] not in cov["serials"]
                     and e.get("warranty_end") and e["warranty_end"] < today.isoformat()]
        if uncovered:
            add(f"contract:{code}", "contract", cust,
                f"{plural(len(uncovered), 'machine')} out of warranty with no active service contract",
                int(pol["contract_value_per_machine_php_minor"]) * len(uncovered), uncovered[:5])
    items.sort(key=lambda c: (c["opportunity"] is not None, -c["est_value_minor"]))
    return {"items": items, "total": len(items), "policy": {k: pol[k] for k in ("replacement_within_days",
                                                                                 "spares_gap_days")},
            "placeholder": True}


@router.get("")
async def list_candidates(user: dict = Depends(require("intel")), type: str | None = None,
                          company_id: str | None = None, customer_code: str | None = None, q: str | None = None,
                          key: str | None = None, limit: int = Query(200, ge=1, le=1000)):
    if type and type not in TYPES:
        raise HTTPException(400, f"type must be one of {', '.join(TYPES)}")
    res = await candidates(user, type, company_id, customer_code or (key.split(":", 1)[1] if key and
                                                                      not key.startswith("replacement:") else None))
    items = res["items"]
    if key:
        items = [c for c in items if c["key"] == key]
    if q:
        ql = q.strip().lower()
        items = [c for c in items if ql in f"{c['customer_name']} {c['customer_code']} {c['reason']}".lower()]
    counts = {t: sum(1 for c in res["items"] if c["type"] == t) for t in TYPES}
    return {**res, "items": items[:limit], "total": len(items), "counts": counts}


@router.post("/{key}/opportunity")
async def to_opportunity(key: str, user: dict = Depends(require("intel"))):
    """Create the opportunity for a candidate once (FCT-06); asking again returns the same opportunity."""
    if not (await can(user, "intel", "create") or await can(user, "intel", "approve")):
        raise HTTPException(403, "You don't have create access to intel")
    typ, _, ident = key.partition(":")
    if typ not in TYPES or not ident:
        raise HTTPException(400, "Unknown cross-sell candidate")
    existing = await _live_opp(key, scope_filter(user))
    if existing:
        return {"created": False, "opportunity": out(existing)}
    cust_code = ident
    if typ == "replacement":
        eq = await db.installed_equipment.find_one({"serial_no": ident, **scope_filter(user)}, {"customer_code": 1})
        if not eq:
            raise HTTPException(404, "Machine not found")
        cust_code = eq["customer_code"]
    found = [c for c in (await candidates(user, typ, customer_code=cust_code))["items"] if c["key"] == key]
    if not found:
        raise HTTPException(404, "That cross-sell candidate no longer applies")
    c = found[0]
    claim_at = now()
    for attempt in range(3):
        try:
            await db.cross_sell_claims.insert_one({"_id": key, "at": claim_at, "by": actor(user),
                                                   "opportunity_id": None})
            break
        except DuplicateKeyError:
            existing = await _live_opp(key)
            if existing:
                return {"created": False, "opportunity": out(existing)}
            old = await db.cross_sell_claims.find_one({"_id": key})
            if not old:
                continue
            at = old.get("at")
            if at is not None and at.tzinfo is None:
                at = at.replace(tzinfo=timezone.utc)
            in_flight = not old.get("opportunity_id") and at is not None and \
                (now() - at).total_seconds() < CLAIM_STALE_SECONDS
            if in_flight or attempt == 2:
                raise HTTPException(409, "That candidate is being turned into an opportunity right now; try again")
            # the claim's own opportunity may have been created after our _live_opp check above (a parallel caller
            # finished in between): never release a claim whose opportunity is still live
            if old.get("opportunity_id"):
                mine = await db.opportunities.find_one({"_id": old["opportunity_id"]})
                if mine and _live(mine):
                    return {"created": False, "opportunity": out(mine)}
            # its opportunity was lost, closed long ago or never created: release that exact claim (one caller wins)
            await db.cross_sell_claims.delete_one({"_id": key, "at": old.get("at"),
                                                   "opportunity_id": old.get("opportunity_id")})
    cust = await db.customers.find_one({"code": c["customer_code"]})
    titles = {"replacement": f"Replacement for {', '.join(c['serials'])}", "kit": "Conversion kits for installed handlers",
              "spares": "Spare parts restock", "contract": f"Service contract for {plural(len(c['serials']), 'machine')}"}
    try:
        opp = await new_opportunity(user, cust, title=titles[typ], value_minor=c["est_value_minor"], currency="PHP",
                                    source="cross_sell", owner=c.get("rep"),
                                    extra={"cross_sell_key": key, "cross_sell_type": typ, "cross_sell_reason": c["reason"],
                                           "forecast_items": c["items"]})
    except Exception:
        await db.cross_sell_claims.delete_one({"_id": key, "at": claim_at})
        raise
    await db.cross_sell_claims.update_one({"_id": key, "at": claim_at}, {"$set": {"opportunity_id": opp["_id"]}})
    await audit.log(user, "cross_sell.opportunity", "opportunity", opp["_id"], after={"key": key, "reason": c["reason"]},
                    company_id=cust["company_id"])
    return {"created": True, "opportunity": out(opp)}
