"""Shared finance helpers (P4): placeholder chart of accounts, company settings, rule defaults, conversions.

All rule values and the chart of accounts are PLACEHOLDERS until the client's finance data (input 2) and
rulebook (input 3) arrive. Each company keeps its books in its own currency (PLT-04); consolidation
translates to PHP at BSP rates (FIN-09)."""

from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

from fastapi import HTTPException

from app.core import fx
from app.core.db import db
from app.core.money import CURRENCIES
from app.rules import validator

# ---------- chart of accounts (PLACEHOLDER, input 2) ----------
# code, name, type, cash-flow class, flags
COA_TEMPLATE = [
    ("1010", "Cash in bank", "asset", "cash", {}),
    ("1020", "Cash on hand", "asset", "cash", {}),
    ("1030", "Petty cash fund", "asset", "cash", {}),
    ("1100", "Accounts receivable", "asset", "operating", {"control": "ar"}),
    ("1150", "Intercompany receivable", "asset", "operating", {"intercompany": True}),
    ("1200", "Input VAT", "asset", "operating", {}),
    ("1250", "Employee advances", "asset", "operating", {}),
    ("1300", "Inventory", "asset", "operating", {}),
    ("1500", "Equipment and vehicles", "asset", "investing", {}),
    ("2000", "Accounts payable", "liability", "operating", {"control": "ap"}),
    ("2050", "Goods received not invoiced", "liability", "operating", {}),
    ("2100", "Output VAT", "liability", "operating", {}),
    ("2150", "Intercompany payable", "liability", "operating", {"intercompany": True}),
    ("2200", "Accrued expenses", "liability", "operating", {}),
    ("2300", "Salaries payable", "liability", "operating", {}),
    ("2310", "Statutory contributions payable", "liability", "operating", {}),
    ("2320", "Withholding tax payable", "liability", "operating", {}),
    ("2330", "Reimbursements payable", "liability", "operating", {}),
    ("2340", "Commissions payable", "liability", "operating", {}),
    ("2500", "Bank loans", "liability", "financing", {}),
    ("3000", "Share capital", "equity", "financing", {}),
    ("3100", "Retained earnings", "equity", "financing", {}),
    ("4000", "Sales - test handlers", "income", None, {"category": "handler"}),
    ("4010", "Sales - kits", "income", None, {"category": "kit"}),
    ("4020", "Sales - parts", "income", None, {"category": "part"}),
    ("4030", "Sales - consumables", "income", None, {"category": "consumable"}),
    ("4100", "Service revenue", "income", None, {}),
    ("4900", "Intercompany revenue", "income", None, {"intercompany": True}),
    ("5000", "Cost of goods sold", "expense", None, {}),
    ("6100", "Salaries and wages", "expense", None, {}),
    ("6110", "Employee benefits and contributions", "expense", None, {}),
    ("6120", "Sales commissions", "expense", None, {}),
    ("6200", "Rent and utilities", "expense", None, {}),
    ("6300", "Travel and representation", "expense", None, {}),
    ("6400", "Freight and logistics", "expense", None, {}),
    ("6500", "Marketing", "expense", None, {}),
    ("6600", "Bank charges", "expense", None, {}),
    ("6700", "Office, communication and supplies", "expense", None, {}),
    ("6750", "Training and development", "expense", None, {}),
    ("6900", "Intercompany expense", "expense", None, {"intercompany": True}),
    ("7100", "Foreign exchange gain/loss", "expense", None, {}),
]
ACCOUNT_TYPES = ("asset", "liability", "equity", "income", "expense")
CF_CLASSES = ("cash", "operating", "investing", "financing", None)
REVENUE_BY_CATEGORY = {code_flags["category"]: code for code, _, _, _, code_flags in COA_TEMPLATE
                       if code_flags.get("category")}

