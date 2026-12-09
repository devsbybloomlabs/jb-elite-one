"""Sales forecasting (FCT-01..05, FCT-07, FCT-08, SAL-13). Mounted under /api/intel by modules/intel/router.py.

The forecast is computed live, so new visit signals, stage changes and POs move it straight away (FCT-07):
- actual      = non-cancelled sales orders with `po_date` in the period (full value in every scenario)
- pipeline    = open opportunities whose predicted PO date falls in the period x probability of closing
- signals     = open visit forecast signals (`forecast_signals.period_start` in the period) x `signal_probability`
Scenarios (FCT-04) from `forecast_policy.scenarios`: best scales probabilities up (capped at 100%, leads optional),
worst keeps only deals at or above `min_probability` and scales them down.
Method (FCT-08): `weighted_pipeline` (stage probability) until closed won+lost deals reach `ai_switch_min_closed`, then
`history` (stage probability adjusted by the customer's and the rep's win rates and the deal's age).
Money is PHP minor units throughout (converted at today's BSP rate). All rules are PLACEHOLDER (modules/intel/rules.py).
"""

import hashlib
import re
import statistics
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from app.ai import gateway, llm
from app.core import audit, jobs
from app.core.dates import day_words, local_today, plural
from app.core.db import db
from app.core.export import Dataset, register, to_csv, to_xlsx
from app.core.ids import new_id, now
from app.core.rbac import can, require, scope_filter
from app.modules.common import actor, AI_USER, PhpConverter
from app.modules.field.common import DEFAULT_TARGETS
from app.modules.intel import catalog
from app.modules.intel.rules import DEFAULT_FORECAST
from app.rules import get

router = APIRouter(prefix="/forecast", tags=["intel"])

register(Dataset("forecast_snapshots", "Forecast snapshots", "forecast_snapshots", "intel",
                 [("period", "Period"), ("start", "Start"), ("end", "End"), ("dimension", "Scope"),
                  ("actual_minor", "Actual", "money"), ("most_likely_minor", "Most likely", "money"),
                  ("best_minor", "Best", "money"), ("worst_minor", "Worst", "money"), ("method", "Method"),
                  ("at", "Taken", "date")], sort=[("at", -1)]))

OPEN_STAGES = ["lead", "rfq", "quoted"]
PERIODS = ("week", "month", "quarter", "year")
DIMENSIONS = ("customer", "product_line", "supplier", "rep", "country")
MONTHS = {"week": 12 / 52, "month": 1, "quarter": 3, "year": 12}
SMOOTHING = 5  # pseudo-deals pulling a small customer/rep history toward the overall win rate
COUNTRIES = {"PH": "Philippines", "TH": "Thailand", "SG": "Singapore", "US": "United States"}


def opp_link(opp_id: str) -> str:
    """Frontend path for an opportunity citation (the deals tab focuses that deal; there is no opportunity page)."""
    return f"/intel/deals?opp={opp_id}"


# ---------- periods (FCT-01) ----------

