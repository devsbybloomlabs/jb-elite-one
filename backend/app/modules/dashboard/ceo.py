"""CEO-02..05: the full CEO view. Bookings, revenue, gross profit and cash against target and forecast; open
operations (quotations, POs, deliveries, delayed orders, collections, receivables, payables); performance (visit
conversion, engineers, service, machines, competitors, KPIs, commissions, country and company), all filterable by
company, country, department, supplier, product line and period.

Revenue, gross profit and cash are read from the ledger (`journal_entries`), never posted. Bookings are customer
POs (sales orders by PO date). Forecasts: bookings from the intel forecast (intel/forecast.compute, same filters;
weighted pipeline only if it raises); revenue = actual + open orders committed before the period ends; cash = cash now + receivables
due - payables due before the period ends."""

import asyncio
import logging
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query

from app.core.dates import local_today
from app.core.db import db
from app.core.rbac import can, require
from app.modules.dashboard import common as c
from app.modules.dashboard.common import Filters
from app.modules.common import PhpConverter
from app.modules.field.common import DEFAULT_TARGETS
from app.modules.finance import queries as books
from app.modules.finance.common import AP_UNPAID, DEFAULT_FINANCE_ALERTS, INVOICE_OPEN, average_rate, translate
from app.modules.inventory.stock import tier
from app.rules import get

log = logging.getLogger(__name__)
router = APIRouter(tags=["dashboard"])
DEFAULT_STAGE_P = {"lead": 0.10, "rfq": 0.30, "quoted": 0.60}


async def _safe(coro, fallback, name: str):
    """Seams owned by other modules must never take the CEO view down."""
    try:
        return await coro
    except Exception:  # noqa: BLE001 - logged, the section shows as unavailable
        log.exception("CEO view section %s failed", name)
        return fallback


def _today() -> str:
    return local_today().isoformat()


# ---------- bookings ----------

async def bookings(f: Filters, skus: dict, php: PhpConverter) -> dict:
    tot, by_co, by_cust, by_rep = 0, {}, {}, {}
    proj = {"total_minor": 1, "currency": 1, "company_id": 1, "customer_code": 1, "customer_name": 1, "deal.rep": 1}
    if f.line_filter:
        proj["lines"] = 1
    async for so in db.sales_orders.find({**c.co_match(f), "status": {"$ne": "cancelled"},
                                          "po_date": {"$gte": f.start, "$lt": f.end}}, proj):
        raw = c.lines_total(so.get("lines"), f, skus) if f.line_filter else so.get("total_minor")
        if not raw:
            continue
        v = await php(raw, so.get("currency"))
        tot += v
        by_co[so["company_id"]] = by_co.get(so["company_id"], 0) + v
        cu = by_cust.setdefault(so.get("customer_code"), {"name": so.get("customer_name"), "php_minor": 0})
        cu["php_minor"] += v
        rep = (so.get("deal") or {}).get("rep")
        if rep:
            r = by_rep.setdefault(rep["id"], {"name": rep.get("name"), "php_minor": 0})
            r["php_minor"] += v
    return {"total": tot, "by_company": by_co, "by_customer": by_cust, "by_rep": by_rep}


async def rep_targets(f: Filters) -> dict[str, dict]:
    """Per active sales rep in scope: {name, target_minor} from the `sales_targets` rule (per month x months)."""
    tgt = {**DEFAULT_TARGETS, **(await get("sales_targets", DEFAULT_TARGETS) or {})}
    q: dict = {"role_ids": "sales_rep", "active": True, "company_ids": {"$in": f.company_ids + ["*"]}}
    if f.department:
        q["department"] = f.department
    out = {}
    async for u in db.users.find(q, {"name": 1}):
        out[u["_id"]] = {"name": u.get("name"),
                         "target_minor": int((tgt.get("by_user") or {}).get(u["_id"], tgt["monthly_php_minor"])) * f.months}
    return out


async def weighted_pipeline(f: Filters, php: PhpConverter) -> int:
    """Fallback only (the intel forecast raised): open deals dated inside the period x stage probability. Deal values
    are not split by product line or supplier, so callers never use this with a line filter."""
    pol = await get("forecast_policy", {}) or {}
    probs = {**DEFAULT_STAGE_P, **(pol.get("stage_probability") or {})}
    tot = 0
    async for o in db.opportunities.find({**c.co_match(f), "stage": {"$in": c.OPEN_STAGES},
                                          "expected_close": {"$gte": f.start, "$lt": f.end}},
                                         {"value_minor": 1, "currency": 1, "stage": 1}):
        tot += int(await php(o.get("value_minor"), o.get("currency")) * float(probs.get(o["stage"], 0)))
    return tot


