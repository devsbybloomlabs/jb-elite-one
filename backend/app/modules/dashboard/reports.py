"""CEO-08: standard management reports, exportable as Excel or CSV (or JSON for the on-screen preview).

The list comes from the `management_reports` rule (PLACEHOLDER, editable in super admin). Each report is computed
from live data with the same filters as the CEO view and written with the core export writers. Daily digests
are also registered as an export dataset (`ceo_digests`)."""

import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.core import audit, export
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, to_csv, to_xlsx
from app.core.rbac import can, require
from app.modules.dashboard import ceo, common as c
from app.modules.common import PhpConverter
from app.rules import get

log = logging.getLogger(__name__)
router = APIRouter(tags=["dashboard"])
DEFAULT_REPORTS = [  # mirrors intel/rules.DEFAULT_MGMT_REPORTS (the seeded rule wins)
    {"key": "sales_by_period", "label": "Sales by period"},
    {"key": "pipeline_forecast", "label": "Pipeline and forecast"},
    {"key": "receivables_aging", "label": "Receivables aging"},
    {"key": "service_performance", "label": "Service performance"},
    {"key": "supplier_performance", "label": "Supplier performance"},
    {"key": "kpi_commissions", "label": "KPIs and commissions"},
]
# CEO-08: a report also needs view on its source module (dashboard export alone is not enough)
NEEDS = {"sales_by_period": "sales", "pipeline_forecast": "sales", "receivables_aging": "finance",
         "service_performance": "service", "supplier_performance": "purchasing", "kpi_commissions": "kpi"}
DESCRIPTIONS = {
    "sales_by_period": "Bookings, revenue and gross profit per month and company, in PHP",
    "pipeline_forecast": "Open deals closing by period end, with the live forecast's probability and weighted value, in PHP",
    "receivables_aging": "Open customer invoices by age bucket, in PHP",
    "service_performance": "Tickets, response, resolution and first-time fix per engineer",
    "supplier_performance": "On-time delivery, lateness and open purchase orders per supplier",
    "kpi_commissions": "Sales against target per rep and commission runs, in PHP",
}

export.register(Dataset(
    name="ceo_digests", label="CEO daily digests", collection="digests", module="dashboard",
    columns=[("date", "Date"), ("counts.visits", "Visit reports"), ("counts.service", "After-work reports"),
             ("highlights", "Highlights"), ("at", "Stored at")],
    sort=[("date", -1)]))


async def report_list(user: dict) -> list[dict]:
    rows = await get("management_reports", DEFAULT_REPORTS) or DEFAULT_REPORTS
    out = []
    for r in rows:
        mod = NEEDS.get(r["key"])
        if r["key"] in BUILDERS and (not mod or await can(user, mod, "view")):
            out.append({"key": r["key"], "label": r.get("label") or r["key"],
                        "description": DESCRIPTIONS.get(r["key"], ""), "formats": ["xlsx", "csv"]})
    return out


def _months(f: c.Filters) -> list[tuple[str, str, str]]:
    out, d = [], date.fromisoformat(f.start)
    end = date.fromisoformat(f.end)
    while d < end:
        nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
        out.append((d.strftime("%Y-%m"), d.isoformat(), nxt.isoformat()))
        d = nxt
    return out


async def sales_by_period(user: dict, f: c.Filters):
    skus = await c.sku_info() if f.line_filter else {}
    fin = await can(user, "finance", "view")
    rows = []
    for label, s, e in _months(f):
        mf = c.Filters(**{**f.__dict__, "start": s, "end": e})
        bk = await ceo.bookings(mf, skus, PhpConverter())
        pnl = await ceo.pnl(mf) if fin else {"by_company": {}}
        for co in f.companies:
            p = pnl["by_company"].get(co["_id"]) or {}
            rows.append({"month": label, "company": co["_id"], "country": co.get("country"),
                         "bookings_minor": bk["by_company"].get(co["_id"], 0),
                         "revenue_minor": p.get("revenue"), "gross_profit_minor": p.get("gross_profit"), "currency": "PHP"})
    cols = [("month", "Month"), ("company", "Company"), ("country", "Country"), ("bookings_minor", "Bookings (PHP)", "money")]
    if fin:
        cols += [("revenue_minor", "Revenue (PHP)", "money"), ("gross_profit_minor", "Gross profit (PHP)", "money")]
    return rows, cols


