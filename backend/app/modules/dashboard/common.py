"""Shared pieces for the CEO view (CEO-02..08): filters, periods, company scope, SKU lookups, record links.

Every figure is rolled up in PHP minor units. Filters narrow what each figure can carry: company and country
narrow everything; product line and supplier narrow the line-level figures (bookings, revenue, open deliveries,
purchase orders); department narrows the ledger figures and the people sections."""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException

from app.core.db import db
from app.core.dates import local_today, period_range

PERIODS = ("month", "quarter", "year")
# P21: one definition each, read from where it lives (no local copies)
from app.modules.sales.pipeline import OPEN_STAGES as _STAGES  # noqa: E402
from app.modules.sales.quotations import REPORT_OPEN  # noqa: E402

OPEN_Q = list(REPORT_OPEN)
from app.modules.logistics.orders import OPEN_SO as _OPEN_SO  # noqa: E402
from app.modules.purchasing.service import PO_OPEN  # noqa: E402

OPEN_PO = list(PO_OPEN)
OPEN_SO = list(_OPEN_SO)
OPEN_STAGES = list(_STAGES)

# PLACEHOLDER until the client's targets arrive (input 3). Bookings targets come from the `sales_targets` rule
# (per rep per month); revenue follows bookings, gross profit is revenue target x margin, cash target is the
# finance cash floor. A `ceo_targets` rule, when the lead seeds one, overrides these.
DEFAULT_CEO_TARGETS = {"revenue_pct_of_bookings": 100, "gross_margin_pct": 30, "placeholder": True}


@dataclass
class Filters:
    period: str = "month"
    start: str = ""            # first day of the period
    end: str = ""              # exclusive
    months: int = 1
    label: str = ""
    company_id: str | None = None
    country: str | None = None
    department: str | None = None
    supplier: str | None = None
    product_line: str | None = None
    companies: list[dict] = field(default_factory=list)  # in the user's scope after company/country

    @property
    def company_ids(self) -> list[str]:
        return [c["_id"] for c in self.companies]

    @property
    def line_filter(self) -> bool:
        return bool(self.product_line or self.supplier)

    def applied(self) -> dict:
        return {"period": self.period, "label": self.label, "start": self.start, "end": self.end,
                "company_id": self.company_id, "country": self.country, "department": self.department,
                "supplier": self.supplier, "product_line": self.product_line, "companies": self.company_ids,
                "notes": self.notes()}

    def dims(self) -> dict:
        """Journal line dimensions for revenue and cost of sales. Income lines carry product line (and customer and
        country) tags but no department or supplier, so those two filters do not narrow the ledger figures."""
        return {"product_line": self.product_line} if self.product_line else {}

    def notes(self) -> list[str]:
        out = []
        if self.department:
            out.append("Department narrows the people, KPI and commission figures and the sales targets; revenue and "
                       "gross profit are not tagged by department in the ledger.")
        if self.supplier:
            out.append("Supplier narrows bookings, open orders, purchase orders and payables; revenue and gross profit "
                       "are not tagged by supplier in the ledger.")
        if self.line_filter:
            out.append("Targets are set per rep, not per product line or supplier, so no target is shown.")
        return out


def period_label(kind: str, start: date) -> str:
    if kind == "year":
        return str(start.year)
    if kind == "quarter":
        return f"{start.year}-Q{(start.month - 1) // 3 + 1}"
    return f"{start.year}-{start.month:02d}"