async def bookings_forecast(user: dict, f: Filters, actual: int, php: PhpConverter) -> dict:
    """The intel forecast with the same filters. Zero is a valid answer (nothing in the pipeline matches); the
    weighted pipeline is used only when the forecast raised, and never with a product line or supplier filter
    (it cannot split deals by line), in which case the forecast is None and the source says so."""
    from app.modules.intel import forecast  # Agent A's seam
    filters = {"company_id": f.company_id, "country": f.country, "supplier": f.supplier,
               "product_line": f.product_line}
    try:
        t = (await forecast.compute(user, f.start, f.end, "total", filters))["totals"]
        return {"forecast_minor": t["most_likely_minor"], "best_minor": t["best_minor"],
                "worst_minor": t["worst_minor"], "target_minor": t["target_minor"], "source": "intel_forecast"}
    except Exception:  # noqa: BLE001 - logged; the headline must still render
        log.exception("intel forecast failed for the CEO view")
    if f.end <= _today():
        return {"forecast_minor": actual, "best_minor": actual, "worst_minor": actual, "target_minor": None,
                "source": "actual"}
    if f.line_filter:
        return {"forecast_minor": None, "best_minor": None, "worst_minor": None, "target_minor": None,
                "source": "unavailable"}
    wp = await weighted_pipeline(f, php)
    return {"forecast_minor": actual + wp, "best_minor": None, "worst_minor": None, "target_minor": None,
            "source": "weighted_pipeline"}


# ---------- ledger: revenue, gross profit, cash ----------

async def ledger_pnl(company: dict, start: str, end: str, dims: dict) -> dict:
    income, cogs = await books.income_and_cogs(company["_id"], start, end, dims)
    rate = await average_rate(company["currency"], start, end)
    rev, cost = translate(income, company["currency"], rate), translate(cogs, company["currency"], rate)
    return {"revenue": rev, "cogs": cost, "gross_profit": rev - cost}


async def pnl(f: Filters) -> dict:
    by = {co["_id"]: await ledger_pnl(co, f.start, f.end, f.dims()) for co in f.companies}
    return {"revenue": sum(x["revenue"] for x in by.values()), "gross_profit": sum(x["gross_profit"] for x in by.values()),
            "by_company": by}


async def cash_now(f: Filters, php: PhpConverter, as_of: str | None = None) -> int:
    end = (date.fromisoformat(as_of) + timedelta(days=1)).isoformat() if as_of else None
    tot = 0
    for co in f.companies:
        tot += await php(await books.cash_balance(co["_id"], end), co["currency"])
    return tot


async def open_orders_value(f: Filters, skus: dict, php: PhpConverter, start: str | None, end: str) -> int:
    q = {**c.co_match(f), "status": {"$in": c.OPEN_SO}, "committed_date": {"$lt": end}}
    if start:
        q["committed_date"]["$gte"] = start
    tot = 0
    async for so in db.sales_orders.find(q, {"total_minor": 1, "currency": 1, "lines": 1}):
        raw = c.lines_total(so.get("lines"), f, skus) if f.line_filter else so.get("total_minor")
        tot += await php(raw, so.get("currency"))
    return tot


async def ar_ap_due(f: Filters, php: PhpConverter, before: str) -> tuple[int, int]:
    ar = ap = 0
    async for inv in db.invoices.find({**c.co_match(f), "status": {"$in": list(INVOICE_OPEN)}},
                                      {"balance_minor": 1, "currency": 1, "due_date": 1, "promise_date": 1}):
        if (inv.get("promise_date") or inv["due_date"]) < before:
            ar += await php(inv["balance_minor"], inv["currency"])
    async for si in db.supplier_invoices.find({**c.co_match(f), "ap.status": {"$in": list(AP_UNPAID)}},
                                              {"ap": 1, "currency": 1}):
        if si["ap"]["due_date"] < before:
            ap += await php(si["ap"]["balance_minor"], si["currency"])
    return ar, ap