# Accounts the posting hooks use (codes from the template above)
ACC = {"bank": "1010", "ar": "1100", "ic_ar": "1150", "vat_in": "1200", "inventory": "1300", "ap": "2000",
       "grni": "2050", "vat_out": "2100", "ic_ap": "2150", "retained": "3100", "service": "4100", "ic_rev": "4900",
       "cogs": "5000", "bank_charges": "6600", "ic_exp": "6900", "fx": "7100",
       # P5 expenses, payroll and commissions
       "petty_cash": "1030", "advances": "1250", "accrued": "2200", "salaries_payable": "2300", "statutory": "2310",
       "wht": "2320", "reimb_payable": "2330", "comm_payable": "2340", "salaries": "6100", "benefits": "6110",
       "commissions": "6120"}

# Expense claim categories (PLACEHOLDER, input 3) -> expense account. Meals and representation accepted (EXP-02).
EXPENSE_CATEGORIES = {
    "meals_representation": {"label": "Meals and representation", "account": "6300"},
    "travel": {"label": "Travel and lodging", "account": "6300"},
    "transport": {"label": "Local transport and fuel", "account": "6300"},
    "freight": {"label": "Freight and courier", "account": "6400"},
    "office": {"label": "Office supplies and communication", "account": "6700"},
    "training": {"label": "Training and seminars", "account": "6750"},
    "marketing": {"label": "Marketing and events", "account": "6500"},
    "other": {"label": "Other", "account": "6700"},
}

# ---------- company settings (PLT-04) ----------
DEFAULT_TAX = {"PH": 12.0, "TH": 7.0, "SG": 9.0, "US": 0.0}  # VAT/GST %, PLACEHOLDER

# ---------- rule defaults (PLACEHOLDER, input 3) ----------
DEFAULT_MILESTONES = {
    # handlers and kits: part on PO acceptance, rest on delivery; parts and consumables: all on delivery
    "project": [{"key": "po", "label": "Down payment on PO acceptance", "pct": 30, "trigger": "po_accepted"},
                {"key": "delivery", "label": "Balance on delivery", "pct": 70, "trigger": "delivered"}],
    "standard": [{"key": "delivery", "label": "On delivery", "pct": 100, "trigger": "delivered"}],
    "project_categories": ["handler", "kit"],
    "auto_issue": False,
}
DEFAULT_REMINDERS = {"days": [-3, 1, 7, 15, 30], "escalate_after_days": 30, "escalate_to_role": "sales_manager",
                     "enabled": True}
DEFAULT_BANK_MATCH = {"amount_tolerance_minor": 100, "date_window_days": 10}
# P21 D: one definition of an unpaid supplier invoice (a scheduled payment is still unpaid). The Purchase invoices
# "Unpaid" filter and Command Deck's payables and cash forecast all read it.
AP_UNPAID = ("open", "scheduled", "partially_paid")
# ...and of an unpaid sales invoice (Sales invoices "Unpaid", receivables, Command Deck)
INVOICE_OPEN = ("issued", "partially_paid")
DEFAULT_FINANCE_ALERTS = {"budget_variance_pct": 10.0, "cash_floor_php_minor": 500_000_000, "overdue_days": 30}
DEFAULT_COGS_PCT = 65.0  # cost estimate when an item has no unit cost


def iso(d) -> str:
    return d if isinstance(d, str) else d.isoformat()


def due_date(issue: str, terms_days: int | None) -> str:
    return (date.fromisoformat(issue) + timedelta(days=int(terms_days or 30))).isoformat()


async def company(company_id: str) -> dict:
    c = await db.companies.find_one({"_id": company_id})
    if not c:
        raise HTTPException(404, f"Company {company_id} not found")
    return c


async def functional_currency(company_id: str) -> str:
    return (await company(company_id))["currency"]


async def convert(amount_minor: int, from_cur: str, to_cur: str, on: str | date) -> tuple[int, str]:
    """(converted minor, rate) at the BSP rate on that date; 409 when no rate exists."""
    if from_cur == to_cur:
        return amount_minor, "1"
    try:
        c = await fx.convert(amount_minor, from_cur, to_cur, date.fromisoformat(iso(on)))
    except LookupError as e:
        raise HTTPException(409, str(e))
    return c["amount_minor"], c["rate"]


