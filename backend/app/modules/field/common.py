"""Helpers shared by the field sales module (P3): distance, visit scoping, money in PHP, rule defaults."""

import math
import re
from datetime import date

from app.core import fx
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


class PhpConverter:
    """Converts minor units to PHP minor units at today's BSP rate, one rate lookup per currency."""

    def __init__(self):
        self.rates: dict[str, float | None] = {"PHP": 1.0}

    async def __call__(self, minor: int | None, currency: str | None) -> int:
        cur = currency or "PHP"
        if cur not in self.rates:
            try:
                self.rates[cur] = (await fx.convert(10 ** 8, cur, "PHP", date.today()))["amount_minor"] / 10 ** 8
            except (LookupError, KeyError, ValueError):
                self.rates[cur] = None
        rate = self.rates[cur]
        return int(round((minor or 0) * rate)) if rate is not None else 0


def period_range(period: str | None) -> tuple[str, str, int, str]:
    """'2026-11' (month), '2026-Q4' (quarter) or '2026' (year) -> (start, end_exclusive, months, label)."""
    today = date.today()
    p = (period or f"{today.year}-{today.month:02d}").strip().upper()
    if not re.fullmatch(r"\d{4}(-(0[1-9]|1[0-2])|-Q[1-4])?", p):
        raise ValueError("period must look like 2026-11, 2026-Q4 or 2026")
    try:
        if "-Q" in p:
            y, q = int(p[:4]), int(p[-1])
            if not 1 <= q <= 4:
                raise ValueError
            start, months = date(y, 3 * (q - 1) + 1, 1), 3
        elif len(p) == 4:
            start, months = date(int(p), 1, 1), 12
        else:
            y, m = int(p[:4]), int(p[5:7])
            start, months = date(y, m, 1), 1
    except (ValueError, IndexError):
        raise ValueError("period must look like 2026-11, 2026-Q4 or 2026")
    m_end = start.month - 1 + months
    end = date(start.year + m_end // 12, m_end % 12 + 1, 1)
    return start.isoformat(), end.isoformat(), months, p


def period_start(kind: str, today: date | None = None) -> str:
    """Start date of a forecast period named in visit minutes."""
    d = today or date.today()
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