def period_bounds(period: str = "month", start: str | None = None) -> tuple[str, str]:
    """Period containing `start` (default today) -> (first day, day after the last), ISO dates."""
    if period not in PERIODS:
        raise ValueError(f"period must be one of {', '.join(PERIODS)}")
    try:
        d = date.fromisoformat(start) if start else local_today()
    except ValueError:
        raise ValueError("start must be a date like 2026-12-01")
    if period == "week":
        s = d - timedelta(days=d.weekday())
        return s.isoformat(), (s + timedelta(days=7)).isoformat()
    if period == "month":
        s, months = date(d.year, d.month, 1), 1
    elif period == "quarter":
        s, months = date(d.year, 3 * ((d.month - 1) // 3) + 1, 1), 3
    else:
        s, months = date(d.year, 1, 1), 12
    m = s.month - 1 + months
    return s.isoformat(), date(s.year + m // 12, m % 12 + 1, 1).isoformat()


def _months_between(start: str, end: str) -> float:
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    if s.day == 1 and e.day == 1:
        return (e.year - s.year) * 12 + e.month - s.month
    return round((e - s).days / 7 * MONTHS["week"], 4)  # weeks or arbitrary ranges


async def policy() -> dict:
    p = {**DEFAULT_FORECAST, **(await get("forecast_policy", DEFAULT_FORECAST) or {})}
    sc = p.get("scenarios") or {}
    p["scenarios"] = {"best": {**DEFAULT_FORECAST["scenarios"]["best"], **(sc.get("best") or {})},
                      "worst": {**DEFAULT_FORECAST["scenarios"]["worst"], **(sc.get("worst") or {})}}
    p["stage_probability"] = {**DEFAULT_FORECAST["stage_probability"], **(p.get("stage_probability") or {})}
    p["default_cycle_days"] = {**DEFAULT_FORECAST["default_cycle_days"], **(p.get("default_cycle_days") or {})}
    return p


async def rep_only(user: dict) -> bool:
    """Sales reps see their own forecast rows only; managers, the CEO and other intel viewers see their companies."""
    return "sales_rep" in (user.get("role_ids") or []) and not await can(user, "intel", "approve")


# ---------- closed-deal history and the probability model (FCT-03, FCT-08) ----------

# Base rates come from one fixed population (every company's closed deals), never the viewer's scope, so a rep, the
# manager and the CEO see the same probability for the same deal. Row visibility stays scoped in `compute`.
HISTORY_POPULATION: dict = {}


async def history(sf: dict) -> dict:
    won = lost = 0
    cycles = []
    by_customer: dict[str, list[int]] = {}
    by_rep: dict[str, list[int]] = {}
    async for o in db.opportunities.find({**sf, "stage": {"$in": ["won", "lost"]}},
                                         {"stage": 1, "customer_code": 1, "owner.id": 1, "created_at": 1,
                                          "stage_changed_at": 1}):
        w = o["stage"] == "won"
        for key, bucket in ((o.get("customer_code"), by_customer), (((o.get("owner") or {}).get("id")), by_rep)):
            if key:
                b = bucket.setdefault(key, [0, 0])
                b[0 if w else 1] += 1
        if w and o.get("created_at") and o.get("stage_changed_at"):
            days = (o["stage_changed_at"] - o["created_at"]).days
            if days >= 1:  # same-day wins (quick re-orders, test data) say nothing about the sales cycle
                cycles.append(days)
        won, lost = won + w, lost + (not w)
    return {"won": won, "lost": lost, "closed": won + lost,
            "overall": (won / (won + lost)) if won + lost else None,
            "by_customer": by_customer, "by_rep": by_rep,
            "median_cycle_days": int(statistics.median(cycles)) if len(cycles) >= 5 else None}


def _rate(wl: list[int] | None, overall: float) -> tuple[float, int]:
    w, l_ = wl or (0, 0)
    return (w + overall * SMOOTHING) / (w + l_ + SMOOTHING), w + l_


def _aware(v):
    if isinstance(v, datetime) and v.tzinfo is None:
        return v.replace(tzinfo=timezone.utc)
    return v


# Stage keys in the words the pipeline board uses (sales/pipeline.STAGES).
STAGE_WORDS = {"lead": "Lead", "rfq": "RFQ received", "quoted": "Quoted", "won": "PO received", "lost": "Lost"}


def score(opp: dict, pol: dict, hist: dict, method: str, today: date) -> dict:
    """Probability of closing, predicted PO date and the drivers behind both."""
    stage = opp["stage"]
    base = float(pol["stage_probability"].get(stage, 0))
    p = base
    drivers = [{"factor": "stage", "label": f"Stage {STAGE_WORDS.get(stage, stage)}: {round(base * 100)}% base probability",
                "effect": round(base, 3)}]
    created = _aware(opp.get("created_at")) or now()
    age = max(0, (now() - created).days)
    cycle = int(pol["default_cycle_days"].get(stage, 60))
    if method == "history" and hist["overall"]:
        overall = hist["overall"]
        for factor, key, bucket, who in (("customer", opp.get("customer_code"), hist["by_customer"], "Customer"),
                                         ("rep", (opp.get("owner") or {}).get("id"), hist["by_rep"], "Rep")):
            rate, n = _rate(bucket.get(key), overall)
            mult = max(0.5, min(1.5, rate / overall))
            p *= mult
            drivers.append({"factor": factor, "effect": round(mult, 2),
                            "label": f"{who} win rate {round(rate * 100)}% over {plural(n, 'closed deal')} "
                                     f"vs {round(overall * 100)}% overall (x{mult:.2f})"})
        if hist["median_cycle_days"]:
            cycle = hist["median_cycle_days"]
        if age > 2 * max(cycle, 1):
            p *= 0.7
            drivers.append({"factor": "age", "effect": 0.7,
                            "label": f"Open {age} days, more than twice the usual {cycle}-day cycle (x0.70)"})
        else:
            drivers.append({"factor": "age", "effect": 1.0, "label": f"Open {age} days, within the usual {cycle}-day cycle"})
    p = round(max(0.01, min(0.95, p)), 3) if method == "history" else round(base, 3)
    if opp.get("expected_close"):
        predicted = opp["expected_close"]
        drivers.append({"factor": "timing", "effect": None, "label": f"Expected close set to {day_words(predicted)}"})
    else:
        predicted = (created.date() + timedelta(days=cycle)).isoformat()
        drivers.append({"factor": "timing", "effect": None,
                        "label": f"No expected close: created {day_words(created.date())} + {cycle}-day "
                                 f"{'median' if method == 'history' and hist['median_cycle_days'] else STAGE_WORDS.get(stage, stage)} cycle"})
    if predicted < today.isoformat():
        drivers.append({"factor": "timing", "effect": None,
                        "label": f"Predicted date {day_words(predicted)} has passed; counted as closing now"})
        predicted = today.isoformat()
    return {"probability": p, "predicted_po_date": predicted, "drivers": drivers}


async def method_for(sf: dict, pol: dict | None = None, hist: dict | None = None) -> tuple[str, dict]:
    pol = pol or await policy()
    hist = hist or await history(sf)
    m = "history" if hist["closed"] >= int(pol["ai_switch_min_closed"]) else "weighted_pipeline"
    return m, hist


# ---------- the live forecast ----------

async def _split(items: list[dict] | None, php_total: int) -> list[tuple[dict, int]]:
    """Value split by line: (sku info, PHP minor) per item, priced from the list; no items -> 'unspecified'."""
    parts = []
    for it in items or []:
        info = await catalog.sku_info(it.get("sku") or "")
        parts.append((info, await catalog.price_php(info["sku"]) * int(it.get("qty") or 1)))
    priced = sum(v for _, v in parts)
    if not parts or priced <= 0:
        return [({"sku": None, "category": catalog.UNSPECIFIED, "supplier_code": None, "supplier_name": None},
                 php_total)]
    out, left = [], php_total
    for i, (info, v) in enumerate(parts):
        share = left if i == len(parts) - 1 else int(php_total * v / priced)
        left -= share
        out.append((info, share))
    return out


class _Ctx:
    def __init__(self, user: dict, filters: dict):
        self.user, self.filters = user, filters
        self.php = PhpConverter()
        self.customers: dict[str, dict] = {}
        self.owner_by_email: dict[str, dict] = {}

    async def load_customers(self, codes: set[str]):
        need = [c for c in codes if c and c not in self.customers]
        if need:
            async for c in db.customers.find({"code": {"$in": need}},
                                             {"code": 1, "name": 1, "country": 1, "company_id": 1,
                                              "account_owner_email": 1}):
                self.customers[c["code"]] = c
        emails = {c.get("account_owner_email") for c in self.customers.values()} - set(self.owner_by_email) - {None}
        if emails:
            async for u in db.users.find({"email": {"$in": list(emails)}}, {"name": 1, "email": 1}):
                self.owner_by_email[u["email"]] = actor(u)

    def owner_of(self, code: str) -> dict | None:
        c = self.customers.get(code) or {}
        return self.owner_by_email.get(c.get("account_owner_email"))


def _key(dimension: str, ctx: _Ctx, rec: dict, part: dict) -> tuple[str, str]:
    cust = ctx.customers.get(rec["customer_code"]) or {}
    if dimension == "customer":
        return rec["customer_code"], rec.get("customer_name") or cust.get("name") or rec["customer_code"]
    if dimension == "product_line":
        cat = part.get("category") or catalog.UNSPECIFIED
        return cat, cat.replace("_", " ").capitalize()
    if dimension == "supplier":
        code = part.get("supplier_code")
        return (code, part.get("supplier_name") or code) if code else (catalog.UNSPECIFIED, "Unspecified")
    if dimension == "rep":
        rep = rec.get("rep") or {}
        return (rep["id"], rep.get("name") or rep["id"]) if rep.get("id") else ("unassigned", "Unassigned")
    if dimension == "country":
        c = cust.get("country") or "?"
        return c, COUNTRIES.get(c, c)
    return "total", "Total"


def _part_ok(filters: dict, part: dict) -> bool:
    if filters.get("product_line") and (part.get("category") or catalog.UNSPECIFIED) != filters["product_line"]:
        return False
    if filters.get("supplier") and part.get("supplier_code") != filters["supplier"]:
        return False
    return True


def _rec_ok(ctx: _Ctx, rec: dict, me: str | None) -> bool:
    f = ctx.filters
    cust = ctx.customers.get(rec["customer_code"]) or {}
    if f.get("country") and cust.get("country") != f["country"]:
        return False
    if f.get("customer_code") and rec["customer_code"] != f["customer_code"]:
        return False
    rep_id = (rec.get("rep") or {}).get("id")
    if f.get("rep_id") and rep_id != f["rep_id"]:
        return False
    if me and rep_id != me:
        return False
    return True


async def _targets(user: dict, start: str, end: str, filters: dict, me: str | None) -> dict[str, dict]:
    """Per rep target for the period (sales_targets rule, PLACEHOLDER), scoped like the forecast."""
    tgt = {**DEFAULT_TARGETS, **(await get("sales_targets", DEFAULT_TARGETS) or {})}
    months = _months_between(start, end)
    q: dict = {"role_ids": "sales_rep", "active": True}
    companies = user.get("company_ids") or []
    if "*" not in companies:
        q["company_ids"] = {"$in": companies + ["*"]}
    if filters.get("company_id"):
        q["company_ids"] = {"$in": [filters["company_id"], "*"]}
    if me:
        q["_id"] = me
    elif filters.get("rep_id"):
        q["_id"] = filters["rep_id"]
    out = {}
    async for u in db.users.find(q, {"name": 1, "company_ids": 1}):
        monthly = int((tgt.get("by_user") or {}).get(u["_id"], tgt["monthly_php_minor"]))
        out[u["_id"]] = {"name": u["name"], "target_minor": int(monthly * months), "company_ids": u.get("company_ids")}
    return out


async def compute(user: dict, start: str, end: str, dimension: str = "total", filters: dict | None = None,
                  with_deals: bool = False) -> dict:
    filters = {k: v for k, v in (filters or {}).items() if v}
    pol = await policy()
    sf = scope_filter(user)
    if filters.get("company_id"):
        allowed = "company_id" not in sf or filters["company_id"] in sf["company_id"]["$in"]
        sf = {**sf, "company_id": filters["company_id"] if allowed else "__none__"}
    me = user["_id"] if await rep_only(user) else None
    method, hist = await method_for(HISTORY_POPULATION, pol, None)
    today = local_today()
    ctx = _Ctx(user, filters)
    sc_best, sc_worst = pol["scenarios"]["best"], pol["scenarios"]["worst"]

    sos = [s async for s in db.sales_orders.find(
        {**sf, "status": {"$ne": "cancelled"}, "po_date": {"$gte": start, "$lt": end}},
        {"customer_code": 1, "customer_name": 1, "lines.sku": 1, "lines.qty": 1, "lines.category": 1,
         "lines.line_total_minor": 1, "total_minor": 1, "currency": 1, "deal.rep": 1, "opportunity_id": 1,
         "number": 1, "po_date": 1})]
    opps = [o async for o in db.opportunities.find(
        {**sf, "stage": {"$in": OPEN_STAGES}},
        {"number": 1, "title": 1, "customer_code": 1, "customer_name": 1, "stage": 1, "value_minor": 1,
         "currency": 1, "expected_close": 1, "created_at": 1, "owner": 1, "rfq.items": 1, "forecast_items": 1,
         "company_id": 1, "source": 1})]
    signals = [s async for s in db.forecast_signals.find(
        {**sf, "status": "open", "period_start": {"$gte": start, "$lt": end}},
        {"customer_code": 1, "customer_name": 1, "rep": 1, "items": 1, "value_minor": 1, "currency": 1,
         "visit_id": 1, "visit_number": 1, "period_start": 1})]
    opp_owner = {}
    so_opp_ids = [s["opportunity_id"] for s in sos if s.get("opportunity_id") and not (s.get("deal") or {}).get("rep")]
    if so_opp_ids:
        async for o in db.opportunities.find({"_id": {"$in": so_opp_ids}}, {"owner": 1}):
            opp_owner[o["_id"]] = o.get("owner")
    await ctx.load_customers({x["customer_code"] for x in sos + opps + signals})

    rows: dict[str, dict] = {}

    def row(key: str, label: str) -> dict:
        return rows.setdefault(key, {"key": key, "label": label, "actual_minor": 0, "weighted_minor": 0,
                                     "pipeline_minor": 0, "best_pipeline_minor": 0, "worst_pipeline_minor": 0,
                                     "_opps": set(), "_signals": set(), "_orders": set()})

    for so in sos:
        rec = {"customer_code": so["customer_code"], "customer_name": so.get("customer_name"),
               "rep": (so.get("deal") or {}).get("rep") or opp_owner.get(so.get("opportunity_id"))
               or ctx.owner_of(so["customer_code"])}
        if not _rec_ok(ctx, rec, me):
            continue
        total = await ctx.php(so.get("total_minor"), so.get("currency"))
        lines = so.get("lines") or []
        line_sum = sum(ln.get("line_total_minor") or 0 for ln in lines)
        parts = []
        if lines and line_sum > 0:
            left = total
            for i, ln in enumerate(lines):
                info = await catalog.sku_info(ln.get("sku") or "")
                info = {**info, "category": ln.get("category") or info["category"]}
                share = left if i == len(lines) - 1 else int(total * (ln.get("line_total_minor") or 0) / line_sum)
                left -= share
                parts.append((info, share))
        else:
            parts = [({"category": catalog.UNSPECIFIED, "supplier_code": None}, total)]
        for info, v in parts:
            if not _part_ok(filters, info):
                continue
            r = row(*_key(dimension, ctx, rec, info))
            r["actual_minor"] += v
            r["_orders"].add(so["_id"])

    deals = []
    for o in opps:
        rec = {"customer_code": o["customer_code"], "customer_name": o.get("customer_name"), "rep": o.get("owner")}
        if not _rec_ok(ctx, rec, me):
            continue
        s = score(o, pol, hist, method, today)
        value = await ctx.php(o.get("value_minor"), o.get("currency"))
        items = ((o.get("rfq") or {}).get("items")) or o.get("forecast_items")
        if not value and items:
            value = sum([await catalog.price_php(i["sku"]) * int(i.get("qty") or 1) for i in items])
        p = s["probability"]
        best_p = 0 if (o["stage"] == "lead" and not sc_best.get("include_leads", True)) else \
            min(1.0, p * float(sc_best["probability_factor"]))
        worst_p = p * float(sc_worst["probability_factor"]) if p >= float(sc_worst.get("min_probability", 0)) else 0
        if with_deals:
            deals.append({"id": o["_id"], "number": o.get("number"), "title": o.get("title"),
                          "customer": {"code": o["customer_code"], "name": o.get("customer_name")},
                          "rep": o.get("owner"), "stage": o["stage"], "value_minor": value, "currency": "PHP",
                          "probability": p, "expected_value_minor": int(value * p),
                          "predicted_po_date": s["predicted_po_date"], "drivers": s["drivers"],
                          "in_period": start <= s["predicted_po_date"] < end, "link": opp_link(o["_id"]),
                          "company_id": o.get("company_id")})
        if not (start <= s["predicted_po_date"] < end):
            continue
        for info, v in await _split(items, value):
            if not _part_ok(filters, info):
                continue
            r = row(*_key(dimension, ctx, rec, info))
            r["pipeline_minor"] += v
            r["weighted_minor"] += int(v * p)
            r["best_pipeline_minor"] += int(v * best_p)
            r["worst_pipeline_minor"] += int(v * worst_p)
            r["_opps"].add(o["_id"])

    sp = float(pol["signal_probability"])
    sig_best = min(1.0, sp * float(sc_best["probability_factor"]))
    sig_worst = sp * float(sc_worst["probability_factor"]) if sp >= float(sc_worst.get("min_probability", 0)) else 0
    for sg in signals:
        rec = {"customer_code": sg["customer_code"], "customer_name": sg.get("customer_name"), "rep": sg.get("rep")}
        if not _rec_ok(ctx, rec, me):
            continue
        value = await ctx.php(sg.get("value_minor"), sg.get("currency"))
        for info, v in await _split(sg.get("items"), value):
            if not _part_ok(filters, info):
                continue
            r = row(*_key(dimension, ctx, rec, info))
            r["pipeline_minor"] += v
            r["weighted_minor"] += int(v * sp)
            r["best_pipeline_minor"] += int(v * sig_best)
            r["worst_pipeline_minor"] += int(v * sig_worst)
            r["_signals"].add(sg["_id"])

    targets = await _targets(user, start, end, filters, me)
    if dimension == "rep":
        for rid, t in targets.items():
            row(rid, t["name"])
    no_target = bool(filters.get("product_line") or filters.get("supplier") or filters.get("customer_code")
                     or filters.get("country"))
    out_rows = []
    for r in rows.values():
        tgt = targets.get(r["key"], {}).get("target_minor") if dimension == "rep" else None
        if dimension == "total" and not no_target:
            tgt = sum(t["target_minor"] for t in targets.values())
        out_rows.append({
            "key": r["key"], "label": r["label"], "actual_minor": r["actual_minor"],
            "weighted_minor": r["weighted_minor"], "pipeline_minor": r["pipeline_minor"],
            "most_likely_minor": r["actual_minor"] + r["weighted_minor"],
            "best_minor": r["actual_minor"] + r["best_pipeline_minor"],
            "worst_minor": r["actual_minor"] + r["worst_pipeline_minor"],
            "target_minor": tgt, "opportunities": len(r["_opps"]), "signals": len(r["_signals"]),
            "orders": len(r["_orders"]),
        })
    out_rows.sort(key=lambda x: (-x["most_likely_minor"], x["label"]))
    keys = ("actual_minor", "weighted_minor", "pipeline_minor", "most_likely_minor", "best_minor", "worst_minor",
            "opportunities", "signals", "orders")
    totals = {k: sum(r[k] for r in out_rows) for k in keys}
    totals["target_minor"] = None if no_target else sum(t["target_minor"] for t in targets.values())
    res = {"start": start, "end": end, "method": method, "rows": out_rows, "totals": totals,
           "closed_deals": hist["closed"], "rep_only": bool(me), "as_of": now()}
    if with_deals:
        deals.sort(key=lambda d: -d["expected_value_minor"])
        res["deals"] = deals
    return res


async def forecast_totals(user: dict, period_start: str, period_end: str, filters: dict | None = None) -> dict:
    """CEO-02 seam (Agent D reads it): PHP minor units for [period_start, period_end).
    filters: company_id, country, supplier, product_line, rep_id, customer_code (all optional). target_minor is None
    when a filter makes the per-rep targets meaningless (product line, supplier, country, customer)."""
    try:
        res = await compute(user, period_start, period_end, "total", filters)
    except Exception:  # the CEO view must not break on a forecast problem
        return {"actual_minor": 0, "most_likely_minor": 0, "best_minor": 0, "worst_minor": 0, "target_minor": None}
    t = res["totals"]
    return {"actual_minor": t["actual_minor"], "most_likely_minor": t["most_likely_minor"],
            "best_minor": t["best_minor"], "worst_minor": t["worst_minor"], "target_minor": t["target_minor"]}


def _bounds(period: str, start: str | None) -> tuple[str, str]:
    try:
        return period_bounds(period, start)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("")
async def forecast(user: dict = Depends(require("intel")), period: str = "month", start: str | None = None,
                   dimension: str = "customer", company_id: str | None = None, country: str | None = None,
                   rep_id: str | None = None, product_line: str | None = None, supplier: str | None = None):
    """FCT-01/02/04, SAL-13: the forecast for one period by one dimension, with best / most likely / worst."""
    if dimension not in DIMENSIONS:
        raise HTTPException(400, f"dimension must be one of {', '.join(DIMENSIONS)}")
    s, e = _bounds(period, start)
    res = await compute(user, s, e, dimension, {"company_id": company_id, "country": country, "rep_id": rep_id,
                                                "product_line": product_line, "supplier": supplier})
    pol = await policy()
    return {"period": period, "dimension": dimension, **res,
            "last_day": (date.fromisoformat(e) - timedelta(days=1)).isoformat(),
            "assumptions": {"stage_probability": pol["stage_probability"],
                            "signal_probability": pol["signal_probability"], "scenarios": pol["scenarios"],
                            "placeholder": True}}


@router.get("/export")
async def export_forecast(user: dict = Depends(require("intel", "export")), period: str = "month",
                          start: str | None = None, dimension: str = "customer", company_id: str | None = None,
                          country: str | None = None, format: str = Query("csv", pattern="^(csv|xlsx)$")):
    if dimension not in DIMENSIONS:
        raise HTTPException(400, f"dimension must be one of {', '.join(DIMENSIONS)}")
    s, e = _bounds(period, start)
    res = await compute(user, s, e, dimension, {"company_id": company_id, "country": country})
    rows = [{**r, "currency": "PHP"} for r in res["rows"]]
    cols = [("label", dimension.replace("_", " ").capitalize()), ("actual_minor", "Actual (PHP)", "money"),
            ("worst_minor", "Worst (PHP)", "money"), ("most_likely_minor", "Most likely (PHP)", "money"),
            ("best_minor", "Best (PHP)", "money"), ("target_minor", "Target (PHP)", "money"),
            ("pipeline_minor", "Open pipeline in period (PHP)", "money"), ("opportunities", "Deals"),
            ("signals", "Visit signals")]
    name = f"forecast-{period}-{s}-{dimension}"
    if format == "xlsx":
        return Response(to_xlsx(rows, cols, "Forecast"),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    return Response(to_csv(rows, cols), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/opportunities")
async def opportunities(user: dict = Depends(require("intel")), period: str | None = None, start: str | None = None,
                        company_id: str | None = None, country: str | None = None, rep_id: str | None = None,
                        q: str | None = None, opp: str | None = None, limit: int = Query(200, ge=1, le=1000)):
    """FCT-03: probability of closing and predicted PO date per open opportunity, with the drivers."""
    s, e = _bounds(period, start) if period else ("2000-01-01", "2999-12-31")
    res = await compute(user, s, e, "total", {"company_id": company_id, "country": country, "rep_id": rep_id},
                        with_deals=True)
    deals = res["deals"]
    if period:
        deals = [d for d in deals if d["in_period"]]
    if opp:
        deals = [d for d in deals if d["id"] == opp]
    if q:
        ql = q.strip().lower()
        deals = [d for d in deals if ql in " ".join(str(x or "") for x in (d["number"], d["title"],
                                                                             d["customer"]["name"])).lower()]
    return {"method": res["method"], "closed_deals": res["closed_deals"], "total": len(deals),
            "items": deals[:limit], "as_of": res["as_of"]}


# ---------- method and accuracy (FCT-07, FCT-08) ----------

async def accuracy_rows(user: dict, months: int = 6) -> list[dict]:
    """Closed months: the last snapshot taken for that month against the actual POs. Accuracy is a company metric:
    users limited to one company see that company's snapshots, everyone else the group total."""
    companies = [c for c in (user.get("company_ids") or []) if c != "*"]
    dim = companies[0] if len(companies) == 1 and "*" not in (user.get("company_ids") or []) else "total"
    out = []
    today = local_today()
    d = date(today.year, today.month, 1)
    for _ in range(months):
        d = (d - timedelta(days=1)).replace(day=1)
        s, e = period_bounds("month", d.isoformat())
        snap = await db.forecast_snapshots.find_one({"period": "month", "start": s, "dimension": dim}, sort=[("at", -1)])
        if not snap:
            continue
        actual = (await compute(AI_USER, s, e, "total", {} if dim == "total" else {"company_id": dim})
                  )["totals"]["actual_minor"]
        ml = snap["most_likely_minor"]
        err = round(100 * abs(ml - actual) / actual, 1) if actual else None
        out.append({"period": "month", "start": s, "end": e, "forecast_minor": ml, "best_minor": snap.get("best_minor"),
                    "worst_minor": snap.get("worst_minor"), "actual_minor": actual, "error_pct": err,
                    "accuracy_pct": round(max(0.0, 100 - err), 1) if err is not None else None,
                    "within_range": bool(snap.get("worst_minor", 0) <= actual <= snap.get("best_minor", 0)),
                    "method": snap.get("method"), "snapshot_at": snap["at"]})
    return out


@router.get("/method")
async def method(user: dict = Depends(require("intel"))):
    pol = await policy()
    m, hist = await method_for(HISTORY_POPULATION, pol)
    acc = await accuracy_rows(user)
    return {"method": m, "closed_deals": hist["closed"], "won": hist["won"], "lost": hist["lost"],
            "threshold": int(pol["ai_switch_min_closed"]),
            "win_rate_pct": round(100 * hist["overall"], 1) if hist["overall"] is not None else None,
            "median_cycle_days": hist["median_cycle_days"], "accuracy_last_periods": acc,
            "placeholder": True}


@router.get("/accuracy")
async def accuracy(user: dict = Depends(require("intel")), months: int = Query(6, ge=1, le=24)):
    rows = await accuracy_rows(user, months)
    scored = [r["accuracy_pct"] for r in rows if r["accuracy_pct"] is not None]
    return {"items": rows, "average_accuracy_pct": round(sum(scored) / len(scored), 1) if scored else None}


async def snapshot() -> dict:
    """Daily (FCT-07): store this month's and this quarter's forecast, company-wide and per company."""
    t = now()
    companies = [c["_id"] async for c in db.companies.find({}, {"_id": 1})] if await db.companies.count_documents({}) \
        else ["JBE-PH", "JBE-TH", "JBE-SG"]
    n = 0
    for period in ("month", "quarter"):
        s, e = period_bounds(period)
        for dim in ["total", *companies]:
            res = await compute(AI_USER, s, e, "total", {} if dim == "total" else {"company_id": dim})
            tt = res["totals"]
            await db.forecast_snapshots.insert_one({
                "_id": new_id("fcs"), "period": period, "start": s, "end": e, "dimension": dim,
                "actual_minor": tt["actual_minor"], "most_likely_minor": tt["most_likely_minor"],
                "best_minor": tt["best_minor"], "worst_minor": tt["worst_minor"], "target_minor": tt["target_minor"],
                "method": res["method"], "currency": "PHP", "at": t})
            n += 1
    return {"snapshots": n}


jobs.register("forecast_snapshot", snapshot, description="Daily sales forecast snapshot for accuracy tracking (FCT-07)",
              hour=23, minute=40)


# ---------- shortfalls against targets (FCT-05) ----------

SHORTFALL_SYSTEM = ("You are JB Elite's sales forecasting assistant. For each rep below target, recommend at most four "
                    "concrete actions using only the deals, quotations and cross-sell candidates listed in the facts. "
                    "Copy figures and record IDs exactly; never invent any.")
SHORTFALL_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "reps": {"type": "array", "items": {"type": "object", "properties": {
            "rep_id": {"type": "string"}, "summary": {"type": "string"},
            "actions": {"type": "array", "items": {"type": "object", "properties": {
                "kind": {"type": "string", "enum": ["push_deal", "follow_up_quote", "cross_sell"]},
                "text": {"type": "string"}, "ref_type": {"type": "string"}, "ref_id": {"type": "string"},
                "label": {"type": "string"}, "link": {"type": "string"}},
                "required": ["kind", "text", "ref_type", "ref_id"]}}},
            "required": ["rep_id", "actions"]}},
        "confidence": {"type": "number"},
    },
    "required": ["reps", "confidence"],
}
_advice_cache: dict[str, dict] = {}
STALE_QUOTE_DAYS = 14  # PLACEHOLDER: a sent quotation with no PO after this long gets a follow-up


def _peso(minor: int) -> str:
    return f"PHP {minor / 100:,.0f}"


async def shortfall_facts(user: dict, period: str, start: str | None) -> dict:
    from app.modules.intel import crosssell  # avoid an import cycle at module load
    s, e = period_bounds(period, start)
    by_rep = await compute(user, s, e, "rep", {}, with_deals=True)
    deals_by_rep: dict[str, list] = {}
    for d in by_rep["deals"]:
        if d["in_period"] or d["predicted_po_date"] >= s:
            deals_by_rep.setdefault((d["rep"] or {}).get("id"), []).append(d)
    cands = (await crosssell.candidates(user))["items"]
    stale_before = now() - timedelta(days=STALE_QUOTE_DAYS)
    reps = []
    php = PhpConverter()
    for r in by_rep["rows"]:
        if r["key"] == "unassigned" or r["target_minor"] is None:
            continue
        gap = max(0, r["target_minor"] - r["most_likely_minor"])
        u = await db.users.find_one({"_id": r["key"]}, {"email": 1, "company_ids": 1})
        my_codes = [c["code"] async for c in db.customers.find(
            {**scope_filter(user), "account_owner_email": (u or {}).get("email")}, {"code": 1})] if u else []
        quotes = []
        if my_codes:
            async for qd in db.quotations.find({"customer_code": {"$in": my_codes}, "status": "sent",
                                                "sent_at": {"$lt": stale_before}},
                                               {"number": 1, "customer_name": 1, "total_minor": 1, "currency": 1,
                                                "sent_at": 1}).sort("sent_at", 1).limit(3):
                quotes.append({"id": qd["_id"], "number": qd["number"], "customer": qd["customer_name"],
                               "value_minor": await php(qd.get("total_minor"), qd.get("currency")),
                               "sent": qd["sent_at"].date().isoformat(), "link": f"/sales/quotations/{qd['_id']}"})
        reps.append({"rep_id": r["key"], "rep": r["label"], "company_ids": (u or {}).get("company_ids") or [],
                     "target_minor": r["target_minor"], "actual_minor": r["actual_minor"],
                     "most_likely_minor": r["most_likely_minor"], "best_minor": r["best_minor"],
                     "worst_minor": r["worst_minor"], "gap_minor": gap,
                     "attainment_pct": round(100 * r["most_likely_minor"] / r["target_minor"], 1)
                     if r["target_minor"] else None,
                     "deals": deals_by_rep.get(r["key"], [])[:3], "quotes": quotes,
                     "cross_sell": [c for c in cands if (c.get("rep") or {}).get("id") == r["key"]][:2]})
    by_company: dict[str, dict] = {}
    for rp in reps:
        co = next((c for c in rp["company_ids"] if c != "*"), "All")
        b = by_company.setdefault(co, {"company_id": co, "target_minor": 0, "most_likely_minor": 0, "actual_minor": 0})
        for k in ("target_minor", "most_likely_minor", "actual_minor"):
            b[k] += rp[k]
    for b in by_company.values():
        b["gap_minor"] = max(0, b["target_minor"] - b["most_likely_minor"])
    return {"start": s, "end": e, "method": by_rep["method"], "reps": reps,
            "companies": sorted(by_company.values(), key=lambda b: b["company_id"])}


def facts_text(f: dict) -> str:
    lines = [f"Period {f['start']} to {f['end']}; forecast method {f['method']}"]
    for rp in f["reps"]:
        lines.append(f"REP {rp['rep_id']} | {rp['rep']} | target {_peso(rp['target_minor'])} | most likely "
                     f"{_peso(rp['most_likely_minor'])} | gap {_peso(rp['gap_minor'])}")
        for d in rp["deals"]:
            lines.append(f"- DEAL {d['id']} | {d['number']} | {d['customer']['name']} | {_peso(d['value_minor'])} | "
                         f"{round(d['probability'] * 100)}% | {d['link']}")
        for qd in rp["quotes"]:
            lines.append(f"- QUOTE {qd['id']} | {qd['number']} | {qd['customer']} | {_peso(qd['value_minor'])} | "
                         f"sent {qd['sent']} | {qd['link']}")
        for c in rp["cross_sell"]:
            lines.append(f"- CROSS {c['key']} | {c['customer_name']} | {c['type']} | {_peso(c['est_value_minor'])} | "
                         f"/intel/cross-sell?key={c['key']}")
    return "\n".join(lines)


@router.get("/shortfalls")
async def shortfalls(user: dict = Depends(require("intel")), period: str = "month", start: str | None = None):
    try:
        f = await shortfall_facts(user, period, start)
    except ValueError as e:
        raise HTTPException(400, str(e))
    text = facts_text(f)
    key = hashlib.sha1(text.encode()).hexdigest()
    res = _advice_cache.get(key)
    if res is None and any(rp["gap_minor"] > 0 for rp in f["reps"]):
        res = await llm.structured("forecast_shortfall", SHORTFALL_SYSTEM, text, SHORTFALL_SCHEMA, fast=True,
                                   ref="forecast_shortfall")
        if res is not None:
            if len(_advice_cache) > 200:
                _advice_cache.clear()
            _advice_cache[key] = res
    advice = {r["rep_id"]: r for r in ((res or {}).get("reps") or [])}
    known = {(x_type, x["id"] if x_type != "cross_sell" else x["key"])
             for rp in f["reps"] for x_type, xs in (("opportunity", rp["deals"]), ("quotation", rp["quotes"]),
                                                    ("cross_sell", rp["cross_sell"])) for x in xs}
    for rp in f["reps"]:
        a = advice.get(rp["rep_id"]) or {}
        # keep only actions citing a record that is really in the facts (the model must not invent IDs)
        rp["actions"] = [x for x in (a.get("actions") or []) if (x.get("ref_type"), x.get("ref_id")) in known] \
            if rp["gap_minor"] > 0 else []
        rp["summary"] = a.get("summary") or ("On track for target." if rp["gap_minor"] == 0 else "")
        rp["sources"] = [{"type": x["ref_type"], "id": x["ref_id"], "label": x.get("label") or x["text"],
                          "link": x.get("link")} for x in rp["actions"]]
    return {"period": period, "start": f["start"], "end": f["end"], "method": f["method"], "reps": f["reps"],
            "companies": f["companies"], "summary": (res or {}).get("summary"), "ai_ok": res is not None or
            not any(rp["gap_minor"] > 0 for rp in f["reps"]), "confidence": (res or {}).get("confidence"),
            "placeholder": True}


REF_TYPES = ("opportunity", "quotation", "cross_sell")


class ShortfallAction(BaseModel):
    kind: str = Field(..., pattern="^(push_deal|follow_up_quote|cross_sell)$")
    text: str = Field(..., min_length=3, max_length=300)
    ref_type: str | None = Field(None, pattern="^(opportunity|quotation|cross_sell)$")
    ref_id: str | None = Field(None, max_length=120)
    link: str | None = None
    customer_code: str | None = None


class ShortfallActionsIn(BaseModel):
    rep_id: str
    actions: list[ShortfallAction] = Field(..., min_length=1, max_length=10)
    period_start: str | None = None  # first day of the forecast period the actions are for (default: this month)


def _norm_text(t: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).split())


def _claim_id(rep_id: str, period_start: str, a: dict) -> str:
    """One task per rep, recommended record (or same action text when there is no record) and period."""
    what = f"{a['ref_type']}:{a['ref_id']}" if a.get("ref_id") else f"text:{_norm_text(a['text'])}"
    return hashlib.sha1(f"{rep_id}|{period_start}|{what}".encode()).hexdigest()


async def _claim(cid: str, doc: dict) -> bool:
    """Take the claim row atomically (unique _id). A claim whose task was deleted is released once and retaken."""
    for _ in range(2):
        try:
            await db.forecast_task_claims.insert_one({"_id": cid, **doc})
            return True
        except DuplicateKeyError:
            old = await db.forecast_task_claims.find_one({"_id": cid})
            if not old or not old.get("task_id") or await db.tasks.find_one({"_id": old["task_id"]}, {"_id": 1}):
                return False
            await db.forecast_task_claims.delete_one({"_id": cid, "task_id": old["task_id"]})
    return False


async def _make_tasks(rep: dict, actions: list[dict], by: dict, company_id: str | None,
                      period_start: str | None = None) -> list[str]:
    t = now()
    ps = period_start or local_today().replace(day=1).isoformat()
    ids = []
    for a in actions:
        cid = _claim_id(rep["id"], ps, a)
        if not await _claim(cid, {"rep_id": rep["id"], "period_start": ps, "ref_type": a.get("ref_type"),
                                  "ref_id": a.get("ref_id"), "text": _norm_text(a["text"]), "task_id": None, "at": t}):
            continue  # one task per recommended record (or action text) per rep and period
        cust, co = a.get("customer_code"), company_id
        if not cust and a.get("ref_type") in ("opportunity", "quotation"):
            col = "opportunities" if a["ref_type"] == "opportunity" else "quotations"
            doc = await db[col].find_one({"_id": a["ref_id"]}, {"customer_code": 1, "company_id": 1})
            cust = (doc or {}).get("customer_code")
            co = (doc or {}).get("company_id") or company_id
        tid = new_id("tsk")
        try:
            await db.tasks.insert_one({"_id": tid, "title": a["text"][:160], "kind": "forecast", "customer_code": cust,
                                       "department": "sales", "role": "sales_rep", "assigned_to": rep,
                                       "priority": "normal", "status": "open", "due_at": t + timedelta(days=3),
                                       "company_id": co, "created_by": by, "created_at": t,
                                       "source": {"type": "forecast_shortfall", "action": a["kind"],
                                                  "ref_type": a.get("ref_type"), "ref_id": a.get("ref_id"),
                                                  "link": a.get("link"), "period_start": ps}})
        except Exception:
            await db.forecast_task_claims.delete_one({"_id": cid, "task_id": None})
            raise
        await db.forecast_task_claims.update_one({"_id": cid}, {"$set": {"task_id": tid}})
        ids.append(tid)
    return ids


async def _check_ref(user: dict, rep: dict, a: ShortfallAction) -> None:
    """The cited record must exist, be visible to the requester and belong to one of the rep's companies."""
    if bool(a.ref_type) != bool(a.ref_id):
        raise HTTPException(422, "Give both ref_type and ref_id, or neither")
    if not a.ref_id:
        return
    rep_cos = rep.get("company_ids") or []
    co_ok = (lambda co: "*" in rep_cos or co in rep_cos)
    sf = scope_filter(user)
    if a.ref_type in ("opportunity", "quotation"):
        col = "opportunities" if a.ref_type == "opportunity" else "quotations"
        doc = await db[col].find_one({"_id": a.ref_id, **sf}, {"company_id": 1})
    else:
        typ, _, ident = a.ref_id.partition(":")
        doc = None
        if typ == "replacement" and ident:
            doc = await db.installed_equipment.find_one({"serial_no": ident, **sf}, {"company_id": 1})
        elif typ in ("kit", "spares", "contract") and ident:
            doc = await db.customers.find_one({"code": ident, **sf}, {"company_id": 1})
    if not doc or not co_ok(doc.get("company_id")):
        raise HTTPException(422, f"Unknown {a.ref_type.replace('_', '-')} {a.ref_id} for this rep")


@router.post("/shortfalls/actions")
async def create_actions(body: ShortfallActionsIn, user: dict = Depends(require("intel"))):
    """FCT-05: turn recommended actions into tasks for the rep, through the AI gateway (forecast_shortfall).
    Reps (create) for themselves; managers and the CEO (approve) for any active sales rep in their companies."""
    if not (await can(user, "intel", "create") or await can(user, "intel", "approve")):
        raise HTTPException(403, "You don't have create access to intel")
    if await rep_only(user) and body.rep_id != user["_id"]:
        raise HTTPException(403, "You can only create tasks from your own forecast")
    if body.period_start:
        try:
            date.fromisoformat(body.period_start)
        except ValueError:
            raise HTTPException(422, "period_start must be a date like 2026-12-01")
    q: dict = {"_id": body.rep_id, "active": True, "role_ids": "sales_rep"}
    companies = user.get("company_ids") or []
    if "*" not in companies:
        q["company_ids"] = {"$in": companies + ["*"]}
    rep = await db.users.find_one(q, {"name": 1, "company_ids": 1})
    if not rep:
        raise HTTPException(404, "Sales rep not found in your companies")
    for a in body.actions:
        await _check_ref(user, rep, a)
    company_id = next((c for c in rep.get("company_ids") or [] if c != "*"), None)
    actions = [a.model_dump() for a in body.actions]
    decision = await gateway.decide("forecast_shortfall", confidence=0.85,
                                    proposed={"rep_id": body.rep_id, "actions": actions,
                                              "period_start": body.period_start},
                                    context={"requested_by": actor(user)}, company_id=company_id,
                                    summary=f"{plural(len(actions), 'forecast action')} for {rep['name']}")
    ids = []
    if decision["outcome"] == "auto":
        ids = await _make_tasks(actor(rep), actions, actor(user), company_id, body.period_start)
    await audit.log(user, "forecast.actions", "user", body.rep_id,
                    after={"actions": len(actions), "tasks": ids, "outcome": decision["outcome"]},
                    company_id=company_id)
    return {"outcome": decision["outcome"], "review_id": decision.get("review_id"), "task_ids": ids,
            "created": len(ids), "skipped": len(actions) - len(ids) if decision["outcome"] == "auto" else 0}


@gateway.on_resolved("forecast_shortfall")
async def _resolved(review: dict, approved: bool, final, user: dict):
    if not approved:
        return None
    p = final if isinstance(final, dict) and final.get("actions") else review["proposed"]
    rep = await db.users.find_one({"_id": p["rep_id"]}, {"name": 1})
    if not rep:
        return None
    return {"task_ids": await _make_tasks(actor(rep), p["actions"], actor(user), review.get("company_id"),
                                          p.get("period_start") or (review.get("proposed") or {}).get("period_start"))}