async def average_rate(currency: str, start: str, end: str) -> Decimal:
    """Average PHP-per-unit over [start, end) from stored BSP daily rates (FIN-09 P&L translation)."""
    if currency == "PHP":
        return Decimal(1)
    rows = [Decimal(r["php_per_unit"]) async for r in db.fx_rates.find(
        {"currency": currency, "date": {"$gte": start, "$lt": end}}, {"php_per_unit": 1})]
    if rows:
        return sum(rows) / len(rows)
    last = date.fromisoformat(end) - timedelta(days=1)
    try:
        return (await fx.rate_on(currency, last))[0]
    except LookupError as e:
        raise HTTPException(409, str(e))


async def closing_rate(currency: str, on: str) -> Decimal:
    if currency == "PHP":
        return Decimal(1)
    try:
        return (await fx.rate_on(currency, date.fromisoformat(on)))[0]
    except LookupError as e:
        raise HTTPException(409, str(e))


def translate(minor: int, currency: str, rate: Decimal) -> int:
    """Minor units in `currency` to PHP minor units at a PHP-per-unit rate."""
    scale = Decimal(10) ** (CURRENCIES["PHP"] - CURRENCIES[currency])
    return int((Decimal(minor) * rate * scale).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def split_pct(total: int, pct: float) -> int:
    return int((Decimal(total) * Decimal(str(pct)) / 100).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


# ---------- validators ----------

@validator("billing_milestones")
def _v_milestones(value):
    if not isinstance(value, dict):
        raise ValueError("billing_milestones must be an object")
    for plan in ("project", "standard"):
        steps = value.get(plan)
        if not isinstance(steps, list) or not steps:
            raise ValueError(f"{plan}: needs at least one milestone")
        if abs(sum(float(s.get("pct", 0)) for s in steps) - 100) > 0.001:
            raise ValueError(f"{plan}: milestone percentages must add up to 100")
        keys = [s.get("key") for s in steps]
        if len(set(keys)) != len(keys) or not all(keys):
            raise ValueError(f"{plan}: every milestone needs a unique key")
        for s in steps:
            if s.get("trigger") not in ("po_accepted", "delivered", "manual"):
                raise ValueError(f"{plan}: trigger must be po_accepted, delivered or manual")
            if not 0 < float(s.get("pct", 0)) <= 100:
                raise ValueError(f"{plan}: each pct must be between 0 and 100")


@validator("collection_reminders")
def _v_reminders(value):
    if not isinstance(value, dict) or not isinstance(value.get("days"), list) or not value["days"]:
        raise ValueError("collection_reminders needs a list of days relative to the due date")
    if any(not isinstance(d, int) or not -60 <= d <= 365 for d in value["days"]):
        raise ValueError("reminder days must be whole numbers between -60 and 365")
    if not isinstance(value.get("escalate_after_days"), int) or value["escalate_after_days"] < 0:
        raise ValueError("escalate_after_days must be 0 or more")
    if not value.get("escalate_to_role"):
        raise ValueError("escalate_to_role is required")


@validator("bank_match_tolerance")
def _v_bank(value):
    if not isinstance(value, dict) or not isinstance(value.get("amount_tolerance_minor"), int) \
            or value["amount_tolerance_minor"] < 0:
        raise ValueError("amount_tolerance_minor must be whole minor units, 0 or more")
    if not isinstance(value.get("date_window_days"), int) or not 0 <= value["date_window_days"] <= 120:
        raise ValueError("date_window_days must be between 0 and 120")


@validator("finance_alerts")
def _v_alerts(value):
    if not isinstance(value, dict):
        raise ValueError("finance_alerts must be an object")
    if not 0 < float(value.get("budget_variance_pct", 0)) <= 1000:
        raise ValueError("budget_variance_pct must be between 0 and 1000")
    if not isinstance(value.get("cash_floor_php_minor"), int) or value["cash_floor_php_minor"] < 0:
        raise ValueError("cash_floor_php_minor must be whole PHP minor units")
    if not isinstance(value.get("overdue_days"), int) or value["overdue_days"] < 1:
        raise ValueError("overdue_days must be 1 or more")