async def pipeline_forecast(user: dict, f: c.Filters):
    """Open deals expected to close by the end of the period, with the live forecast's own probability and predicted
    PO date (intel/forecast.compute, the same numbers as /intel/forecast/opportunities: stage weights until enough
    deals have closed, then the history model)."""
    from app.modules.intel import forecast
    res = await forecast.compute(user, f.start, f.end, "total",
                                 {"company_id": f.company_id, "country": f.country}, with_deals=True)
    method = "History model" if res["method"] == "history" else "Stage weights"
    cos = set(f.company_ids)
    rows = []
    for d in res["deals"]:
        if d["predicted_po_date"] >= f.end or (d.get("company_id") and d["company_id"] not in cos):
            continue
        rows.append({"number": d.get("number"), "title": d.get("title"), "customer": d["customer"].get("name"),
                     "company": d.get("company_id"), "owner": (d.get("rep") or {}).get("name"), "stage": d["stage"],
                     "predicted_po_date": d["predicted_po_date"], "value_minor": d["value_minor"],
                     "probability_pct": round(d["probability"] * 100, 1), "weighted_minor": d["expected_value_minor"],
                     "method": method, "currency": "PHP"})
    rows.sort(key=lambda r: -r["weighted_minor"])
    cols = [("number", "Deal"), ("title", "Title"), ("customer", "Customer"), ("company", "Company"), ("owner", "Owner"),
            ("stage", "Stage"), ("predicted_po_date", "Predicted PO date"), ("value_minor", "Value (PHP)", "money"),
            ("probability_pct", "Probability %"), ("weighted_minor", "Weighted (PHP)", "money"), ("method", "Method")]
    return rows, cols


def _bucket(days: int) -> str:
    if days <= 0:
        return "Current"
    for hi, name in ((30, "1-30"), (60, "31-60"), (90, "61-90")):
        if days <= hi:
            return name
    return "90+"


async def receivables_aging(user: dict, f: c.Filters):
    php = PhpConverter()
    today = local_today()
    rows = []
    async for inv in db.invoices.find({**c.co_match(f), "status": {"$in": ["issued", "partially_paid"]}},
                                      {"number": 1, "customer_name": 1, "company_id": 1, "due_date": 1, "issue_date": 1,
                                       "balance_minor": 1, "currency": 1}).sort("due_date", 1):
        days = (today - date.fromisoformat(inv["due_date"])).days
        rows.append({"number": inv["number"], "customer": inv["customer_name"], "company": inv["company_id"],
                     "issue_date": inv.get("issue_date"), "due_date": inv["due_date"], "days_overdue": max(0, days),
                     "bucket": _bucket(days), "balance_local_minor": inv["balance_minor"], "local_currency": inv["currency"],
                     "balance_minor": await php(inv["balance_minor"], inv["currency"]), "currency": "PHP"})
    for r in rows:
        r["balance_local"] = f"{r['local_currency']} {r['balance_local_minor'] / 100:,.2f}"
    cols = [("number", "Invoice"), ("customer", "Customer"), ("company", "Company"), ("issue_date", "Issued"),
            ("due_date", "Due"), ("days_overdue", "Days overdue"), ("bucket", "Age bucket"),
            ("balance_local", "Balance (invoice currency)"), ("balance_minor", "Balance (PHP)", "money")]
    return rows, cols


async def service_performance(user: dict, f: c.Filters):
    from app.modules.service import metrics
    end = min(date.fromisoformat(c.last_day(f.end)), local_today())
    start = date.fromisoformat(f.start)
    if start > end:
        return [], []
    keys = [("tickets", "Tickets"), ("resolved", "Resolved"), ("jobs_completed", "Jobs completed"),
            ("response_minutes", "Avg first response (min)"), ("resolution_hours", "Avg resolution (h)"),
            ("first_time_fix_pct", "First-time fix %"), ("repair_hours", "Avg repair (h)")]
    try:
        m = await metrics.metrics(user=user, from_=start, to=end, company_id=ceo._one_company(f))
    except Exception:  # noqa: BLE001 - a malformed service report must not break the other reports
        log.exception("service metrics failed for the management report")
        return [{"engineer": "Service metrics are unavailable for this period (see server log)"}], [("engineer", "Engineer")] + keys
    # averages at full precision (metrics rounds sub-minute times to 0); blank when there is no data
    times = await c.service_times(user, start, end, ceo._one_company(f))
    rows = [{"engineer": e.get("name") or e["user_id"], **{k: e.get(k) for k, _ in keys},
             **c.TIMES_BLANK, **times.get(e["user_id"], {})} for e in m["by_engineer"]]
    rows.append({"engineer": "All engineers", **{k: m["summary"].get(k) for k, _ in keys}, **c.TIMES_BLANK,
                 **times.get("total", {})})
    for r in rows:  # 2 decimals in the sheet; a real but tiny time keeps a visible non-zero value, never 5.3e-05
        for k in ("response_minutes", "resolution_hours", "repair_hours"):
            v = r.get(k)
            if isinstance(v, float):
                r[k] = round(v, 2) if v >= 0.01 or v <= 0 else max(round(v, 4), 0.0001)
    return rows, [("engineer", "Engineer")] + keys