async def headline(user: dict, f: Filters, skus: dict) -> tuple[list[dict], dict]:
    php = PhpConverter()
    today = _today()
    past, future = f.end <= today, f.start > today
    bk = await bookings(f, skus, php)
    reps = await rep_targets(f)
    bk_target = None if f.line_filter else (sum(r["target_minor"] for r in reps.values()) or None)
    fc = await bookings_forecast(user, f, bk["total"], php)
    bk_target = bk_target if bk_target is not None else fc.get("target_minor")
    rows = [{"key": "bookings", "label": "Bookings", "value_minor": bk["total"], "target_minor": bk_target,
             "forecast_minor": fc["forecast_minor"], "best_minor": fc.get("best_minor"), "worst_minor": fc.get("worst_minor"),
             "forecast_source": fc["source"], "delta_pct": c.delta_pct(bk["total"], bk_target)}]
    extra = {"bookings": bk, "rep_targets": reps, "pnl": None}
    if not await can(user, "finance", "view"):
        return rows, extra
    ct = {**c.DEFAULT_CEO_TARGETS, **(await get("ceo_targets", {}) or {})}
    alerts = {**DEFAULT_FINANCE_ALERTS, **(await get("finance_alerts", DEFAULT_FINANCE_ALERTS) or {})}
    p = await pnl(f)
    extra["pnl"] = p
    rev_target = int(bk_target * float(ct["revenue_pct_of_bookings"]) / 100) if bk_target else None
    gp_target = int(rev_target * float(ct["gross_margin_pct"]) / 100) if rev_target else None
    if past:
        rev_fc, gp_fc = p["revenue"], p["gross_profit"]
    else:
        pending = await open_orders_value(f, skus, php, f.start if future else None, f.end)
        margin = (p["gross_profit"] / p["revenue"]) if p["revenue"] > 0 else float(ct["gross_margin_pct"]) / 100
        rev_fc, gp_fc = p["revenue"] + pending, p["gross_profit"] + int(pending * margin)
    cash = await cash_now(f, php, c.last_day(f.end) if past else None)
    if past:
        cash_fc = cash
    else:
        ar, ap = await ar_ap_due(f, php, f.end)
        cash_fc = cash + ar - ap
    cash_target = int(alerts["cash_floor_php_minor"]) if not (f.company_id or f.country) else None
    rows += [
        {"key": "revenue", "label": "Revenue", "value_minor": p["revenue"], "target_minor": rev_target,
         "forecast_minor": rev_fc, "forecast_source": "open_orders", "delta_pct": c.delta_pct(p["revenue"], rev_target)},
        {"key": "gross_profit", "label": "Gross profit", "value_minor": p["gross_profit"], "target_minor": gp_target,
         "forecast_minor": gp_fc, "forecast_source": "open_orders", "margin_pct": c.pct(p["gross_profit"], p["revenue"]),
         "delta_pct": c.delta_pct(p["gross_profit"], gp_target)},
        {"key": "cash", "label": "Cash", "value_minor": cash, "target_minor": cash_target, "forecast_minor": cash_fc,
         "forecast_source": "receivables_payables", "target_kind": "floor", "delta_pct": c.delta_pct(cash, cash_target)},
    ]
    return rows, extra


# ---------- CEO-03 operations ----------