async def build_filters(user: dict, period: str = "month", start: str | None = None, company_id: str | None = None,
                        country: str | None = None, department: str | None = None, supplier: str | None = None,
                        product_line: str | None = None) -> Filters:
    if period not in PERIODS:
        raise HTTPException(400, f"period must be one of {', '.join(PERIODS)}")
    try:
        anchor = date.fromisoformat(start) if start else local_today()
    except ValueError:
        raise HTTPException(400, "start must be a date like 2026-12-01")
    if not 2000 <= anchor.year <= 2100:
        raise HTTPException(400, "start must be between 2000 and 2100")
    s, e, months, label = period_range(period_label(period, anchor))
    cos = user.get("company_ids") or []
    q: dict = {} if "*" in cos else {"_id": {"$in": cos}}
    if company_id:
        if "*" not in cos and company_id not in cos:
            raise HTTPException(403, "That company is outside your access")
        q["_id"] = company_id
    if country:
        q["country"] = country.upper()
    # product line and supplier must be one of the filter bar's options; an unknown value would silently match nothing
    if product_line and not await db.inventory_items.find_one({"category": product_line}, {"_id": 1}):
        raise HTTPException(400, "Unknown product line; pick one from /dashboard/ceo/options")
    if supplier and not await db.suppliers.find_one({"code": supplier}, {"_id": 1}):
        raise HTTPException(400, "Unknown supplier; pick one from /dashboard/ceo/options")
    companies = [c async for c in db.companies.find(q).sort("_id", 1)]
    if company_id and not companies and not country:
        raise HTTPException(404, "Company not found")
    return Filters(period=period, start=s, end=e, months=months, label=label, company_id=company_id,
                   country=country.upper() if country else None, department=department or None,
                   supplier=supplier or None, product_line=product_line or None, companies=companies)


def co_match(f: Filters, field_name: str = "company_id") -> dict:
    return {field_name: {"$in": f.company_ids}}


async def sku_info() -> dict[str, dict]:
    """sku -> {category, supplier_code}. Uses intel/catalog.sku_info when Agent A ships it, else the price list."""
    info: dict[str, dict] = {}
    async for r in db.inventory_items.find({}, {"sku": 1, "category": 1}):
        info.setdefault(r["sku"], {"category": r.get("category"), "supplier_code": None})
    async for p in db.price_list_items.find({"supplier_code": {"$ne": None}}, {"sku": 1, "supplier_code": 1}):
        info.setdefault(p["sku"], {"category": None, "supplier_code": None})["supplier_code"] = p["supplier_code"]
    return info


def line_matches(line: dict, f: Filters, skus: dict) -> bool:
    meta = skus.get(line.get("sku")) or {}
    if f.product_line and (line.get("category") or meta.get("category")) != f.product_line:
        return False
    if f.supplier and meta.get("supplier_code") != f.supplier:
        return False
    return True


def lines_total(lines: list[dict], f: Filters, skus: dict) -> int:
    tot = 0
    for ln in lines or []:
        if line_matches(ln, f, skus):
            tot += ln.get("line_total_minor") or (ln.get("unit_price_minor") or 0) * (ln.get("qty") or 0)
    return tot