async def supplier_performance(user: dict, f: c.Filters):
    from app.modules.purchasing import receiving
    php = PhpConverter()
    lt = await receiving.lead_times(user)
    open_po: dict[str, list[int]] = {}
    async for po in db.purchase_orders.find({**c.co_match(f), "status": {"$in": c.OPEN_PO}},
                                            {"supplier_code": 1, "total_minor": 1, "currency": 1}):
        x = open_po.setdefault(po["supplier_code"], [0, 0])
        x[0] += 1
        x[1] += await php(po.get("total_minor"), po.get("currency"))
    rows = []
    for s in lt["items"]:
        if f.supplier and s["supplier_code"] != f.supplier:
            continue
        o = open_po.get(s["supplier_code"], [0, 0])
        rows.append({**s, "open_pos": o[0], "open_value_minor": o[1], "currency": "PHP"})
    cols = [("supplier_code", "Supplier"), ("name", "Name"), ("standard_lead_days", "Standard lead time (days)"),
            ("deliveries", "Deliveries received"), ("on_time_pct", "On time %"), ("avg_days_late", "Avg days late"),
            ("open_pos", "Open POs"), ("open_value_minor", "Open PO value (PHP)", "money")]
    return rows, cols


async def kpi_commissions(user: dict, f: c.Filters):
    from app.modules.kpi import router as kpi
    d = await kpi.dashboard(user=user, period=f.label, company_id=ceo._one_company(f), department=f.department)
    php = PhpConverter()
    rows = [{"kind": "Rep", "name": r.get("label") or r.get("key"), "pos": r.get("pos"), "po_minor": r.get("po_php_minor"),
             "target_minor": r.get("target_php_minor"), "attainment_pct": r.get("attainment_pct"), "status": "",
             "currency": "PHP"} for r in d.get("top_reps", [])]
    async for run in db.commission_runs.find({**c.co_match(f), "period": {"$gte": f.start[:7], "$lte": c.last_day(f.end)[:7]}},
                                             {"number": 1, "company_id": 1, "period": 1, "status": 1, "reps": 1, "deals": 1,
                                              "total_minor": 1, "currency": 1}).sort("period", -1):
        rows.append({"kind": "Commission run", "name": f"{run['number']} ({run['company_id']}, {run['period']})",
                     "pos": run.get("deals"), "po_minor": await php(run.get("total_minor"), run.get("currency")),
                     "target_minor": None, "attainment_pct": None, "status": run["status"], "currency": "PHP"})
    cols = [("kind", "Row"), ("name", "Name"), ("pos", "POs / deals"), ("po_minor", "PO value / commission (PHP)", "money"),
            ("target_minor", "Target (PHP)", "money"), ("attainment_pct", "Attainment %"), ("status", "Status")]
    return rows, cols


BUILDERS = {"sales_by_period": sales_by_period, "pipeline_forecast": pipeline_forecast,
            "receivables_aging": receivables_aging, "service_performance": service_performance,
            "supplier_performance": supplier_performance, "kpi_commissions": kpi_commissions}


@router.get("/dashboard/reports")
async def list_reports(user: dict = Depends(require("dashboard"))):
    return {"items": await report_list(user)}


@router.get("/dashboard/reports/{key}")
async def run_report(key: str, user: dict = Depends(require("dashboard", "export")),
                     format: str = Query("xlsx", pattern="^(xlsx|csv|json)$"), period: str = Query("month"),
                     start: str | None = None, company_id: str | None = None, country: str | None = None,
                     department: str | None = None, supplier: str | None = None, product_line: str | None = None):
    allowed = {r["key"]: r for r in await report_list(user)}
    if key not in allowed:
        raise HTTPException(404 if key not in BUILDERS else 403, "Report not found" if key not in BUILDERS
                            else "You don't have access to this report")
    f = await c.build_filters(user, period, start, company_id, country, department, supplier, product_line)
    rows, cols = await BUILDERS[key](user, f)
    await audit.log(user, "dashboard.report_exported", "management_report", key,
                    meta={"format": format, "filters": f.applied(), "rows": len(rows)})
    title = allowed[key]["label"]
    if format == "json":
        return {"key": key, "label": title, "filters_applied": f.applied(),
                "columns": [{"key": col[0], "label": col[1], "kind": col[2] if len(col) > 2 else None} for col in cols],
                "rows": rows}
    name = f"{key}-{f.label}"
    if format == "csv":
        return Response(to_csv(rows, cols), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    return Response(to_xlsx(rows, cols, title),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
