"""Shared expense helpers: who sees what, people, money conversion, month windows and the budget check (EXP-04)."""

import calendar
from datetime import date, timedelta

from fastapi import HTTPException

from app.core import fx
from app.core.db import db
from app.core.rbac import can, scope_filter
from app.modules.common import ensure_company
from app.modules.finance import queries as books
from app.modules.finance.common import EXPENSE_CATEGORIES, convert, functional_currency
from app.modules.expenses.rules import DEFAULT_BUDGETS
from app.rules import get
from app.rules.authority import DEFAULT_DEPT_HEADS

FINANCE_ROLES = {"finance_manager", "accountant", "super_admin"}
ALL_VIEW_ROLES = FINANCE_ROLES | {"ceo"}
OPEN_CLAIM = ("submitted", "approved", "in_payroll", "reimbursed")  # counts against budgets
POSTED_CLAIM = ("approved", "in_payroll", "reimbursed")


def roles(user: dict) -> set:
    return set(user.get("role_ids") or [])


def is_finance(user: dict) -> bool:
    return bool(roles(user) & FINANCE_ROLES)


def require_finance(user: dict):
    if not is_finance(user):
        raise HTTPException(403, "Only Finance can do this")


async def headed_departments(user: dict) -> list[str]:
    heads = await get("department_heads", DEFAULT_DEPT_HEADS)
    return [d for d, r in heads.items() if r in roles(user)]


async def visibility(user: dict, scope: str = "all") -> dict:
    """Mongo filter for claims/advances: Finance and the President see their companies; department heads see their
    team; everyone sees their own. scope: mine | team | all."""
    own = {"employee.id": user["_id"]}
    if scope == "mine":
        return own
    base = scope_filter(user)
    if roles(user) & ALL_VIEW_ROLES and scope == "all":
        return base
    depts = await headed_departments(user)
    team = {**base, "department": {"$in": depts}} if depts else None
    if scope == "team":
        return {**(team or {"_id": None}), "employee.id": {"$ne": user["_id"]}}
    # FLOW3-2: HR runs the payroll that reimburses claims, so People Hub sees every claim that reached payroll (approved
    # on) in their companies. Not submitted ones: approving stays with the approval chain. PLACEHOLDER (CLIENT-BLOCKERS).
    hr = {**base, "status": {"$in": list(POSTED_CLAIM)}} if scope == "all" and await can(user, "hr", "view") else None
    parts = [x for x in (own, team, hr) if x]
    return parts[0] if len(parts) == 1 else {"$or": parts}


def default_company(user: dict, company_id: str | None) -> str:
    cos = [c for c in user.get("company_ids") or [] if c != "*"]
    cid = company_id or (cos[0] if cos else "JBE-PH")
    ensure_company(user, cid)
    return cid


async def person(user: dict) -> tuple[dict, str | None]:
    """({id, name}, department), preferring the HR employee record when there is one."""
    emp = await db.employees.find_one({"user_id": user["_id"]}, {"department": 1, "name": 1})
    dept = (emp or {}).get("department") or user.get("department")
    return {"id": user["_id"], "name": user.get("name") or (emp or {}).get("name")}, dept


async def to_company(amount_minor: int, currency: str, company_id: str, on: str) -> tuple[int, str, str]:
    """(minor in company currency, company currency, rate)."""
    cur = await functional_currency(company_id)
    conv, rate = await convert(int(amount_minor), currency, cur, on)
    return conv, cur, rate


async def to_php(amount_minor: int, currency: str, on: str | None = None) -> int:
    if currency == "PHP":
        return int(amount_minor)
    try:
        return (await fx.convert(int(amount_minor), currency, "PHP", date.fromisoformat(on) if on else None))["amount_minor"]
    except LookupError as e:
        raise HTTPException(409, str(e))


def month_window(d: str) -> tuple[str, str]:
    day = date.fromisoformat(d[:10]).replace(day=1)
    nxt = (day + timedelta(days=32)).replace(day=1)
    return day.isoformat(), nxt.isoformat()


def month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


# ---------- EXP-04 budget check ----------

async def _actual(company_id: str, account: str, start: str, end: str, department: str | None) -> int:
    return await books.account_actual(company_id, account, start, end, department)


async def _pending(q: dict, exclude: str) -> int:
    """Submitted claims not yet in the books (approved ones are already in the journal actuals)."""
    rows = await db.expense_claims.aggregate([
        {"$match": {**q, "status": "submitted", "_id": {"$ne": exclude}}},
        {"$group": {"_id": None, "t": {"$sum": "$amount_minor"}}}]).to_list(1)
    return rows[0]["t"] if rows else 0


def _line(limit, used, amount, currency) -> dict:
    after = used + amount
    return {"limit": limit, "used": used, "after": after, "currency": currency,
            "over": bool(limit is not None and after > limit), "no_budget": limit is None}


async def budget_check(claim: dict) -> dict:
    """Per person (rule cap, PHP), per department and per business unit (Finance budgets for the category's account,
    the claim's month). used = posted actuals + other submitted claims; after = used + this claim."""
    acct = (EXPENSE_CATEGORIES.get(claim["category"]) or EXPENSE_CATEGORIES["other"])["account"]
    cats = [k for k, v in EXPENSE_CATEGORIES.items() if v["account"] == acct]
    start, end = month_window(claim["date"])
    year, mi = int(start[:4]), int(start[5:7]) - 1
    cid, dept, cur, amt = claim["company_id"], claim.get("department"), claim["currency"], int(claim["amount_minor"])

    # person: rule cap in PHP against this person's claims in the month
    rule = await get("expense_budgets", DEFAULT_BUDGETS)
    user = await db.users.find_one({"_id": claim["employee"]["id"]}, {"role_ids": 1}) or {}
    caps = [rule["by_role"][r] for r in user.get("role_ids", []) if r in rule.get("by_role", {})]
    cap = rule.get("by_user", {}).get(claim["employee"]["id"], max(caps) if caps else rule["default_monthly_minor"])
    used_p = 0
    async for c in db.expense_claims.find({"employee.id": claim["employee"]["id"], "status": {"$in": list(OPEN_CLAIM)},
                                           "date": {"$gte": start, "$lt": end}, "_id": {"$ne": claim["_id"]}},
                                          {"amount_php_minor": 1}):
        used_p += int(c.get("amount_php_minor") or 0)
    person = _line(cap, used_p, int(claim.get("amount_php_minor") or 0), "PHP")

    # department and business unit: Finance budgets (company currency)
    dept_b = await db.budgets.find_one({"company_id": cid, "year": year, "account": acct, "department": dept}) if dept else None
    dept_limit = dept_b["months"][mi] if dept_b else None
    base_q = {"company_id": cid, "category": {"$in": cats}, "date": {"$gte": start, "$lt": end}}
    used_d = (await _actual(cid, acct, start, end, dept) + await _pending({**base_q, "department": dept}, claim["_id"])
              if dept else 0)
    co_limit = None
    async for b in db.budgets.find({"company_id": cid, "year": year, "account": acct}, {"months": 1}):
        co_limit = (co_limit or 0) + b["months"][mi]
    used_c = await _actual(cid, acct, start, end, None) + await _pending(base_q, claim["_id"])
    out = {"account": acct, "month": start[:7], "person": person,
           "department": {**_line(dept_limit, used_d, amt, cur), "name": dept},
           "company": {**_line(co_limit, used_c, amt, cur), "name": cid}}
    out["over"] = any(out[k]["over"] for k in ("person", "department", "company"))
    out["over_on"] = [k for k in ("person", "department", "company") if out[k]["over"]]
    return out