def utc_day(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


def pct(a: int | float | None, b: int | float | None) -> float | None:
    return round((a or 0) / b * 100, 1) if b else None


def delta_pct(value: int | None, target: int | None) -> float | None:
    return round((value - target) / target * 100, 1) if (target and value is not None) else None


def peso(minor: int | None) -> str:
    return f"PHP {(minor or 0) / 100:,.0f}"


# frontend paths for citations
LINKS = {
    "sales_order": lambda r: f"/logistics/orders/{r['id']}",
    "quotation": lambda r: f"/sales/quotations/{r['id']}",
    "opportunity": lambda r: f"/sales/customers/{r['customer_code']}",  # no deal page yet; the customer's Deals tab
    "customer": lambda r: f"/sales/customers/{r['id']}",
    "rep": lambda r: f"/kpi/people/{r['id']}",
    "purchase_order": lambda r: f"/purchasing/orders/{r['id']}",
    "invoice": lambda r: f"/finance/sales-invoices/{r['id']}",
    "supplier_invoice": lambda r: f"/finance/purchase-invoices/{r['id']}",
    "ticket": lambda r: f"/service/tickets/{r['id']}",
    "service_report": lambda r: (f"/service/work-orders/{r['work_order_id']}" if r.get("work_order_id")
                                 else f"/service/tickets/{r['ticket_id']}" if r.get("ticket_id") else "/service"),
    "visit": lambda r: f"/field/visits/{r['id']}",
    "machine": lambda r: f"/service/machines/{r['id']}",
    "inventory_item": lambda r: "/inventory",
    "competitor": lambda r: f"/intel/competitors/{r['id']}",
}


def source(kind: str, rid: str, label: str, **extra) -> dict:
    return {"type": kind, "id": rid, "label": label, "link": LINKS[kind]({"id": rid, **extra})}


def last_day(end: str) -> str:
    return (date.fromisoformat(end) - timedelta(days=1)).isoformat()


TIMES_BLANK = {"response_minutes": None, "resolution_hours": None, "repair_hours": None}


def fine_round(x: float | None, nd: int) -> float | None:
    """Round to `nd` decimals, but never turn a real non-zero average into 0: below that precision keep two
    significant figures (a 2-second response is 0.033 min, not 0)."""
    if x is None:
        return None
    r = round(x, nd)
    if r == 0 and x > 0:
        return float(f"{x:.2g}")
    return r


async def service_times(user: dict, start_d: date, end_d: date, company_id: str | None) -> dict[str, dict]:
    """Average first response (min), resolution (h) and repair (h) per engineer id and for "total", over the same
    population as service/metrics (tickets created in the range, reports by repair end). service/metrics rounds
    sub-minute and sub-hour averages to 0 and counts a report without `duration_minutes` as 0 hours; here repair
    time falls back to repair_start..repair_end when duration_minutes is 0 or missing, and an average with no data is None (blank), not 0."""
    from app.modules.service.common import is_manager, ticket_filter
    start, end = utc_day(start_d), utc_day(end_d + timedelta(days=1))
    scope = ticket_filter(user)
    if company_id:
        scope["company_id"] = company_id
    acc: dict[str, dict[str, list[float]]] = {}

    def add(key: str, kind: str, v: float):
        for k in ("total", key) if key else ("total",):
            acc.setdefault(k, {"response": [], "resolution": [], "repair": []})[kind].append(v)

    async for t in db.tickets.find({**scope, "created_at": {"$gte": start, "$lt": end}, "status": {"$ne": "cancelled"}},
                                   {"assigned_to.id": 1, "created_at": 1, "first_response_at": 1, "resolved_at": 1}):
        eng = (t.get("assigned_to") or {}).get("id")
        if t.get("created_at") and t.get("first_response_at"):
            add(eng, "response", max(0.0, (t["first_response_at"] - t["created_at"]).total_seconds() / 60))
        if t.get("created_at") and t.get("resolved_at"):
            add(eng, "resolution", max(0.0, (t["resolved_at"] - t["created_at"]).total_seconds() / 3600))
    rf = {**scope}
    if not is_manager(user):
        rf = {k: v for k, v in scope.items() if k != "assigned_to.id"}
        rf["engineer.id"] = user["_id"]
    async for r in db.service_reports.find({**rf, "repair_end": {"$gte": start, "$lt": end}},
                                           {"engineer.id": 1, "duration_minutes": 1, "repair_start": 1, "repair_end": 1}):
        if r.get("duration_minutes"):
            hours = r["duration_minutes"] / 60
        elif r.get("repair_start") and r.get("repair_end"):  # whole minutes round a short repair to 0
            hours = max(0.0, (r["repair_end"] - r["repair_start"]).total_seconds() / 3600)
        elif r.get("duration_minutes") == 0:
            hours = 0.0
        else:
            continue  # no timing recorded: not a zero-hour repair
        add((r.get("engineer") or {}).get("id"), "repair", hours)

    def avg(xs: list[float]) -> float | None:
        return sum(xs) / len(xs) if xs else None

    return {k: {"response_minutes": fine_round(avg(v["response"]), 1),
                "resolution_hours": fine_round(avg(v["resolution"]), 2),
                "repair_hours": fine_round(avg(v["repair"]), 2)} for k, v in acc.items()}
