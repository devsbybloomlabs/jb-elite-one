"""Shared pieces for the CEO view (CEO-02..08): filters, periods, company scope, SKU lookups, record links.

Every figure is rolled up in PHP minor units. Filters narrow what each figure can carry: company and country
narrow everything; product line and supplier narrow the line-level figures (bookings, revenue, open deliveries,
purchase orders); department narrows the ledger figures and the people sections."""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException

from app.core.db import db
from app.modules.field.common import period_range

PERIODS = ("month", "quarter", "year")
OPEN_Q = ["draft", "pending_approval", "approved", "sent"]
OPEN_PO = ["draft", "pending_approval", "approved", "sent", "partially_received"]
OPEN_SO = ["awaiting_stock", "ready", "partially_shipped", "shipped"]
OPEN_STAGES = ["lead", "rfq", "quoted"]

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
        anchor = date.fromisoformat(start) if start else date.today()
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
    "invoice": lambda r: f"/finance/receivables/{r['id']}",
    "supplier_invoice": lambda r: f"/finance/payables/{r['id']}",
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
