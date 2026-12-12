"""Helpers shared by the field sales module (P3): distance, visit scoping, money in PHP, rule defaults."""

import math
from datetime import date

from app.core.dates import local_today
from app.core.rbac import can, scope_filter
from app.rules import validator

# Rule defaults (PLACEHOLDER until the client rulebook, input 3, arrives)
DEFAULT_RADIUS_M = 500
DEFAULT_MATCH_WINDOW_DAYS = 90
DEFAULT_TARGETS = {"monthly_php_minor": 250_000_000, "by_user": {}}  # PHP 2.5M per rep per month
DEFAULT_COMMISSION = {"rate_pct": 2.0, "windfall_multiplier": 0.5,
                      "pipeline_weights": {"lead": 0.1, "rfq": 0.25, "quoted": 0.5}}
DEFAULT_MISSED = {"top_customer_no_visit_days": 60, "open_quote_no_visit_days": 30, "equipment_due_days": 180,
                  "lapsed_order_days": 180}


def day_words(v) -> str:
    """'2027-03-10' (or a date/datetime) -> 'Mar 10, 2027' for text people read (SALES-21). Unreadable values pass through."""
    if isinstance(v, str):
        try:
            v = date.fromisoformat(v[:10])
        except ValueError:
            return v
    if isinstance(v, date):
        return f"{v.strftime('%b')} {v.day}, {v.year}"
    return str(v or "")


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres (haversine)."""
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


async def is_manager(user: dict) -> bool:
    """Field approvers (sales managers, CEO, admin) see every rep's visits in their companies."""
    return await can(user, "field", "approve")


async def visit_filter(user: dict) -> dict:
    f = scope_filter(user)
    if not await is_manager(user):
        f["rep.id"] = user["_id"]
    return f


def period_start(kind: str, today: date | None = None) -> str:
    """Start date of a forecast period named in visit minutes."""
    d = today or local_today()
    if kind == "next_month":
        return date(d.year + d.month // 12, d.month % 12 + 1, 1).isoformat()
    q0 = 3 * ((d.month - 1) // 3) + 1
    if kind == "this_quarter":
        return date(d.year, q0, 1).isoformat()
    if kind == "next_quarter":
        m = q0 + 3
        return date(d.year + (m - 1) // 12, (m - 1) % 12 + 1, 1).isoformat()
    if kind == "next_year":
        return date(d.year + 1, 1, 1).isoformat()
    return d.isoformat()


@validator("visit_checkin_radius_m")
def _v_radius(value):
    if not isinstance(value, int) or not 10 <= value <= 50_000:
        raise ValueError("Radius must be a whole number of metres between 10 and 50000")


@validator("visit_match_window_days")
def _v_window(value):
    if not isinstance(value, int) or not 1 <= value <= 730:
        raise ValueError("Match window must be between 1 and 730 days")


@validator("commission_plan")
def _v_commission(value):
    if not isinstance(value, dict):
        raise ValueError("commission_plan must be an object")
    if not 0 <= float(value.get("rate_pct", -1)) <= 100:
        raise ValueError("rate_pct must be between 0 and 100")
    if not 0 <= float(value.get("windfall_multiplier", -1)) <= 2:
        raise ValueError("windfall_multiplier must be between 0 and 2")
    for stage, w in (value.get("pipeline_weights") or {}).items():
        if not 0 <= float(w) <= 1:
            raise ValueError(f"pipeline weight for {stage} must be between 0 and 1")


@validator("sales_targets")
def _v_targets(value):
    if not isinstance(value, dict) or not isinstance(value.get("monthly_php_minor"), int) or value["monthly_php_minor"] < 0:
        raise ValueError("sales_targets needs monthly_php_minor (whole PHP minor units, 0 or more)")
    for uid, v in (value.get("by_user") or {}).items():
        if not isinstance(v, int) or v < 0:
            raise ValueError(f"target for {uid} must be whole PHP minor units")


async def insert_visit(user: dict, cust: dict, rep: dict, planned_at, purpose: str | None = None, walk_in: bool = False,
                       source: dict | None = None) -> dict:
    """Write one planned visit (the Fieldwork "Plan visit" form and the P23 itinerary both come here). The caller has
    checked the customer, the rep and the date."""
    from app.core import audit, seq
    from app.core.db import db
    from app.core.ids import new_id, now
    from app.modules.common import actor
    t = now()
    doc = {"_id": new_id("vis"), "number": await seq.next_number("VIS", cust["company_id"]),
           "company_id": cust["company_id"], "customer_code": cust["code"], "customer_name": cust["name"],
           "country": cust.get("country"), "rep": rep, "purpose": purpose, "planned_at": planned_at or t, "walk_in": walk_in,
           "status": "planned", "checkin": None, "checkout_at": None, "recording": None, "transcript": None,
           "notes": None, "minutes": None, "minutes_status": "none", "created_items": {},
           "created_by": actor(user), "created_at": t, "updated_at": t}
    if source:
        doc["source"] = source
    await db.visits.insert_one(doc)
    await audit.log(user, "visit.planned", "visit", doc["_id"], after={"customer": cust["code"], "rep": rep["name"]},
                    company_id=doc["company_id"])
    return doc
