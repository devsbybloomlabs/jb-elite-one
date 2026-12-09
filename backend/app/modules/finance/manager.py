"""/api/accounting: the Manager.io-style accounting area (P12), part of the finance module.

JB Elite's accountants already work in Manager.io, so this area copies its tabs, Summary and reports. It reads
the books only through the finance ledger (`finance/ledger.balances`) and posts only through `finance/ledger.post`;
it never edits journal entries. RBAC uses the existing `finance` module."""

import logging
import datetime as dt
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import approvals, audit, seq
from app.core.dates import day_label, local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import require
from app.modules.common import actor, ensure_company, search
from app.modules.finance import invoices, ledger
from app.modules.finance.common import ACC, company, convert
from app.modules.finance.ledger import finance_manager

log = logging.getLogger(__name__)
router = APIRouter(prefix="/accounting", tags=["accounting"])

# Manager's finance tabs, in Manager's order (quotes, orders, inventory and people live in their own modules).
# `coll` is counted per company for the side list; None shows no count.
TABS = [
    ("summary", "Summary", None),
    ("bank-accounts", "Bank and Cash Accounts", "bank_accounts"),
    ("receipts", "Receipts", "receipts"),
    ("payments", "Payments", "ap_payments"),
    ("transfers", "Inter Account Transfers", "account_transfers"),
    ("bank-reconciliations", "Bank Reconciliations", "bank_reconciliations"),
    ("customers", "Customers", "customers"),
    ("sales-invoices", "Sales Invoices", "invoices"),
    ("credit-notes", "Credit Notes", "credit_notes"),
    ("suppliers", "Suppliers", "suppliers"),
    ("purchase-invoices", "Purchase Invoices", "supplier_invoices"),
    ("debit-notes", "Debit Notes", "debit_notes"),
    ("fixed-assets", "Fixed Assets", "fixed_assets"),
    ("depreciation-entries", "Depreciation Entries", "depreciation_entries"),
    ("journal-entries", "Journal Entries", "journal_entries"),
    ("reports", "Reports", None),
    ("settings", "Settings", None),
]
TAB_KEYS = {k for k, _, _ in TABS}
ALWAYS_ON = {"summary", "reports", "settings"}


async def ensure_indexes():
    await db.accounting_settings.create_index("company_id", unique=True)
    await db.receipts.create_index("group_id")
    await db.ap_payments.create_index([("company_id", 1), ("created_at", -1)])
    await db.account_transfers.create_index([("company_id", 1), ("date", -1)])
    await db.bank_reconciliations.create_index([("company_id", 1), ("date", -1)])


def _day(v: str | None, name: str) -> str | None:
    if not v:
        return None
    try:
        d = date.fromisoformat(v[:10])
    except ValueError:
        raise HTTPException(400, f"{name} must be YYYY-MM-DD")
    if not 2000 <= d.year <= 2100:
        raise HTTPException(400, f"{name} must be between 2000 and 2100")
    return d.isoformat()


def _next(d: str) -> str:
    return (date.fromisoformat(d) + timedelta(days=1)).isoformat()


async def _settings(company_id: str) -> dict:
    return await db.accounting_settings.find_one({"company_id": company_id}) or {}


# ---------- tabs and counts ----------

@router.get("/tabs")
async def tabs(company_id: str, user: dict = Depends(require("finance"))):
    """The left tab list: every tab with its count and whether this company shows it (Customize)."""
    ensure_company(user, company_id)
    await company(company_id)
    enabled = (await _settings(company_id)).get("tabs")
    items = []
    for key, label, coll in TABS:
        n = await db[coll].count_documents({"company_id": company_id}) if coll else None
        if key == "bank-reconciliations":  # the page's headline is lines still to match, so the badge says the same
            ids = [b["_id"] async for b in db.bank_accounts.find({"company_id": company_id}, {"_id": 1})]
            n = await db.bank_lines.count_documents({"bank_account_id": {"$in": ids}, "status": "unmatched"})
        items.append({"key": key, "label": label, "count": n,
                      "enabled": key in ALWAYS_ON or enabled is None or key in enabled,
                      "locked": key in ALWAYS_ON})
    return {"items": items}


class TabsIn(BaseModel):
    company_id: str
    tabs: list[str] = Field(..., max_length=len(TABS))


@router.put("/tabs")
async def set_tabs(body: TabsIn, user: dict = Depends(finance_manager)):
    """Customize: choose which tabs this company's accountants see. Summary, Reports and Settings always show."""
    ensure_company(user, body.company_id)
    await company(body.company_id)
    bad = [t for t in body.tabs if t not in TAB_KEYS]
    if bad:
        raise HTTPException(400, f"Unknown tabs: {', '.join(bad)}")
    keep = sorted(set(body.tabs) | ALWAYS_ON, key=[k for k, _, _ in TABS].index)
    before = (await _settings(body.company_id)).get("tabs")
    await db.accounting_settings.update_one({"company_id": body.company_id},
                                            {"$set": {"tabs": keep, "updated_at": now()}}, upsert=True)
    await audit.log(user, "accounting.tabs", "accounting_settings", body.company_id, before={"tabs": before},
                    after={"tabs": keep}, company_id=body.company_id)
    return {"tabs": keep}


# ---------- summary ----------

def _group(key: str, label: str, rows: list[dict], sign: int = 1) -> dict:
    rows = [r for r in rows if r["amount_minor"]]
    return {"key": key, "label": label, "sign": sign, "rows": rows,
            "total_minor": sum(r["amount_minor"] for r in rows)}


