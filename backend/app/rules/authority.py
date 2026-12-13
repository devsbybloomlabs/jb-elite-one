"""Authority matrix (EXP-08): who approves expenses, purchases, payments, discounts, journals and the P5 HR and
commission documents (leave, overtime, cash advances, payroll, commissions, admin requests), by amount.

Tiers are checked in order; the chain is every tier up to and including the first one whose
limit covers the amount. Amounts are compared in PHP at BSP rates; discounts by percent.
"""

from datetime import date

from app.core import fx
from app.core.money import CURRENCIES
from app.rules import get, validator

DOC_TYPES = ("expense", "purchase", "payment", "discount", "journal",
             "cash_advance", "leave", "overtime", "payroll", "commission", "admin_request", "pm_parts_quote",
             "purchase_request")
DEPT_MANAGER = "dept_manager"  # resolved to the requester's department head role

DEFAULT_MATRIX = {
    "expense": [
        {"up_to": 10_000, "approver_role": DEPT_MANAGER},
        {"up_to": 100_000, "approver_role": "finance_manager"},
        {"up_to": None, "approver_role": "ceo"},
    ],
    "purchase": [
        {"up_to": 50_000, "approver_role": "purchasing_manager"},
        {"up_to": 500_000, "approver_role": "finance_manager"},
        {"up_to": None, "approver_role": "ceo"},
    ],
    "payment": [
        {"up_to": 100_000, "approver_role": "finance_manager"},
        {"up_to": None, "approver_role": "ceo"},
    ],
    "journal": [  # manual journals and adjustments (FIN-05, AI-07)
        {"up_to": 250_000, "approver_role": "finance_manager"},
        {"up_to": None, "approver_role": "ceo"},
    ],
    # P5 (PLACEHOLDER, rulebook input 3)
    "cash_advance": [
        {"up_to": 20_000, "approver_role": DEPT_MANAGER},
        {"up_to": 100_000, "approver_role": "finance_manager"},
        {"up_to": None, "approver_role": "ceo"},
    ],
    # P21 (2026-12-10, "keep HR and/or CEO as approver"): the department head, then HR. A tier with "always" signs
    # whatever the amount and the walk goes on to the next. Nobody approves their own request, so a department
    # head's leave goes to HR only and HR's own leave falls through to the CEO.
    "leave": [{"always": True, "approver_role": DEPT_MANAGER}, {"up_to": None, "approver_role": "hr_officer"}],
    "overtime": [{"always": True, "approver_role": DEPT_MANAGER}, {"up_to": None, "approver_role": "hr_officer"}],
    # FIN-18: HR issues certificates of employment, IDs and the like, so HR decides admin requests (and then fulfils
    # them).
    "admin_request": [{"up_to": None, "approver_role": "hr_officer"}],
    "payroll": [
        {"up_to": 1_000_000, "approver_role": "finance_manager"},
        {"up_to": None, "approver_role": "ceo"},
    ],
    "commission": [
        {"up_to": 200_000, "approver_role": "finance_manager"},
        {"up_to": None, "approver_role": "ceo"},
    ],
    # P6 (PLACEHOLDER): PM parts quotation reviewed before it goes to the client (SVC-11)
    "pm_parts_quote": [
        {"up_to": 250_000, "approver_role": "service_manager"},
        {"up_to": None, "approver_role": "sales_manager"},
    ],
    # OPS-19 (PLACEHOLDER): a purchase request commits no money (its PO goes through "purchase"), so one step by
    # the Purchasing head; the amount is 0 until requests carry an estimate
    "purchase_request": [{"up_to": None, "approver_role": "purchasing_manager"}],
    "discount": [
        {"up_to_pct": 5, "approver_role": "sales_manager"},
        {"up_to_pct": None, "approver_role": "ceo"},
    ],
    "reminders": {"remind_after_hours": 24, "escalate_after_hours": 48, "escalate_to_role": "ceo"},
}

DEFAULT_DEPT_HEADS = {
    "Sales": "sales_manager", "Service": "service_manager", "Purchasing": "purchasing_manager",
    "Logistics": "logistics_manager", "Finance": "finance_manager", "HR": "hr_officer",
    "Management": "ceo",  # P28 (FLOW4-18): the CEO office's leave and claims go to the CEO, not the finance manager
}


@validator("authority_matrix")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("authority_matrix must be an object")
    for doc_type in DOC_TYPES:
        tiers = value.get(doc_type)
        if not isinstance(tiers, list) or not tiers:
            raise ValueError(f"{doc_type}: needs at least one tier")
        key = "up_to_pct" if doc_type == "discount" else "up_to"
        limits = [t.get(key) for t in tiers if not t.get("always")]  # "always" tiers sign at any amount
        if not limits:
            raise ValueError(f"{doc_type}: needs a tier without \"always\"")
        if limits[-1] is not None:
            raise ValueError(f"{doc_type}: last tier must have no limit")
        nums = [x for x in limits[:-1]]
        if any(x is None or x <= 0 for x in nums) or nums != sorted(nums):
            raise ValueError(f"{doc_type}: limits must be positive and ascending")
        if any(not t.get("approver_role") for t in tiers):
            raise ValueError(f"{doc_type}: every tier needs an approver_role")
    r = value.get("reminders") or {}
    if r.get("remind_after_hours", 0) <= 0 or r.get("escalate_after_hours", 0) < r.get("remind_after_hours", 0):
        raise ValueError("reminders: escalate_after_hours must be >= remind_after_hours > 0")


async def chain(doc_type: str, *, amount_minor: int | None = None, currency: str = "PHP", pct: float | None = None,
                department: str | None = None, on: date | None = None) -> dict:
    if doc_type not in DOC_TYPES:
        raise ValueError(f"doc_type must be one of {DOC_TYPES}")
    matrix = await get("authority_matrix", DEFAULT_MATRIX)
    heads = await get("department_heads", DEFAULT_DEPT_HEADS)
    tiers = matrix[doc_type]
    if doc_type == "discount":
        if pct is None:
            raise ValueError("discount needs pct")
        measure, key, basis = float(pct), "up_to_pct", {"pct": pct}
    else:
        if amount_minor is None:
            raise ValueError("amount_minor is required")
        conv = await fx.convert(amount_minor, currency, "PHP", on)
        measure = conv["amount_minor"] / (10 ** CURRENCIES["PHP"])
        key, basis = "up_to", {"php_amount_minor": conv["amount_minor"], "rate": conv["rate"], "rate_date": conv["rate_date"]}
    steps = []
    for t in tiers:
        role = t["approver_role"]
        if role == DEPT_MANAGER:
            if department and department not in heads:  # P28: say so on the approval instead of silently using Finance
                basis["no_department_head"] = department
            role = heads.get(department or "", "finance_manager")
        if role not in [s["role"] for s in steps]:
            steps.append({"role": role})
        if t.get("always"):
            continue
        if t.get(key) is None or measure <= t[key]:
            break
    return {"steps": steps, "basis": basis}
