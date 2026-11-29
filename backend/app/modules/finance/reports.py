"""FIN-06 financial statements, FIN-07 budget against actual, FIN-08 segment reporting, FIN-09 consolidation.

Everything is read from `journal_entries`, so the statements always agree with the ledger. Single-company
statements are in that company's currency. The consolidated view (PLT-04 + FIN-09) translates each
company to PHP at BSP rates: income and expenses at the period's average rate, balance sheet items at the
closing rate, earnings at the average rate since the first posting, and the difference shown as the
translation reserve (CTA). Intercompany accounts are eliminated."""

import math
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.core.money import to_minor
from app.core.rbac import require
from app.importers.engine import read_rows
from app.modules.common import ensure_company
from app.modules.field.common import period_range
from app.modules.finance import ledger
from app.modules.finance.common import (DEFAULT_FINANCE_ALERTS, average_rate, closing_rate, company, translate)
from app.rules import get

router = APIRouter(prefix="/finance", tags=["finance"])
GROUP = "consolidated"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _period(period: str | None) -> tuple[str, str, int, str]:
    try:
        res = period_range(period)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not 1900 <= int(res[0][:4]) <= 2100:
        raise HTTPException(400, "period must be between 1900 and 2100")
    return res


def _as_of(d: date | None) -> str:
    if d and not 1900 <= d.year <= 2100:
        raise HTTPException(400, "as_of must be a real date between 1900 and 2100")
    return (d or date.today()).isoformat()