async def summary_data(company_id: str, start: str, end: str) -> dict:
    co = await company(company_id)
    bs = await ledger.balances(company_id, end=_next(end))
    pl = await ledger.balances(company_id, start=start, end=_next(end))

    def rows(src, *types, pred=lambda r: True):
        acc: dict[str, dict] = {}
        for r in src:
            if r["type"] in types and pred(r):
                x = acc.setdefault(r["account"], {"account": r["account"], "name": r["name"], "amount_minor": 0})
                x["amount_minor"] += ledger.natural(r)
        return sorted(acc.values(), key=lambda r: r["account"])

    earnings = sum(ledger.natural(r) * (1 if r["type"] == "income" else -1)
                   for r in bs if r["type"] in ("income", "expense"))
    assets = _group("assets", "Assets", rows(bs, "asset"))
    liabilities = _group("liabilities", "Liabilities", rows(bs, "liability"))
    eq_rows = rows(bs, "equity")
    income = _group("income", "Income", rows(pl, "income"))
    cogs = _group("cost_of_sales", "Cost of Sales", rows(pl, "expense", pred=lambda r: r["account"].startswith("5")), -1)
    expenses = _group("expenses", "Expenses", rows(pl, "expense", pred=lambda r: not r["account"].startswith("5")), -1)
    gross = income["total_minor"] - cogs["total_minor"]
    # FIN-15: earnings not yet closed into Retained earnings, split at the period start so the second row is the same
    # figure as Net profit below (one "Earnings to date" row differed from it by whatever was earned before the period)
    period = gross - expenses["total_minor"]
    if earnings - period:
        eq_rows.append({"account": None, "key": "earlier_earnings", "name": f"Earnings before {day_label(start)}",
                        "amount_minor": earnings - period})
    if period:
        eq_rows.append({"account": None, "key": "period_earnings", "name": "Net profit for this period",
                        "amount_minor": period})
    equity = _group("equity", "Equity", eq_rows)
    return {
        "company_id": company_id, "company_name": co.get("name"), "currency": co["currency"], "start": start, "end": end,
        "balance_sheet": {"assets": assets, "liabilities": liabilities, "equity": equity,
                          "net_assets_minor": assets["total_minor"] - liabilities["total_minor"],
                          "balanced": assets["total_minor"] - liabilities["total_minor"] == equity["total_minor"]},
        "profit_and_loss": {"income": income, "cost_of_sales": cogs, "expenses": expenses,
                            "gross_profit_minor": gross, "net_profit_minor": gross - expenses["total_minor"]},
    }


async def default_start(company_id: str, end: str) -> str:
    """Start of the company's fiscal year that contains `end` (Manager's Summary default)."""
    m = int((await company(company_id)).get("fiscal_year_start_month", 1))
    e = date.fromisoformat(end)
    y = e.year if e.month >= m else e.year - 1
    return date(y, m, 1).isoformat()


@router.get("/summary")
async def summary(company_id: str, start: str | None = None, end: str | None = None,
                  user: dict = Depends(require("finance"))):
    """Balance sheet as at `end` and profit and loss for [start, end], grouped like Manager's Summary tab."""
    ensure_company(user, company_id)
    end = _day(end, "end") or local_today().isoformat()
    start = _day(start, "start") or await default_start(company_id, end)
    if start > end:
        raise HTTPException(400, "start must be on or before end")
    return await summary_data(company_id, start, end)


# ---------- account transactions (Summary drill-down, General Ledger Transactions) ----------

async def account_transactions(company_id: str, code: str, start: str | None, end: str) -> dict:
    accs = await ledger.accounts_map(company_id)
    acc = accs.get(code)
    if not acc:
        raise HTTPException(404, f"Account {code} not found for {company_id}")
    debit_normal = acc["type"] in ("asset", "expense")
    opening = 0
    if start:
        rows = await ledger.balances(company_id, end=start)
        opening = sum(ledger.natural(r) for r in rows if r["account"] == code)
    f: dict = {"company_id": company_id, "lines.account": code,
               "date": {**({"$gte": start} if start else {}), "$lte": end}}
    items, running = [], opening
    async for je in db.journal_entries.find(f).sort([("date", 1), ("created_at", 1)]).limit(5000):
        for ln in je["lines"]:
            if ln["account"] != code:
                continue
            d, c = ln["debit_minor"], ln["credit_minor"]
            running += (d - c) if debit_normal else (c - d)
            items.append({"entry_id": je["_id"], "number": je["number"], "date": je["date"],
                          "memo": ln.get("memo") or je.get("memo"), "source": je.get("source") or {},
                          "debit_minor": d, "credit_minor": c, "balance_minor": running})
    return {"company_id": company_id, "currency": (await company(company_id))["currency"], "account": code,
            "name": acc["name"], "type": acc["type"], "start": start, "end": end, "opening_minor": opening,
            "closing_minor": running, "items": items, "truncated": len(items) >= 5000}