async def operations(user: dict, f: Filters, skus: dict) -> dict:
    php = PhpConverter()
    today = _today()
    due_14 = (local_today() + timedelta(days=14)).isoformat()
    out: dict = {}
    if await can(user, "sales", "view") or await can(user, "dashboard", "view"):
        n = val = pending = 0
        async for q in db.quotations.find({**c.co_match(f), "status": {"$in": c.OPEN_Q}},
                                          {"total_minor": 1, "currency": 1, "status": 1, "lines": 1}):
            raw = c.lines_total(q.get("lines"), f, skus) if f.line_filter else q.get("total_minor")
            if f.line_filter and not raw:
                continue
            n += 1
            pending += q["status"] == "pending_approval"
            val += await php(raw, q.get("currency"))
        out["quotations"] = {"open": n, "value_minor": val, "pending_approval": pending}
    po_q = {**c.co_match(f), "status": {"$in": c.OPEN_PO}}
    if f.supplier:
        po_q["supplier_code"] = f.supplier
    n = val = late = 0
    async for po in db.purchase_orders.find(po_q, {"total_minor": 1, "currency": 1, "committed_date": 1, "lines": 1}):
        raw = c.lines_total(po.get("lines"), Filters(product_line=f.product_line), skus) if f.product_line else po.get("total_minor")
        if f.product_line and not raw:
            continue
        n += 1
        late += (po.get("committed_date") or "9999") < today
        val += await php(raw, po.get("currency"))
    out["purchase_orders"] = {"open": n, "value_minor": val, "late": late}
    so_n = so_late = so_due = so_wait = 0
    delayed = []
    async for so in db.sales_orders.find({**c.co_match(f), "status": {"$in": c.OPEN_SO}},
                                         {"number": 1, "customer_name": 1, "customer_code": 1, "status": 1, "committed_date": 1,
                                          "total_minor": 1, "currency": 1, "lines": 1, "delayed": 1, "at_risk": 1}):
        if f.line_filter and not c.lines_total(so.get("lines"), f, skus):
            continue
        so_n += 1
        is_late = so["committed_date"] < today
        so_late += is_late
        so_due += (not is_late) and so["committed_date"] <= due_14
        so_wait += so["status"] == "awaiting_stock"
        if is_late or so.get("delayed"):
            delayed.append({"id": so["_id"], "number": so["number"], "customer": so.get("customer_name"),
                            "committed_date": so["committed_date"], "status": so["status"],
                            "days_late": max(0, (local_today() - date.fromisoformat(so["committed_date"])).days),
                            "php_minor": await php(so.get("total_minor"), so.get("currency")),
                            "link": f"/logistics/orders/{so['_id']}"})
    delayed.sort(key=lambda x: -x["days_late"])
    out["deliveries"] = {"open": so_n, "late": so_late, "due_14": so_due, "awaiting_stock": so_wait}
    out["delayed_orders"] = {"count": len(delayed), "items": delayed[:6]}
    # P21 D: stock for the Operations slide, narrowed by company and product line like the other line figures
    inv_q = {**c.co_match(f), **({"category": f.product_line} if f.product_line else {})}
    inv_value = urgent = standard = 0
    async for r in db.inventory_items.find(inv_q, {"unit_cost": 1, "qty_on_hand": 1, "qty_reserved": 1, "currency": 1,
                                                   "reorder_point": 1, "safety_stock": 1}):
        inv_value += await php((r.get("unit_cost") or 0) * r.get("qty_on_hand", 0), r.get("currency") or "PHP")
        t = tier(r)
        urgent += t == "urgent"
        standard += t == "standard"
    out["inventory"] = {"value_minor": inv_value, "urgent": urgent, "standard": standard}
    # P28 (FLOW4-1): pending approvals whose current step nobody holds (flagged `no_holder` by approvals.request / sweep)
    stuck = 0
    async for a in db.approvals.find({"status": "pending", "company_id": {"$in": f.company_ids}}, {"steps": 1, "current": 1}):
        stuck += bool((a["steps"][a["current"]] or {}).get("no_holder"))
    out["stuck_approvals"] = {"count": stuck}
    if await can(user, "finance", "view"):
        # Treasury lists work one company at a time, so each money figure also carries its split by company (P21 D):
        # every part links to that company's list
        by_co = {cid: {"receivables": 0, "overdue": 0, "overdue_n": 0, "collected": 0, "receipts": 0, "payables": 0}
                 for cid in f.company_ids}
        ar = overdue = overdue_n = 0
        async for inv in db.invoices.find({**c.co_match(f), "status": {"$in": list(INVOICE_OPEN)}},
                                          {"balance_minor": 1, "currency": 1, "due_date": 1, "company_id": 1}):
            v = await php(inv["balance_minor"], inv["currency"])
            ar += v
            by_co[inv["company_id"]]["receivables"] += v
            if inv["due_date"] < today:
                overdue += v
                overdue_n += 1
                by_co[inv["company_id"]]["overdue"] += v
                by_co[inv["company_id"]]["overdue_n"] += 1
        collected = receipts = 0
        async for r in db.receipts.find({**c.co_match(f), "date": {"$gte": f.start, "$lt": f.end}},
                                        {"amount_minor": 1, "currency": 1, "company_id": 1}):
            v = await php(r["amount_minor"], r["currency"])
            collected += v
            receipts += 1
            by_co[r["company_id"]]["collected"] += v
            by_co[r["company_id"]]["receipts"] += 1
        ap_q = {**c.co_match(f), "ap.status": {"$in": list(AP_UNPAID)}}
        if f.supplier:
            ap_q["supplier_code"] = f.supplier
        ap = ap_30 = 0
        soon = (local_today() + timedelta(days=30)).isoformat()
        async for si in db.supplier_invoices.find(ap_q, {"ap": 1, "currency": 1, "company_id": 1}):
            v = await php(si["ap"]["balance_minor"], si["currency"])
            ap += v
            ap_30 += v if si["ap"]["due_date"] <= soon else 0
            by_co[si["company_id"]]["payables"] += v
        out["collections"] = {"collected_minor": collected, "receipts": receipts, "overdue_minor": overdue,
                              "overdue_count": overdue_n}
        out["receivables"] = {"open_minor": ar, "overdue_minor": overdue}
        out["payables"] = {"open_minor": ap, "due_30_minor": ap_30}
        out["money_by_company"] = by_co
    return out


