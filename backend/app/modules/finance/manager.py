"""/api/accounting: the Manager.io-style accounting area (P12), part of the finance module.

JB Elite's accountants already work in Manager.io, so this area copies its tabs, Summary and reports. It reads
the books only through the finance ledger (`finance/ledger.balances`) and posts only through `finance/ledger.post`;
it never edits journal entries. RBAC uses the existing `finance` module."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.core.rbac import require
from app.modules.common import ensure_company
from app.modules.finance import ledger
from app.modules.finance.common import company
from app.modules.finance.ledger import finance_manager

router = APIRouter(prefix="/accounting", tags=["accounting"])

# Manager's tab list, in Manager's order. `coll` is counted per company for the badge; None shows no badge.
TABS = [
    ("summary", "Summary", None),
    ("bank-accounts", "Bank and Cash Accounts", "bank_accounts"),
    ("receipts", "Receipts", "receipts"),
    ("payments", "Payments", "ap_payments"),
    ("transfers", "Inter Account Transfers", "account_transfers"),
    ("bank-reconciliations", "Bank Reconciliations", "bank_reconciliations"),
    ("customers", "Customers", "customers"),
    ("sales-quotes", "Sales Quotes", "quotations"),
    ("sales-invoices", "Sales Invoices", "invoices"),
    ("credit-notes", "Credit Notes", "credit_notes"),
    ("suppliers", "Suppliers", "suppliers"),
    ("purchase-orders", "Purchase Orders", "purchase_orders"),
    ("purchase-invoices", "Purchase Invoices", "supplier_invoices"),
    ("debit-notes", "Debit Notes", "debit_notes"),
    ("inventory-items", "Inventory Items", "inventory_items"),
    ("employees", "Employees", "employees"),
    ("payslips", "Payslips", "payslips"),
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
    if earnings:
        eq_rows.append({"account": None, "name": "Earnings to date", "amount_minor": earnings})
    equity = _group("equity", "Equity", eq_rows)
    income = _group("income", "Income", rows(pl, "income"))
    cogs = _group("cost_of_sales", "Cost of Sales", rows(pl, "expense", pred=lambda r: r["account"].startswith("5")), -1)
    expenses = _group("expenses", "Expenses", rows(pl, "expense", pred=lambda r: not r["account"].startswith("5")), -1)
    gross = income["total_minor"] - cogs["total_minor"]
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