@router.get("/accounts/{code}/transactions")
async def get_account_transactions(code: str, company_id: str, start: str | None = None, end: str | None = None,
                                   user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    end = _day(end, "end") or local_today().isoformat()
    start = _day(start, "start")
    if start and start > end:
        raise HTTPException(400, "start must be on or before end")
    return await account_transactions(company_id, code, start, end)


# ---------- sales invoices (Manager form: create posts straight away) ----------

TAX_CODES = ("vat", "zero_rated", "exempt")  # PLACEHOLDER until JB Elite's Manager tax codes arrive


class SalesLineIn(BaseModel):
    account: str = Field(..., pattern=r"^\d{4,6}$")
    description: str = Field(..., min_length=1, max_length=200)
    qty: float = Field(1, gt=0, le=1_000_000)
    unit_price_minor: int = Field(..., ge=0, le=10 ** 13)
    discount_pct: float = Field(0, ge=0, lt=100)
    tax_code: str = "vat"


class SalesInvoiceIn(BaseModel):
    company_id: str
    customer_code: str
    issue_date: date | None = None
    due: str = Field("net", pattern=r"^(immediate|net|by)$")
    due_days: int | None = Field(None, ge=0, le=365)
    due_date: date | None = None
    description: str | None = Field(None, max_length=300)
    lines: list[SalesLineIn] = Field(..., min_length=1, max_length=100)


def line_amounts(lines: list[SalesLineIn], rate_pct: float) -> list[dict]:
    """Amount after discount and the line's tax, each rounded per line (Manager sums rounded line taxes)."""
    from decimal import ROUND_HALF_UP, Decimal
    rows = []
    for ln in lines:
        if ln.tax_code not in TAX_CODES:
            raise HTTPException(400, f"Tax code must be one of {', '.join(TAX_CODES)}")
        gross = Decimal(str(ln.qty)) * ln.unit_price_minor
        amt = int((gross * (Decimal(100) - Decimal(str(ln.discount_pct))) / 100).quantize(Decimal(1), ROUND_HALF_UP))
        rate = Decimal(str(rate_pct)) if ln.tax_code == "vat" else Decimal(0)
        tax = int((Decimal(amt) * rate / 100).quantize(Decimal(1), ROUND_HALF_UP))
        rows.append({"amount_minor": amt, "tax_minor": tax})
    return rows


@router.post("/sales-invoices/preview")
async def preview_sales_invoice(body: SalesInvoiceIn, user: dict = Depends(require("finance", "edit"))):
    """What Create will post: the customer's currency, VAT rate, totals and the books-currency amount. Same maths as create."""
    ensure_company(user, body.company_id)
    cust = await db.customers.find_one({"code": body.customer_code, "company_id": body.company_id})
    if not cust:
        raise HTTPException(404, "Customer not found in that business")
    co = await company(body.company_id)
    export = (cust.get("country") or co["country"]) != co["country"]
    rate = 0.0 if export else await ledger.tax_rate(body.company_id)
    amounts = line_amounts(body.lines, rate)
    subtotal = sum(a["amount_minor"] for a in amounts)
    tax = sum(a["tax_minor"] for a in amounts)
    currency = cust.get("currency") or co["currency"]
    on = (body.issue_date or local_today()).isoformat()
    base_total, fx = (subtotal + tax, None)
    if currency != co["currency"]:
        base_total, fx = await convert(subtotal + tax, currency, co["currency"], on)
    return {"currency": currency, "books_currency": co["currency"], "vat_rate_pct": rate, "export": export,
            "lines": amounts, "subtotal_minor": subtotal, "tax_minor": tax, "total_minor": subtotal + tax,
            "books_total_minor": base_total, "fx_rate": fx}


@router.post("/sales-invoices")
async def create_sales_invoice(body: SalesInvoiceIn, user: dict = Depends(require("finance", "edit"))):
    """New Sales Invoice: one form that posts on Create, like Manager (no draft step). Corrections are credit notes."""
    ensure_company(user, body.company_id)
    cust = await db.customers.find_one({"code": body.customer_code, "company_id": body.company_id})
    if not cust:
        raise HTTPException(404, "Customer not found in that business")
    issue_on = (body.issue_date or local_today()).isoformat()
    if issue_on > local_today().isoformat():
        raise HTTPException(400, "Issue date can't be in the future")
    if body.due == "net":
        terms = body.due_days if body.due_days is not None else int(cust.get("payment_terms_days") or 30)
    elif body.due == "by":
        if not body.due_date:
            raise HTTPException(400, "Enter the due date")
        terms = (body.due_date - date.fromisoformat(issue_on)).days
        if terms < 0:
            raise HTTPException(400, "The due date is before the issue date")
    else:
        terms = 0
    accs = await ledger.accounts_map(body.company_id)
    for ln in body.lines:
        acc = accs.get(ln.account)
        if not acc or acc["type"] != "income" or not acc.get("active", True):
            raise HTTPException(400, f"Account {ln.account} isn't an active income account")
    co = await company(body.company_id)
    export = (cust.get("country") or co["country"]) != co["country"]
    rate = 0.0 if export else await ledger.tax_rate(body.company_id)
    amounts = line_amounts(body.lines, rate)
    lines = [{"sku": None, "description": ln.description, "category": None, "account": ln.account, "qty": ln.qty,
              "unit_price_minor": ln.unit_price_minor, "discount_pct": ln.discount_pct,
              "tax_code": "zero_rated" if export and ln.tax_code == "vat" else ln.tax_code, **a}
             for ln, a in zip(body.lines, amounts)]
    subtotal = sum(a["amount_minor"] for a in amounts)
    tax = sum(a["tax_minor"] for a in amounts)
    if subtotal <= 0:
        raise HTTPException(400, "The invoice total must be more than zero")
    by = actor(user)
    inv = await invoices._new_invoice(company_id=body.company_id, customer_code=cust["code"], customer_name=cust["name"],
                                      currency=cust.get("currency") or co["currency"], lines=lines, so=None,
                                      milestone=None, by=by)
    await db.invoices.update_one({"_id": inv["_id"]}, {"$set": {
        "tax_minor": tax, "tax_rate_pct": rate, "total_minor": subtotal + tax, "balance_minor": subtotal + tax,
        "terms_days": terms, "description": (body.description or "").strip() or None, "source": "accounting"}})
    inv = await invoices.issue(await db.invoices.find_one({"_id": inv["_id"]}), by=by, on=issue_on)
    # issue() reads 0 terms as the 30-day default; Manager's "Immediate" and "By" dates are exact
    due = (date.fromisoformat(inv["issue_date"]) + timedelta(days=terms)).isoformat()
    if inv["due_date"] != due:
        await db.invoices.update_one({"_id": inv["_id"]}, {"$set": {"due_date": due}})
        inv["due_date"] = due
    await audit.log(user, "invoice.created", "invoice", inv["_id"], after={"total_minor": inv["total_minor"],
                                                                          "number": inv["number"], "via": "accounting"},
                    company_id=body.company_id)
    return invoices._view(inv)


# ---------- customers and suppliers with balances ----------

@router.get("/customers")
async def customers(company_id: str, q: str | None = None, user: dict = Depends(require("finance"))):
    """Manager's Customers tab: each customer with what it owes (open invoices) and how many invoices it has."""
    ensure_company(user, company_id)
    bal = {r["_id"]: r async for r in db.invoices.aggregate([
        {"$match": {"company_id": company_id, "status": {"$nin": ["draft", "issuing", "void", "voiding"]}}},
        {"$group": {"_id": "$customer_code", "invoices": {"$sum": 1},
                    "due": {"$sum": {"$cond": [{"$in": ["$status", ["issued", "partially_paid"]]}, "$balance_minor", 0]}},
                    "overdue": {"$sum": {"$cond": [{"$and": [{"$in": ["$status", ["issued", "partially_paid"]]},
                                                             {"$lt": ["$due_date", local_today().isoformat()]}]},
                                                   "$balance_minor", 0]}}}}])}
    f = {"company_id": company_id, **search(q, "name", "code")}
    items = []
    async for c in db.customers.find(f, {"code": 1, "name": 1, "currency": 1, "email": 1, "active": 1, "country": 1}).sort("name", 1).limit(1000):
        b = bal.get(c["code"], {})
        items.append({"id": str(c["_id"]), "code": c["code"], "name": c["name"], "currency": c.get("currency"),
                      "country": c.get("country"), "active": c.get("active", True), "invoices": b.get("invoices", 0),
                      "balance_due_minor": b.get("due", 0), "overdue_minor": b.get("overdue", 0)})
    return {"items": items}


@router.get("/suppliers")
async def suppliers(company_id: str, q: str | None = None, user: dict = Depends(require("finance"))):
    """Manager's Suppliers tab: each supplier with what we owe it."""
    ensure_company(user, company_id)
    bal = {r["_id"]: r async for r in db.supplier_invoices.aggregate([
        {"$match": {"company_id": company_id, "ap": {"$exists": True}}},
        {"$group": {"_id": "$supplier_code", "invoices": {"$sum": 1},
                    "due": {"$sum": {"$cond": [{"$ne": ["$ap.status", "paid"]}, "$ap.balance_minor", 0]}}}}])}
    f = {"company_id": company_id, **search(q, "name", "code")}
    items = []
    async for s in db.suppliers.find(f, {"code": 1, "name": 1, "currency": 1, "email": 1}).sort("name", 1).limit(1000):
        b = bal.get(s["code"], {})
        items.append({"id": str(s["_id"]), "code": s["code"], "name": s["name"], "currency": s.get("currency"),
                      "email": s.get("email"), "invoices": b.get("invoices", 0), "balance_due_minor": b.get("due", 0)})
    return {"items": items}


# ---------- bank and cash accounts ----------

CASH_ACCOUNTS = ("1020", "1030")  # cash on hand, petty cash fund: Manager lists them beside the banks


async def _bank(company_id: str, bank_account_id: str | None) -> dict | None:
    if not bank_account_id:
        return None
    b = await db.bank_accounts.find_one({"_id": bank_account_id, "company_id": company_id})
    if not b:
        raise HTTPException(404, "Bank account not found in that business")
    return b


@router.get("/bank-accounts")
async def bank_accounts(company_id: str, user: dict = Depends(require("finance"))):
    """Bank accounts (statement balance, unmatched lines) and the ledger's cash accounts with their balances."""
    ensure_company(user, company_id)
    accs = await ledger.accounts_map(company_id)
    bal = {}
    for r in await ledger.balances(company_id, end=_next(local_today().isoformat())):
        bal[r["account"]] = bal.get(r["account"], 0) + ledger.natural(r)
    items = []
    async for b in db.bank_accounts.find({"company_id": company_id}).sort("name", 1):
        items.append({"id": b["_id"], "kind": "bank", "name": b["name"], "bank": b.get("bank"), "currency": b["currency"],
                      "gl_account": b.get("gl_account"), "statement_balance_minor": b.get("statement_balance_minor"),
                      "statement_date": b.get("statement_date"),
                      "unmatched": await db.bank_lines.count_documents({"bank_account_id": b["_id"], "status": "unmatched"})})
    co = await company(company_id)
    for code in CASH_ACCOUNTS:
        if code in accs:
            items.append({"id": f"gl:{code}", "kind": "cash", "name": accs[code]["name"], "currency": co["currency"],
                          "gl_account": code, "balance_minor": bal.get(code, 0)})
    return {"items": items, "bank_gl_balance_minor": bal.get(ACC["bank"], 0), "currency": co["currency"]}


def _cash_gl(company_id: str, ref: str, bank: dict | None) -> str:
    """The ledger account behind a 'received in / paid from' choice: a bank account or a cash account."""
    if ref.startswith("gl:") and ref[3:] in CASH_ACCOUNTS:
        return ref[3:]
    return (bank or {}).get("gl_account") or ACC["bank"]


# ---------- receipts (Manager: one receipt, many lines) ----------

class ReceiptLineIn(BaseModel):
    invoice_id: str | None = None
    account: str | None = Field(None, pattern=r"^\d{4,6}$")
    description: str | None = Field(None, max_length=200)
    amount_minor: int = Field(..., gt=0, le=10 ** 15)


class ReceiptIn(BaseModel):
    company_id: str
    date: dt.date | None = None
    reference: str | None = Field(None, max_length=80)
    received_in: str  # bank account id, or gl:1020 / gl:1030
    customer_code: str | None = None
    payer: str | None = Field(None, max_length=120)  # "Other" payer when there's no customer
    description: str | None = Field(None, max_length=300)
    lines: list[ReceiptLineIn] = Field(default_factory=list, max_length=100)
    unallocated_minor: int = Field(0, ge=0, le=10 ** 15)  # paid to the customer's oldest invoices first


async def _open_invoices(company_id: str, customer_code: str) -> list[dict]:
    return [i async for i in db.invoices.find({"company_id": company_id, "customer_code": customer_code,
                                               "status": {"$in": list(invoices.OPEN)}}).sort([("due_date", 1), ("issue_date", 1)])]


@router.get("/customers/{code}/open-invoices")
async def customer_open_invoices(code: str, company_id: str, user: dict = Depends(require("finance"))):
    """What a receipt can be allocated to: the customer's unpaid invoices, oldest due first."""
    ensure_company(user, company_id)
    return {"items": [invoices._view(i) for i in await _open_invoices(company_id, code)]}


@router.post("/receipts")
async def create_receipt(body: ReceiptIn, user: dict = Depends(require("finance", "edit"))):
    """New Receipt: allocate to invoices (partial allowed), to income or other accounts, and any amount left
    over to the customer's oldest unpaid invoices. Every invoice line goes through invoices.apply_receipt, which
    reserves the balance atomically, so two receipts can never overpay an invoice."""
    ensure_company(user, body.company_id)
    co = await company(body.company_id)
    on = (body.date or local_today()).isoformat()
    if on > local_today().isoformat():
        raise HTTPException(400, "Receipt date can't be in the future")
    bank = None if body.received_in.startswith("gl:") else await _bank(body.company_id, body.received_in)
    cash_gl = _cash_gl(body.company_id, body.received_in, bank)
    if not body.lines and not body.unallocated_minor:
        raise HTTPException(400, "Add at least one line or an amount")
    if body.unallocated_minor and not body.customer_code:
        raise HTTPException(400, "Choose the customer whose invoices the amount pays")
    cust = None
    if body.customer_code:
        cust = await db.customers.find_one({"code": body.customer_code, "company_id": body.company_id})
        if not cust:
            raise HTTPException(404, "Customer not found in that business")
    # plan every allocation before anything posts
    plan: list[tuple[dict, int]] = []
    accs = await ledger.accounts_map(body.company_id)
    acct_lines = []
    for ln in body.lines:
        if bool(ln.invoice_id) == bool(ln.account):
            raise HTTPException(400, "Each line pays either an invoice or an account")
        if ln.invoice_id:
            inv = await db.invoices.find_one({"_id": ln.invoice_id, "company_id": body.company_id})
            if not inv or inv["status"] not in invoices.OPEN:
                raise HTTPException(409, "An invoice on this receipt isn't open any more; reload and try again")
            if cust and inv["customer_code"] != cust["code"]:
                raise HTTPException(400, f"Invoice {inv['number']} belongs to another customer")
            plan.append((inv, ln.amount_minor))
        else:
            acc = accs.get(ln.account)
            if not acc or not acc.get("active", True) or acc.get("control") or ln.account == cash_gl:
                raise HTTPException(400, f"Account {ln.account} can't take a receipt line")
            acct_lines.append(ln)
    left = body.unallocated_minor
    if left:
        planned = {}
        for inv, amt in plan:
            planned[inv["_id"]] = planned.get(inv["_id"], 0) + amt
        for inv in await _open_invoices(body.company_id, cust["code"]):
            room = inv["balance_minor"] - planned.get(inv["_id"], 0)
            if left <= 0 or room <= 0:
                continue
            take = min(room, left)
            plan.append((inv, take))
            left -= take
        if left > 0:
            raise HTTPException(400, f"{left / 100:,.2f} is more than this customer still owes; put it on an account line")
    currencies = {inv["currency"] for inv, _ in plan} | ({co["currency"]} if acct_lines else set())
    if len(currencies) > 1:
        raise HTTPException(400, "A receipt is in one currency; record invoices in other currencies on separate receipts")
    currency = currencies.pop()
    if bank and bank["currency"] != currency:
        raise HTTPException(400, f"{bank['name']} is a {bank['currency']} account; this receipt is in {currency}")
    by = actor(user)
    group_id = new_id("rcg")
    number = await seq.next_number("RC", body.company_id)
    ref = (body.reference or number).strip()
    group = {"group_id": group_id, "group_number": number, "received_in": body.received_in,
             "description": body.description, "payer": (cust or {}).get("name") or body.payer}
    done = []
    try:
        for inv, amt in plan:
            fresh = await db.invoices.find_one({"_id": inv["_id"]})
            rcp = await invoices.apply_receipt(fresh, amount_minor=amt, on=on, by=by, method="bank_transfer", reference=ref,
                                               cash_account=cash_gl)
            await db.receipts.update_one({"_id": rcp["_id"]}, {"$set": group})
            done.append(rcp["_id"])
        if acct_lines:
            total = sum(ln.amount_minor for ln in acct_lines)
            rid = new_id("rcp")
            je = await ledger.post(company_id=body.company_id, on=on, lines=[
                {"account": cash_gl, "debit_minor": total, "dims": {"bank_account": body.received_in}},
                *({"account": ln.account, "credit_minor": ln.amount_minor, "memo": ln.description} for ln in acct_lines)],
                memo=f"Receipt {ref} {group['payer'] or ''}".strip(), source={"type": "receipt", "id": rid, "number": number},
                idempotency_key=f"receipt:{rid}", by=by)
            await db.receipts.insert_one({
                "_id": rid, "company_id": body.company_id, "customer_code": (cust or {}).get("code"),
                "customer_name": group["payer"], "invoice_id": None, "invoice_number": None, "currency": currency,
                "amount_minor": total, "date": je["date"], "method": "bank_transfer", "reference": ref,
                "payment_id": None, "bank_line_id": None, "functional_minor": total, "fx_diff_minor": 0,
                "entry_id": je["_id"], "reconciled": False, "recorded_by": by, "created_at": now(),
                "lines": [ln.model_dump(exclude={"invoice_id"}) for ln in acct_lines], **group})
            done.append(rid)
    except HTTPException as e:
        if done:  # earlier lines are already in the books; say so instead of pretending nothing happened
            raise HTTPException(e.status_code, f"{e.detail}. Receipt {number} was recorded for the lines before this one")
        raise
    await audit.log(user, "receipt.created", "receipt", group_id, after={"number": number, "lines": len(done)},
                    company_id=body.company_id)
    return await get_receipt(group_id, user)


def _group_view(rows: list[dict]) -> dict:
    first = rows[0]
    lines = []
    for r in rows:
        if r.get("invoice_id"):
            lines.append({"kind": "invoice", "invoice_id": r["invoice_id"], "invoice_number": r.get("invoice_number"),
                          "account": "Accounts receivable", "amount_minor": r["amount_minor"]})
        for ln in r.get("lines") or []:
            lines.append({"kind": "account", "account": ln["account"], "description": ln.get("description"),
                          "amount_minor": ln["amount_minor"]})
    return {"id": first.get("group_id") or first["_id"], "number": first.get("group_number") or first.get("reference"),
            "date": first["date"], "reference": first.get("reference"), "received_in": first.get("received_in"),
            "payer": first.get("payer") or first.get("customer_name"), "customer_code": first.get("customer_code"),
            "description": first.get("description"), "currency": first["currency"],
            "amount_minor": sum(r["amount_minor"] for r in rows), "cleared": all(r.get("reconciled") for r in rows),
            "lines": lines, "entry_ids": [r.get("entry_id") for r in rows if r.get("entry_id")]}


@router.get("/receipts")
async def list_receipts(company_id: str, q: str | None = None, limit: int = 300, date_from: date | None = None,
                        date_to: date | None = None, user: dict = Depends(require("finance"))):
    """Receipts tab: one row per receipt (a P12 receipt groups its lines; older receipts are one invoice each).
    `date_from`/`date_to` (inclusive) let Command Deck's collections figure open the receipts it adds up (P21 D)."""
    ensure_company(user, company_id)
    f = {"company_id": company_id, **search(q, "reference", "customer_name", "invoice_number", "group_number", "payer")}
    if date_from or date_to:
        f["date"] = {**({"$gte": date_from.isoformat()} if date_from else {}), **({"$lte": date_to.isoformat()} if date_to else {})}
    groups: dict[str, list] = {}
    async for r in db.receipts.find(f).sort([("date", -1), ("created_at", -1)]).limit(min(max(limit, 1), 1000)):
        # older receipts are one invoice each; one bank payment split over invoices shares reference, date and payer
        key = r.get("group_id") or (f"{r['reference']}|{r.get('date')}|{r.get('customer_code')}" if r.get("reference") and r.get("customer_code") else r["_id"])
        groups.setdefault(key, []).append(r)
    banks = {b["_id"]: b["name"] async for b in db.bank_accounts.find({"company_id": company_id}, {"name": 1})}
    items = []
    for rows in groups.values():
        if not all(r.get("date") and r.get("currency") and r.get("amount_minor") is not None for r in rows):
            log.warning("receipts list: skipped incomplete receipt %s", [r["_id"] for r in rows])
            continue  # one malformed row must not take the whole list down
        v = _group_view(rows)
        v["received_in_name"] = banks.get(v["received_in"]) or {"gl:1020": "Cash on hand", "gl:1030": "Petty cash fund"}.get(
            v["received_in"] or "", "Bank")
        items.append(v)
    return {"items": items}


@router.get("/receipts/{rid}")
async def get_receipt(rid: str, user: dict = Depends(require("finance"))):
    rows = [r async for r in db.receipts.find({"$or": [{"group_id": rid}, {"_id": rid}]}).sort("created_at", 1)]
    if not rows:
        raise HTTPException(404, "Receipt not found")
    ensure_company(user, rows[0]["company_id"])
    first = rows[0]
    if not first.get("group_id") and first.get("reference") and first.get("customer_code"):  # same grouping as the list
        rows = [r async for r in db.receipts.find({"company_id": first["company_id"], "reference": first["reference"],
                                                   "date": first.get("date"), "customer_code": first["customer_code"],
                                                   "group_id": {"$in": [None, ""]}}).sort("created_at", 1)] or rows
    return _group_view(rows)


# ---------- payments (supplier invoices or accounts; every payment waits for approval, AI-07) ----------

class PaymentLineIn(BaseModel):
    supplier_invoice_id: str | None = None
    account: str | None = Field(None, pattern=r"^\d{4,6}$")
    description: str | None = Field(None, max_length=200)
    amount_minor: int = Field(..., gt=0, le=10 ** 15)


class PaymentIn(BaseModel):
    company_id: str
    date: dt.date | None = None
    paid_from: str
    payee: str | None = Field(None, max_length=120)
    description: str | None = Field(None, max_length=300)
    lines: list[PaymentLineIn] = Field(..., min_length=1, max_length=100)


@router.get("/suppliers/{code}/open-invoices")
async def supplier_open_invoices(code: str, company_id: str, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    rows = db.supplier_invoices.find({"company_id": company_id, "supplier_code": code, "ap": {"$exists": True},
                                      "ap.status": {"$ne": "paid"}}).sort("ap.due_date", 1)
    return {"items": [{"id": i["_id"], "invoice_no": i["invoice_no"], "currency": i["currency"], "due_date": i["ap"]["due_date"],
                       "balance_minor": i["ap"]["balance_minor"],
                       "unscheduled_minor": i["ap"]["balance_minor"] - (i["ap"].get("scheduled_minor") or 0)}
                      async for i in rows]}


@router.post("/payments")
async def create_payment(body: PaymentIn, user: dict = Depends(require("finance", "create"))):
    """New Payment: supplier invoice lines are scheduled on the payables (one approval each, as before); account
    lines make one direct payment with its own approval. Nothing leaves the bank until approved and marked paid."""
    ensure_company(user, body.company_id)
    co = await company(body.company_id)
    pay_date = (body.date or local_today()).isoformat()
    bank = None if body.paid_from.startswith("gl:") else await _bank(body.company_id, body.paid_from)
    cash_gl = _cash_gl(body.company_id, body.paid_from, bank)
    accs = await ledger.accounts_map(body.company_id)
    inv_lines, acct_lines = [], []
    for ln in body.lines:
        if bool(ln.supplier_invoice_id) == bool(ln.account):
            raise HTTPException(400, "Each line pays either a supplier invoice or an account")
        if ln.supplier_invoice_id:
            inv = await db.supplier_invoices.find_one({"_id": ln.supplier_invoice_id, "company_id": body.company_id})
            if not inv or not inv.get("ap") or inv["ap"]["status"] == "paid":
                raise HTTPException(409, "A supplier invoice on this payment isn't open any more")
            inv_lines.append((inv, ln))
        else:
            acc = accs.get(ln.account)
            if not acc or not acc.get("active", True) or acc.get("control") or ln.account == cash_gl:
                raise HTTPException(400, f"Account {ln.account} can't take a payment line")
            acct_lines.append(ln)
    currencies = {inv["currency"] for inv, _ in inv_lines} | ({co["currency"]} if acct_lines else set())
    if len(currencies) > 1:
        raise HTTPException(400, "A payment is in one currency; pay invoices in other currencies separately")
    currency = currencies.pop()
    if bank and bank["currency"] != currency:
        raise HTTPException(400, f"{bank['name']} is a {bank['currency']} account; this payment is in {currency}")
    number = await seq.next_number("PV", body.company_id)
    group = {"group_id": new_id("pyg"), "group_number": number, "paid_from": body.paid_from,
             "description": body.description}
    made = []
    for inv, ln in inv_lines:
        p = await invoices.schedule_payment(inv, amount_minor=ln.amount_minor, pay_date=pay_date,
                                            bank_account_id=None if body.paid_from.startswith("gl:") else body.paid_from,
                                            note=body.description, user=user, group=group)
        made.append(p)
    if acct_lines:
        total = sum(ln.amount_minor for ln in acct_lines)
        payee = (body.payee or "").strip() or None
        pmt = {"_id": new_id("app"), "number": await seq.next_number("PAY", body.company_id), "kind": "direct",
               "company_id": body.company_id, "supplier_invoice_id": None, "invoice_no": None, "supplier_code": None,
               "supplier_name": payee, "payee": payee, "currency": currency, "amount_minor": total,
               "lines": [ln.model_dump(exclude={"supplier_invoice_id"}) for ln in acct_lines], "pay_date": pay_date,
               "bank_account_id": None if body.paid_from.startswith("gl:") else body.paid_from, "note": body.description,
               "status": "pending_approval", "requested_by": actor(user), "created_at": now(), **group}
        await db.ap_payments.insert_one(pmt)
        apr = await approvals.request(doc_type="payment", doc_id=pmt["_id"], title=f"Pay {payee or 'expenses'} {number}",
                                      requester=user, amount_minor=total, currency=currency, company_id=body.company_id,
                                      reason=body.description, link="/finance/payments")
        await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {
            "approval_id": apr["_id"], **({"status": "approved"} if apr["status"] == "approved" else {})}})
        made.append(await db.ap_payments.find_one({"_id": pmt["_id"]}))
    await audit.log(user, "payment.created", "payment", group["group_id"], after={"number": number, "lines": len(made)},
                    company_id=body.company_id)
    return {"id": group["group_id"], "number": number, "payments": [_payment_view(p) for p in made]}