# ---------- CEO-04 performance ----------

def _one_company(f: Filters) -> str | None:
    return f.company_ids[0] if (f.company_id or f.country) and len(f.companies) == 1 else None


async def _kpi(user: dict, f: Filters) -> dict | None:
    if not await can(user, "kpi", "view") or not f.companies:
        return None
    from app.modules.kpi import router as kpi
    return await kpi.department_dashboard(user, f.label, _one_company(f), f.department)


async def _service(user: dict, f: Filters) -> dict | None:
    if not await can(user, "service", "view") or not f.companies or f.start > _today():
        return None
    from app.modules.service import metrics, sla
    m = await metrics.metrics(user=user, from_=date.fromisoformat(f.start),
                              to=min(date.fromisoformat(c.last_day(f.end)), local_today()), company_id=_one_company(f))
    counts = await sla.counts(c.co_match(f))
    times = await c.service_times(user, date.fromisoformat(m["from"]), date.fromisoformat(m["to"]), _one_company(f))
    summary = {**m["summary"], **c.TIMES_BLANK, **times.get("total", {})}
    engineers = [{**e, **c.TIMES_BLANK, **times.get(e["user_id"], {})} for e in m["by_engineer"][:8]]
    return {"summary": summary, "engineers": engineers, "repeat_failures": m["repeat_failures"][:5],
            "open_tickets": counts["open"], "sla_at_risk": counts["at_risk"], "sla_breached": counts["breached"]}


async def _machines(user: dict, f: Filters) -> list[dict] | None:
    if not await can(user, "service", "view"):
        return None
    from app.modules.service import machine_ai  # Agent B's seam
    rows = await machine_ai.fleet_risk(c.co_match(f)) or []
    return [{**r, "link": f"/service/machines/{r.get('serial_no')}"} for r in rows[:8]]


async def _competitors(user: dict, f: Filters) -> dict | None:
    if not await can(user, "intel", "view"):
        return None
    from app.modules.intel import competitors  # Agent C's seam
    return await competitors.opportunity_summary(c.co_match(f))


async def _conversion(f: Filters) -> dict:
    """CEO-04 funnel as cohorts: the same function as the Scoreboard funnel (kpi.metrics.cohort_conversion)."""
    from app.modules.kpi.metrics import cohort_conversion
    return await cohort_conversion(f.start, f.end, f.company_ids)


COMMISSION_EARNED = ("approved", "in_payroll", "paid")
COMMISSION_PENDING = ("draft", "submitted")  # cancelled and rejected runs never count


async def _commissions(user: dict, f: Filters) -> dict | None:
    """Earned = approved, in payroll or paid runs; pending = draft or submitted; cancelled and rejected are left out."""
    if not await can(user, "kpi", "view"):
        return None
    php = PhpConverter()
    s, e = f.start[:7], c.last_day(f.end)[:7]
    earned = pending = runs = 0
    by_status: dict[str, int] = {}
    async for r in db.commission_runs.find({**c.co_match(f), "period": {"$gte": s, "$lte": e},
                                            "status": {"$in": list(COMMISSION_EARNED + COMMISSION_PENDING)}},
                                           {"total_minor": 1, "currency": 1, "status": 1}):
        v = await php(r.get("total_minor"), r.get("currency"))
        runs += 1
        if r["status"] in COMMISSION_EARNED:
            earned += v
        else:
            pending += v
        by_status[r["status"]] = by_status.get(r["status"], 0) + v
    return {"runs": runs, "total_minor": earned, "pending_minor": pending, "by_status": by_status}