def _prior(start: str, months: int) -> tuple[str, str]:
    s = date.fromisoformat(start)
    m = s.month - 1 - months
    ps = date(s.year + m // 12, m % 12 + 1, 1)
    return ps.isoformat(), start


def _next_day(d: str) -> str:
    return (date.fromisoformat(d) + timedelta(days=1)).isoformat()


async def companies_for(user: dict, company_id: str) -> list[dict]:
    if company_id == GROUP:
        f = {} if "*" in (user.get("company_ids") or []) else {"_id": {"$in": user.get("company_ids") or []}}
        return [c async for c in db.companies.find(f).sort("_id", 1)]
    ensure_company(user, company_id)
    return [await company(company_id)]


# ---------- per-company building blocks (company currency) ----------

async def pnl_rows(company_id: str, start: str, end: str) -> list[dict]:
    rows = await ledger.balances(company_id, start=start, end=end)
    return [{"account": r["account"], "name": r["name"], "type": r["type"], "ic": r.get("ic", False),
             "amount_minor": ledger.natural(r)} for r in rows if r["type"] in ("income", "expense")]


async def bs_rows(company_id: str, as_of: str) -> list[dict]:
    rows = await ledger.balances(company_id, end=_next_day(as_of))
    return [{"account": r["account"], "name": r["name"], "type": r["type"], "cf": r.get("cf"), "ic": r.get("ic", False),
             "amount_minor": ledger.natural(r)} for r in rows]


def _merge(rows: list[dict]) -> list[dict]:
    by: dict[str, dict] = {}
    for r in rows:
        x = by.setdefault(r["account"], {**r, "amount_minor": 0})
        x["amount_minor"] += r["amount_minor"]
    return sorted([r for r in by.values() if r["amount_minor"]], key=lambda r: r["account"])


def _pnl_shape(rows: list[dict]) -> dict:
    income = [r for r in rows if r["type"] == "income"]
    cogs = [r for r in rows if r["type"] == "expense" and r["account"].startswith("5")]
    opex = [r for r in rows if r["type"] == "expense" and not r["account"].startswith("5")]
    ti, tc, to = (sum(r["amount_minor"] for r in g) for g in (income, cogs, opex))
    return {"income": income, "cost_of_sales": cogs, "expenses": opex, "total_income_minor": ti,
            "total_cost_of_sales_minor": tc, "gross_profit_minor": ti - tc, "total_expenses_minor": to,
            "net_income_minor": ti - tc - to}


async def _translated_pnl(cos: list[dict], start: str, end: str) -> tuple[list[dict], dict]:
    rows, rates = [], {}
    for c in cos:
        rate = await average_rate(c["currency"], start, end)
        rates[c["_id"]] = str(rate.quantize(Decimal("0.0001")))
        for r in await pnl_rows(c["_id"], start, end):
            rows.append({**r, "company_id": c["_id"], "amount_minor": translate(r["amount_minor"], c["currency"], rate)})
    return rows, rates


# ---------- statements ----------

@router.get("/statements/pnl")
async def profit_and_loss(company_id: str, period: str | None = None, user: dict = Depends(require("finance"))):
    start, end, months, label = _period(period)
    ps, pe = _prior(start, months)
    cos = await companies_for(user, company_id)
    if company_id == GROUP:
        cur_rows, rates = await _translated_pnl(cos, start, end)
        prev_rows, _ = await _translated_pnl(cos, ps, pe)
        elim = sum(r["amount_minor"] * (1 if r["type"] == "income" else -1) for r in cur_rows if r["ic"])
        cur = _pnl_shape(_merge([r for r in cur_rows if not r["ic"]]))
        prev = _pnl_shape(_merge([r for r in prev_rows if not r["ic"]]))
        cur["eliminated_intercompany_net_minor"] = elim
        currency = "PHP"
        by_company = {}
        for c in cos:
            by_company[c["_id"]] = _pnl_shape(_merge([r for r in cur_rows if r["company_id"] == c["_id"]]))["net_income_minor"]
        extra = {"rates": rates, "net_by_company_php_minor": by_company}
    else:
        c = cos[0]
        cur = _pnl_shape(_merge(await pnl_rows(c["_id"], start, end)))
        prev = _pnl_shape(_merge(await pnl_rows(c["_id"], ps, pe)))
        currency, extra = c["currency"], {}
    return {"company_id": company_id, "currency": currency, "period": label, "start": start, "end": end,
            "current": cur, "prior": prev, "prior_period": {"start": ps, "end": pe}, **extra}


def _bs_shape(rows: list[dict], earnings: int, cta: int = 0, ic_diff: int = 0) -> dict:
    assets = [r for r in rows if r["type"] == "asset"]
    liabilities = [r for r in rows if r["type"] == "liability"]
    equity = [r for r in rows if r["type"] == "equity"]
    ta, tl = sum(r["amount_minor"] for r in assets), sum(r["amount_minor"] for r in liabilities)
    te = sum(r["amount_minor"] for r in equity) + earnings + cta + ic_diff
    return {"assets": assets, "liabilities": liabilities, "equity": equity, "earnings_minor": earnings,
            "translation_reserve_minor": cta, "intercompany_difference_minor": ic_diff, "total_assets_minor": ta,
            "total_liabilities_minor": tl, "total_equity_minor": te, "balanced": ta == tl + te}


@router.get("/statements/balance-sheet")
async def balance_sheet(company_id: str, as_of: date | None = None, user: dict = Depends(require("finance"))):
    on = _as_of(as_of)
    cos = await companies_for(user, company_id)
    if company_id != GROUP:
        c = cos[0]
        rows = await bs_rows(c["_id"], on)
        earnings = sum(r["amount_minor"] * (1 if r["type"] == "income" else -1) for r in rows
                       if r["type"] in ("income", "expense"))
        shaped = _bs_shape(_merge([r for r in rows if r["type"] in ("asset", "liability", "equity")]), earnings)
        return {"company_id": company_id, "currency": c["currency"], "as_of": on, **shaped}
    all_rows, rates, earnings, cta, ic_a, ic_l = [], {}, 0, 0, 0, 0
    for c in cos:
        rows = await bs_rows(c["_id"], on)
        if not rows:
            continue
        rate = await closing_rate(c["currency"], on)
        first = await db.journal_entries.find_one({"company_id": c["_id"]}, {"date": 1}, sort=[("date", 1)])
        avg = await average_rate(c["currency"], first["date"], _next_day(on))
        rates[c["_id"]] = {"closing": str(rate.quantize(Decimal("0.0001"))), "average": str(avg.quantize(Decimal("0.0001")))}
        local_earn = sum(r["amount_minor"] * (1 if r["type"] == "income" else -1) for r in rows
                         if r["type"] in ("income", "expense") and not r["ic"])  # intercompany P&L eliminated
        e_avg = translate(local_earn, c["currency"], avg)
        e_close = translate(local_earn, c["currency"], rate)
        earnings += e_avg
        cta += e_close - e_avg
        for r in rows:
            if r["type"] not in ("asset", "liability", "equity"):
                continue
            t = translate(r["amount_minor"], c["currency"], rate)
            if r["ic"]:
                ic_a += t if r["type"] == "asset" else 0
                ic_l += t if r["type"] == "liability" else 0
                continue
            all_rows.append({**r, "amount_minor": t})
    merged = _merge(all_rows)
    # translating each company at its own rate keeps every company in balance; what's left after removing
    # intercompany balances is their mismatch, shown on its own line
    ic_diff = ic_l - ic_a
    # the translation reserve is the balancing figure by definition: rate differences on earnings
    # (average vs closing), the intercompany profit removed from earnings, and per-line rounding
    ta = sum(r["amount_minor"] for r in merged if r["type"] == "asset")
    tl = sum(r["amount_minor"] for r in merged if r["type"] == "liability")
    te = sum(r["amount_minor"] for r in merged if r["type"] == "equity")
    cta = ta - tl - te - earnings - ic_diff
    shaped = _bs_shape(merged, earnings, cta, ic_diff)
    return {"company_id": GROUP, "currency": "PHP", "as_of": on, "rates": rates,
            "eliminated_intercompany": {"receivable_minor": ic_a, "payable_minor": ic_l}, **shaped}


async def _cash_flow_company(c: dict, start: str, end: str, eliminate_ic: bool = False) -> dict:
    before = {r["account"]: r for r in await bs_rows(c["_id"], (date.fromisoformat(start) - timedelta(days=1)).isoformat())}
    after = {r["account"]: r for r in await bs_rows(c["_id"], (date.fromisoformat(end) - timedelta(days=1)).isoformat())}
    pnl = _pnl_shape(_merge([r for r in await pnl_rows(c["_id"], start, end) if not (eliminate_ic and r["ic"])]))
    sections = {"operating": [], "investing": [], "financing": []}
    cash_open = cash_close = 0
    for code in sorted(set(before) | set(after)):
        a, b = after.get(code), before.get(code)
        ref = a or b
        if ref["type"] in ("income", "expense") or (eliminate_ic and ref.get("ic")):
            continue
        delta = (a["amount_minor"] if a else 0) - (b["amount_minor"] if b else 0)
        if ref.get("cf") == "cash":
            cash_open += b["amount_minor"] if b else 0
            cash_close += a["amount_minor"] if a else 0
            continue
        effect = -delta if ref["type"] == "asset" else delta
        if effect:
            sections[ref.get("cf") or "operating"].append({"account": code, "name": ref["name"], "amount_minor": effect})
    op = pnl["net_income_minor"] + sum(x["amount_minor"] for x in sections["operating"])
    inv = sum(x["amount_minor"] for x in sections["investing"])
    fin = sum(x["amount_minor"] for x in sections["financing"])
    return {"net_income_minor": pnl["net_income_minor"], "operating": sections["operating"], "investing": sections["investing"],
            "financing": sections["financing"], "net_operating_minor": op, "net_investing_minor": inv,
            "net_financing_minor": fin, "net_change_minor": op + inv + fin, "cash_open_minor": cash_open,
            "cash_close_minor": cash_close, "reconciles": cash_open + op + inv + fin == cash_close}


@router.get("/statements/cash-flow")
async def cash_flow(company_id: str, period: str | None = None, user: dict = Depends(require("finance"))):
    """Indirect method: net income plus the change in each non-cash balance sheet account."""
    start, end, _months, label = _period(period)
    cos = await companies_for(user, company_id)
    if company_id != GROUP:
        c = cos[0]
        return {"company_id": company_id, "currency": c["currency"], "period": label, "start": start, "end": end,
                **await _cash_flow_company(c, start, end)}
    # consolidated: each company's flows at its average rate, cash at closing rates, FX effect as the balance
    total = {"net_income_minor": 0, "net_operating_minor": 0, "net_investing_minor": 0, "net_financing_minor": 0,
             "cash_open_minor": 0, "cash_close_minor": 0}
    lines: dict[str, dict] = {"operating": {}, "investing": {}, "financing": {}}
    ties = True
    for c in cos:
        # intercompany income and its receivable/payable leave together, so each company still ties to its cash
        cf = await _cash_flow_company(c, start, end, eliminate_ic=True)
        ties = ties and cf["reconciles"]
        avg = await average_rate(c["currency"], start, end)
        open_r = await closing_rate(c["currency"], (date.fromisoformat(start) - timedelta(days=1)).isoformat())
        close_r = await closing_rate(c["currency"], (date.fromisoformat(end) - timedelta(days=1)).isoformat())
        # net income line by line, exactly as the consolidated P&L translates it (no rounding drift between them)
        ni = sum(translate(r["amount_minor"], c["currency"], avg) * (1 if r["type"] == "income" else -1)
                 for r in await pnl_rows(c["_id"], start, end) if not r["ic"])
        total["net_income_minor"] += ni
        total["net_operating_minor"] += ni
        total["cash_open_minor"] += translate(cf["cash_open_minor"], c["currency"], open_r)
        total["cash_close_minor"] += translate(cf["cash_close_minor"], c["currency"], close_r)
        for sec in lines:
            for x in cf[sec]:
                y = lines[sec].setdefault(x["account"], {"account": x["account"], "name": x["name"], "amount_minor": 0})
                t = translate(x["amount_minor"], c["currency"], avg)
                y["amount_minor"] += t
                total[f"net_{sec}_minor"] += t
    flows = total["net_operating_minor"] + total["net_investing_minor"] + total["net_financing_minor"]
    fx_effect = total["cash_close_minor"] - total["cash_open_minor"] - flows
    return {"company_id": GROUP, "currency": "PHP", "period": label, "start": start, "end": end, **total,
            **{sec: sorted(v.values(), key=lambda x: x["account"]) for sec, v in lines.items()},
            "fx_effect_minor": fx_effect, "net_change_minor": flows + fx_effect, "reconciles": ties}


# ---------- FIN-08 segments ----------

SEGMENT_DIMS = {"company": None, "department": "department", "product_line": "product_line", "supplier": "supplier",
                "customer": "customer", "country": "country"}


@router.get("/segments")
async def segments(by: str = Query("product_line"), period: str | None = None, company_id: str = GROUP,
                   user: dict = Depends(require("finance"))):
    """Revenue, costs and purchases per segment, in PHP at the period's average BSP rate."""
    if by not in SEGMENT_DIMS:
        raise HTTPException(400, f"by must be one of {', '.join(SEGMENT_DIMS)}")
    start, end, _m, label = _period(period)
    cos = await companies_for(user, company_id)
    names = {}
    if by == "customer":
        names = {c["code"]: c["name"] async for c in db.customers.find({}, {"code": 1, "name": 1})}
    elif by == "supplier":
        names = {s["code"]: s["name"] async for s in db.suppliers.find({}, {"code": 1, "name": 1})}
    segs: dict[str, dict] = {}
    for c in cos:
        rate = await average_rate(c["currency"], start, end)
        rows = await ledger.balances(c["_id"], start=start, end=end, group_dim=SEGMENT_DIMS[by])
        for r in rows:
            if r.get("ic"):
                continue
            key = c["_id"] if by == "company" else (r.get("seg") or "Unassigned")
            s = segs.setdefault(key, {"segment": key, "name": names.get(key, key), "revenue_minor": 0, "cost_of_sales_minor": 0,
                                      "expenses_minor": 0, "purchases_minor": 0})
            amt = translate(ledger.natural(r), c["currency"], rate)
            if r["type"] == "income":
                s["revenue_minor"] += amt
            elif r["type"] == "expense":
                s["cost_of_sales_minor" if r["account"].startswith("5") else "expenses_minor"] += amt
            elif r["account"] == "2000":  # credits to payables = purchases invoiced
                s["purchases_minor"] += translate(r["credit_minor"], c["currency"], rate)
    items = []
    for s in segs.values():
        s["gross_profit_minor"] = s["revenue_minor"] - s["cost_of_sales_minor"]
        s["net_minor"] = s["gross_profit_minor"] - s["expenses_minor"]
        s["margin_pct"] = round(s["gross_profit_minor"] / s["revenue_minor"] * 100, 1) if s["revenue_minor"] else None
        if any(s[k] for k in ("revenue_minor", "cost_of_sales_minor", "expenses_minor", "purchases_minor")):
            items.append(s)
    items.sort(key=lambda s: -(s["revenue_minor"] or s["purchases_minor"] or s["expenses_minor"]))
    return {"by": by, "period": label, "currency": "PHP", "company_id": company_id, "items": items}


# ---------- FIN-07 budgets ----------

class BudgetIn(BaseModel):
    company_id: str
    year: int = Field(..., ge=2020, le=2100)
    account: str = Field(..., pattern=r"^\d{4,6}$")
    department: str | None = Field(None, max_length=40)
    months: list[int] = Field(..., min_length=12, max_length=12)


def _bid(company_id: str, year: int, account: str, department: str | None) -> str:
    return f"{company_id}:{year}:{account}:{department or '-'}"


async def _save_budget(b: BudgetIn, user: dict) -> dict:
    accs = await ledger.accounts_map(b.company_id)
    acc = accs.get(b.account)
    if not acc or acc["type"] not in ("income", "expense"):
        raise HTTPException(400, f"Account {b.account} isn't an income or expense account")
    if any(m < 0 for m in b.months):
        raise HTTPException(400, "Budget amounts must be 0 or more")
    if any(m > 10 ** 14 for m in b.months):
        raise HTTPException(400, "Budget amounts must be under 1 trillion")
    doc = {"_id": _bid(b.company_id, b.year, b.account, b.department), "company_id": b.company_id, "year": b.year,
           "account": b.account, "account_name": acc["name"], "type": acc["type"], "department": b.department,
           "months": b.months, "currency": (await company(b.company_id))["currency"], "updated_by": {"id": user["_id"],
                                                                                                      "name": user.get("name")},
           "updated_at": now()}
    before = await db.budgets.find_one({"_id": doc["_id"]}, {"months": 1})
    await db.budgets.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    await audit.log(user, "budget.saved", "budget", doc["_id"], before=before, after={"months": b.months},
                    company_id=b.company_id)
    return doc


@router.get("/budgets")
async def list_budgets(company_id: str, year: int = Query(default_factory=lambda: date.today().year, ge=2020, le=2100),
                       user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    items = [{**b, "id": b.pop("_id"), "total_minor": sum(b["months"])}
             async for b in db.budgets.find({"company_id": company_id, "year": year}).sort([("account", 1), ("department", 1)])]
    return {"items": items, "currency": (await company(company_id))["currency"], "year": year}


@router.put("/budgets")
async def put_budget(body: BudgetIn, user: dict = Depends(require("finance", "edit"))):
    ensure_company(user, body.company_id)
    doc = await _save_budget(body, user)
    return {**doc, "id": doc.pop("_id")}


@router.post("/budgets/import")
async def import_budgets(company_id: str, year: int, file: UploadFile = File(...),
                         user: dict = Depends(require("finance", "edit"))):
    """CSV/Excel: account, department (optional), jan..dec in major units."""
    ensure_company(user, company_id)
    cur = (await company(company_id))["currency"]
    try:
        rows = read_rows(file.filename or "budget.csv", await file.read())
    except Exception:
        raise HTTPException(400, "Couldn't read that file. Use CSV or Excel (.xlsx).")
    if not 2020 <= year <= 2100:
        raise HTTPException(400, "Year must be between 2020 and 2100")
    if not rows:
        raise HTTPException(400, "The file has no rows")
    headers = {str(k).strip().lower()[:3] for k in rows[0] if k} | {str(k).strip().lower() for k in rows[0] if k}
    missing = [h for h in ["account", *MONTHS] if h not in headers]
    if missing:
        raise HTTPException(400, f"Missing columns: {', '.join(missing)}. Use account, department, jan ... dec.")
    saved, errors = 0, []
    for i, raw in enumerate(rows, start=2):
        r = {str(k).strip().lower()[:3] if str(k).strip().lower()[:3] in MONTHS else str(k).strip().lower(): v
             for k, v in raw.items() if k}
        acct = str(r.get("account") or "").strip()
        try:
            if not re.fullmatch(r"\d{4,6}", acct):
                raise ValueError(f"account '{acct}' should be a 4 to 6 digit account code")
            months = []
            for m in MONTHS:
                raw_v = str(r.get(m) if r.get(m) is not None else 0).replace(",", "").strip() or "0"
                try:
                    v = Decimal(raw_v)
                except InvalidOperation:
                    raise ValueError(f"{m}: '{raw_v}' isn't a number")
                if not v.is_finite() or v < 0 or v >= Decimal("1e12"):
                    raise ValueError(f"{m}: amounts must be between 0 and 1 trillion")
                if v != v.quantize(Decimal("0.01")):
                    raise ValueError(f"{m}: use at most 2 decimal places")
                months.append(to_minor(v, cur))
            await _save_budget(BudgetIn(company_id=company_id, year=year, account=acct,
                                        department=(str(r.get("department")).strip() or None) if r.get("department") else None,
                                        months=months), user)
            saved += 1
        except HTTPException as e:
            errors.append(f"Row {i}: {e.detail}")
        except ValueError as e:
            errors.append(f"Row {i}: {e}")
    return {"saved": saved, "errors": errors[:50]}


async def budget_vs_actual_data(user: dict, company_id: str, period: str | None) -> dict:
    start, end, months, label = _period(period)
    alerts = await get("finance_alerts", DEFAULT_FINANCE_ALERTS)
    s = date.fromisoformat(start)
    month_keys = []
    for i in range(months):
        m = s.month - 1 + i
        month_keys.append((s.year + m // 12, m % 12))
    cos = await companies_for(user, company_id)
    rows: dict[tuple, dict] = {}
    for c in cos:
        rate = await average_rate(c["currency"], start, end) if company_id == GROUP else Decimal(1)
        conv = (lambda v, cur=c["currency"], r=rate: translate(v, cur, r)) if company_id == GROUP else (lambda v: v)
        years = sorted({y for y, _ in month_keys})
        async for b in db.budgets.find({"company_id": c["_id"], "year": {"$in": years}}):
            amt = sum(b["months"][mi] for y, mi in month_keys if y == b["year"])
            k = (b["account"], b.get("department"))
            r = rows.setdefault(k, {"account": b["account"], "name": b["account_name"], "type": b["type"],
                                    "department": b.get("department"), "budget_minor": 0, "actual_minor": 0})
            r["budget_minor"] += conv(amt)
        for a in await ledger.balances(c["_id"], start=start, end=end, group_dim="department"):
            if a["type"] not in ("income", "expense") or a.get("ic"):
                continue
            k = (a["account"], a.get("seg"))
            if k not in rows and (a["account"], None) in rows:
                k = (a["account"], None)  # budget kept at account level
            r = rows.setdefault(k, {"account": a["account"], "name": a["name"], "type": a["type"], "department": k[1],
                                    "budget_minor": 0, "actual_minor": 0})
            r["actual_minor"] += conv(ledger.natural(a))
    items = []
    threshold = float(alerts["budget_variance_pct"])
    for r in rows.values():
        r["variance_minor"] = r["actual_minor"] - r["budget_minor"]
        r["variance_pct"] = round(r["variance_minor"] / r["budget_minor"] * 100, 1) if r["budget_minor"] else None
        # over budget on costs, or under budget on income, is unfavourable
        unfav = r["variance_minor"] > 0 if r["type"] == "expense" else r["variance_minor"] < 0
        r["favourable"] = not unfav
        # unbudgeted spending is flagged too (except exchange differences, which nobody budgets)
        r["flag"] = bool(unfav and r["budget_minor"] and abs(r["variance_pct"] or 0) > threshold) or \
            bool(unfav and not r["budget_minor"] and r["type"] == "expense" and r["account"] != "7100")
        if r["budget_minor"] or r["actual_minor"]:
            items.append(r)
    items.sort(key=lambda r: (r["type"] != "income", r["account"], r["department"] or ""))
    tot = lambda t, k: sum(r[k] for r in items if r["type"] == t)  # noqa: E731
    return {"company_id": company_id, "period": label, "start": start, "end": end,
            "currency": "PHP" if company_id == GROUP else cos[0]["currency"], "threshold_pct": threshold, "items": items,
            "totals": {"income_budget_minor": tot("income", "budget_minor"), "income_actual_minor": tot("income", "actual_minor"),
                       "expense_budget_minor": tot("expense", "budget_minor"),
                       "expense_actual_minor": tot("expense", "actual_minor")},
            "flagged": sum(1 for r in items if r["flag"])}


@router.get("/budget-vs-actual")
async def budget_vs_actual(company_id: str, period: str | None = None, user: dict = Depends(require("finance"))):
    return await budget_vs_actual_data(user, company_id, period)


async def spending_patterns(company_id: str, year: int) -> list[dict]:
    """Learns each expense line's monthly pattern from the last 12 months of postings: suggests next year's
    budget (half same-month-last-year, half trailing average) and flags out-of-pattern months (> mean + 2 sd)."""
    end = date(date.today().year, date.today().month, 1)
    start = date(end.year - 1, end.month, 1)
    series: dict[tuple, dict[str, int]] = {}
    names: dict[str, str] = {}
    cur = start
    while cur < end:
        nxt = date(cur.year + cur.month // 12, cur.month % 12 + 1, 1)
        for a in await ledger.balances(company_id, start=cur.isoformat(), end=nxt.isoformat(), group_dim="department"):
            if a["type"] != "expense" or a.get("ic") or a["account"].startswith("5"):
                continue
            names[a["account"]] = a["name"]
            series.setdefault((a["account"], a.get("seg")), {})[cur.isoformat()[:7]] = ledger.natural(a)
        cur = nxt
    out_rows = []
    all_keys = []
    c = start
    while c < end:
        all_keys.append(c.isoformat()[:7])
        c = date(c.year + c.month // 12, c.month % 12 + 1, 1)
    for (acct, dept), vals in series.items():
        # learn only from months since this line first appears; months before the books began aren't zero spend
        keys = [k for k in all_keys if k >= min(vals)]
        xs = [vals.get(k, 0) for k in keys]
        mean = sum(xs) / len(xs)
        sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / len(xs))
        by_month = {int(k[5:7]) - 1: vals.get(k, 0) for k in keys}
        if mean <= 0:
            continue  # gains or credits (e.g. FX) aren't budgeted as spending
        suggestion = [max(0, int(round(0.5 * by_month.get(i, mean) + 0.5 * mean, -2))) for i in range(12)]
        unusual = [{"month": k, "amount_minor": vals.get(k, 0)} for k in keys
                   if sd and vals.get(k, 0) > mean + 2 * sd]
        out_rows.append({"account": acct, "name": names.get(acct, acct), "department": dept, "history": xs, "months": keys,
                         "average_minor": int(mean), "suggested_months": suggestion, "suggested_total_minor": sum(suggestion),
                         "unusual": unusual,
                         "trend": "steady" if len(xs) < 6 else "rising" if sum(xs[-3:]) > sum(xs[:3]) * 1.15 else
                                  "falling" if sum(xs[-3:]) < sum(xs[:3]) * 0.85 else "steady"})
    out_rows.sort(key=lambda r: -r["average_minor"])
    return out_rows


@router.get("/budget-suggestions")
async def budget_suggestions(company_id: str, year: int = Query(default_factory=lambda: date.today().year + 1, ge=2020, le=2100),
                             user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    co = await company(company_id)
    return {"company_id": company_id, "year": year, "currency": co["currency"],
            "items": await spending_patterns(company_id, year)}


class ApplySuggestionsIn(BaseModel):
    company_id: str
    year: int = Field(..., ge=2020, le=2100)
    overwrite: bool = False


@router.post("/budget-suggestions/apply")
async def apply_suggestions(body: ApplySuggestionsIn, user: dict = Depends(require("finance", "edit"))):
    ensure_company(user, body.company_id)
    saved = skipped = 0
    for s in await spending_patterns(body.company_id, body.year):
        bid = _bid(body.company_id, body.year, s["account"], s["department"])
        if not body.overwrite and await db.budgets.find_one({"_id": bid}, {"_id": 1}):
            skipped += 1
            continue
        await _save_budget(BudgetIn(company_id=body.company_id, year=body.year, account=s["account"],
                                    department=s["department"], months=s["suggested_months"]), user)
        saved += 1
    return {"saved": saved, "skipped": skipped}