def _payment_view(p: dict) -> dict:
    return {"id": p["_id"], "number": p["number"], "group_number": p.get("group_number"), "kind": p.get("kind", "invoice"),
            "date": p.get("paid_date") or p.get("pay_date"), "status": p["status"], "payee": p.get("payee") or p.get("supplier_name"),
            "supplier_invoice_id": p.get("supplier_invoice_id"), "invoice_no": p.get("invoice_no"),
            "lines": p.get("lines"), "currency": p["currency"], "amount_minor": p["amount_minor"],
            "description": p.get("description") or p.get("note"), "paid_from": p.get("paid_from") or p.get("bank_account_id"),
            "cleared": bool(p.get("reconciled")), "approval_id": p.get("approval_id")}


@router.get("/payments")
async def list_payments(company_id: str, q: str | None = None, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    f = {"company_id": company_id, **search(q, "number", "supplier_name", "invoice_no", "payee", "group_number")}
    return {"items": [_payment_view(p) async for p in db.ap_payments.find(f).sort("created_at", -1).limit(500)]}


# ---------- inter account transfers ----------

class TransferIn(BaseModel):
    company_id: str
    date: dt.date | None = None
    from_account: str
    to_account: str
    amount_minor: int = Field(..., gt=0, le=10 ** 15)
    description: str | None = Field(None, max_length=200)


@router.post("/transfers")
async def create_transfer(body: TransferIn, user: dict = Depends(require("finance", "edit"))):
    """Move money between two bank or cash accounts: one balanced entry, tagged with both accounts."""
    ensure_company(user, body.company_id)
    if body.from_account == body.to_account:
        raise HTTPException(400, "Choose two different accounts")
    co = await company(body.company_id)
    on = (body.date or local_today()).isoformat()
    if on > local_today().isoformat():
        raise HTTPException(400, "Transfer date can't be in the future")
    ends = []
    for ref in (body.from_account, body.to_account):
        b = None if ref.startswith("gl:") else await _bank(body.company_id, ref)
        if ref.startswith("gl:") and ref[3:] not in CASH_ACCOUNTS:
            raise HTTPException(400, "Unknown cash account")
        ends.append({"ref": ref, "gl": _cash_gl(body.company_id, ref, b),
                     "currency": b["currency"] if b else co["currency"], "name": b["name"] if b else None})
    if ends[0]["currency"] != ends[1]["currency"]:
        raise HTTPException(400, "Transfers between currencies aren't supported yet (PLACEHOLDER); record two entries")
    accs = await ledger.accounts_map(body.company_id)
    for e in ends:
        e["name"] = e["name"] or accs[e["gl"]]["name"]
    amt_f, rate = await convert(body.amount_minor, ends[0]["currency"], co["currency"], on)
    tid = new_id("trf")
    number = await seq.next_number("TRF", body.company_id)
    je = await ledger.post(company_id=body.company_id, on=on, lines=[
        {"account": ends[1]["gl"], "debit_minor": amt_f, "dims": {"bank_account": ends[1]["ref"]}},
        {"account": ends[0]["gl"], "credit_minor": amt_f, "dims": {"bank_account": ends[0]["ref"]}}],
        memo=f"Transfer {number}: {ends[0]['name']} to {ends[1]['name']}", source={"type": "transfer", "id": tid, "number": number},
        idempotency_key=f"transfer:{tid}", by=actor(user),
        txn={"currency": ends[0]["currency"], "amount_minor": body.amount_minor, "rate": rate})
    doc = {"_id": tid, "number": number, "company_id": body.company_id, "date": je["date"], "from": ends[0], "to": ends[1],
           "currency": ends[0]["currency"], "amount_minor": body.amount_minor, "description": body.description,
           "entry_id": je["_id"], "created_by": actor(user), "created_at": now()}
    await db.account_transfers.insert_one(doc)
    await audit.log(user, "transfer.created", "account_transfer", tid, after={"number": number, "amount_minor": body.amount_minor},
                    company_id=body.company_id)
    return {**doc, "id": doc.pop("_id")}


@router.get("/transfers")
async def list_transfers(company_id: str, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    return {"items": [{**t, "id": t.pop("_id")} async for t in db.account_transfers.find({"company_id": company_id})
                      .sort([("date", -1), ("created_at", -1)]).limit(500)]}


# ---------- bank reconciliations ----------

class ReconIn(BaseModel):
    company_id: str
    bank_account_id: str
    date: dt.date
    statement_balance_minor: int = Field(..., ge=-(10 ** 15), le=10 ** 15)


async def _book_balance(company_id: str, bank: dict, on: str) -> tuple[int | None, str | None]:
    """The ledger's balance for this bank, when the ledger can tell it apart from the company's other banks."""
    co = await company(company_id)
    if bank["currency"] != co["currency"]:
        return None, "This account isn't in the company's currency; the ledger keeps cash in the company's currency"
    peers = await db.bank_accounts.count_documents({"company_id": company_id, "gl_account": bank.get("gl_account") or ACC["bank"],
                                                    "active": {"$ne": False}})
    if peers > 1:
        return None, "Several banks share one ledger account (PLACEHOLDER chart of accounts); reconcile by statement lines"
    return await ledger.account_balance(company_id, bank.get("gl_account") or ACC["bank"], on), None


@router.post("/bank-reconciliations")
async def create_reconciliation(body: ReconIn, user: dict = Depends(require("finance", "edit"))):
    """New Bank Reconciliation: statement balance on a date against the books; the discrepancy is what's left to find."""
    ensure_company(user, body.company_id)
    bank = await _bank(body.company_id, body.bank_account_id)
    on = body.date.isoformat()
    book, note = await _book_balance(body.company_id, bank, on)
    unmatched = [ln async for ln in db.bank_lines.find({"bank_account_id": bank["_id"], "status": "unmatched", "date": {"$lte": on}},
                                                       {"amount_minor": 1})]
    doc = {"_id": new_id("brc"), "company_id": body.company_id, "bank_account_id": bank["_id"], "bank_name": bank["name"],
           "currency": bank["currency"], "date": on, "statement_balance_minor": body.statement_balance_minor,
           "book_balance_minor": book, "discrepancy_minor": None if book is None else body.statement_balance_minor - book,
           "unmatched_lines": len(unmatched), "unmatched_minor": sum(ln["amount_minor"] for ln in unmatched), "note": note,
           "created_by": actor(user), "created_at": now()}
    doc["status"] = "reconciled" if (doc["discrepancy_minor"] == 0 if book is not None else not unmatched) else "not_reconciled"
    await db.bank_reconciliations.insert_one(doc)
    await audit.log(user, "bank_reconciliation.created", "bank_reconciliation", doc["_id"],
                    after={"status": doc["status"], "discrepancy_minor": doc["discrepancy_minor"]}, company_id=body.company_id)
    return {**doc, "id": doc.pop("_id")}


@router.get("/bank-reconciliations")
async def list_reconciliations(company_id: str, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    return {"items": [{**r, "id": r.pop("_id")} async for r in db.bank_reconciliations.find({"company_id": company_id})
                      .sort([("date", -1), ("created_at", -1)]).limit(500)]}