async def performance(user: dict, f: Filters, extra: dict) -> dict:
    kpi, service, machines, comps, comm, funnel = await asyncio.gather(
        _safe(_kpi(user, f), None, "kpi"), _safe(_service(user, f), None, "service"),
        _safe(_machines(user, f), [], "machines"), _safe(_competitors(user, f), {"accounts": 0, "units": 0, "top": []}, "competitors"),
        _safe(_commissions(user, f), None, "commissions"), _safe(_conversion(f), None, "conversion"))
    sales = (kpi or {}).get("sales") or {}
    conv = {"quotes": sales.get("quotes"), "pos": sales.get("pos"), "quote_win_rate_pct": sales.get("quote_win_rate_pct"),
            **(funnel or {})} if kpi else None
    by_company, by_country = [], {}
    p = (extra.get("pnl") or {}).get("by_company") or {}
    for co in f.companies:
        cid = co["_id"]
        row = {"company_id": cid, "name": co.get("name"), "country": co.get("country"),
               "bookings_minor": extra["bookings"]["by_company"].get(cid, 0),
               "revenue_minor": p[cid]["revenue"] if cid in p else None,
               "gross_profit_minor": p[cid]["gross_profit"] if cid in p else None}
        by_company.append(row)
        ct = by_country.setdefault(co.get("country"), {"country": co.get("country"), "bookings_minor": 0,
                                                       "revenue_minor": None if not p else 0, "gross_profit_minor": None if not p else 0})
        ct["bookings_minor"] += row["bookings_minor"]
        if p:
            ct["revenue_minor"] += row["revenue_minor"] or 0
            ct["gross_profit_minor"] += row["gross_profit_minor"] or 0
    return {
        "visit_conversion": conv,
        "engineers": (service or {}).get("engineers", []),
        "service": {k: v for k, v in (service or {}).items() if k != "engineers"} or None,
        "machines": machines,
        "competitors": comps,
        "kpis": {"sales": {k: sales.get(k) for k in ("po_php_minor", "revenue_php_minor", "gp_php_minor", "gp_margin_pct",
                                                     "target_php_minor", "attainment_pct")},
                 "service": kpi.get("service"), "people": kpi.get("people"), "top_reps": kpi.get("top_reps", [])} if kpi else None,
        "commissions": comm,
        "by_country": list(by_country.values()),
        "by_company": by_company,
    }


async def ceo_view(user: dict, f: Filters) -> dict:
    from app.modules.dashboard.common import sku_info
    skus = await sku_info() if f.line_filter else {}
    (head, extra), ops = await asyncio.gather(headline(user, f, skus), operations(user, f, skus))
    perf = await performance(user, f, extra)
    from app.modules.dashboard import deck  # P21 D: the Full view's four slides, every figure linked to its list
    slides = deck.build(f, head, ops, perf)
    tile_links = {t["key"]: t.get("link") for s in slides for t in s["tiles"]}
    for h in head:
        h["link"] = tile_links.get(h["key"])
    return {"headline": head, "operations": ops, "performance": perf, "slides": slides, "filters_applied": f.applied(),
            "currency": "PHP", "targets_placeholder": True}


@router.get("/dashboard/ceo")
async def ceo(user: dict = Depends(require("dashboard")), period: str = Query("month"), start: str | None = None,
              company_id: str | None = None, country: str | None = None, department: str | None = None,
              supplier: str | None = None, product_line: str | None = None):
    f = await c.build_filters(user, period, start, company_id, country, department, supplier, product_line)
    return await ceo_view(user, f)


@router.get("/dashboard/ceo/options")
async def options(user: dict = Depends(require("dashboard"))):
    """Choices for the filter bar."""
    cos = user.get("company_ids") or []
    q = {} if "*" in cos else {"_id": {"$in": cos}}
    companies = [{"id": x["_id"], "name": x.get("name"), "country": x.get("country")} async for x in db.companies.find(q).sort("_id", 1)]
    depts = sorted(d for d in await db.users.distinct("department") if d)
    lines = sorted(x for x in await db.inventory_items.distinct("category") if x)
    sups = [{"code": s["code"], "name": s["name"]} async for s in db.suppliers.find({}, {"code": 1, "name": 1}).sort("name", 1)]
    return {"companies": companies, "countries": sorted({x["country"] for x in companies if x.get("country")}),
            "departments": depts, "product_lines": lines, "suppliers": sups, "periods": list(c.PERIODS)}
