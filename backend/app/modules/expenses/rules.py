"""P5 expenses rule defaults and validators (EXP-09). PLACEHOLDER until the client rulebook (blue book) and the
department flowcharts arrive (input 3). Every value is editable in super admin."""

from app.modules.finance.common import EXPENSE_CATEGORIES
from app.rules import seed, validator

ROLES_OK = ("ceo", "finance_manager", "accountant", "sales_manager", "service_manager", "purchasing_manager",
            "logistics_manager", "hr_officer", "super_admin")

DEFAULT_POLICY = {
    "accepted_categories": list(EXPENSE_CATEGORIES),   # meals and representation accepted (EXP-02)
    "max_receipt_age_days": 60,                       # older receipts are flagged
    "amount_tolerance_pct": 1.0,                      # claimed vs OCR total
    "flag_weekends": True,                            # weekend spend (except travel) is flagged
    "low_ocr_confidence": 0.6,                        # below this the receipt counts as unreadable
}
DEFAULT_ROUTING = {
    "president_final": True,                 # the President (ceo) signs off every claim last (EXP-05)
    "over_budget_role": "finance_manager",   # management step added when over budget
    "unsure_role": "finance_manager",        # Finance checks receipts the AI is unsure of
}
DEFAULT_BUDGETS = {  # monthly cap per person, PHP minor units (EXP-04)
    "currency": "PHP",
    "default_monthly_minor": 2_000_000,
    "by_role": {"staff": 1_000_000, "sales_rep": 3_000_000, "service_engineer": 3_000_000,
                "sales_manager": 5_000_000, "service_manager": 4_000_000},
    "by_user": {},
}
DEFAULT_LIQUIDATION = {  # EXP-07
    "due": "month_end",              # liquidation due at the end of the release month
    "cutoff_day": 3,                 # hard cutoff: this day of the next month
    "reminder_days_before": [5, 1],  # reminders before the due date
    "block_new_advances": True,      # no new advance while one is overdue
    "deduct_unliquidated": True,     # queue a payroll deduction for the unliquidated balance
}
DEFAULT_PETTY_CASH = {"max_disbursement_minor": 500_000, "replenish_below_pct": 25}  # PHP 5,000 per claim


@validator("expense_policy")
def _v_policy(v):
    if not isinstance(v, dict):
        raise ValueError("expense_policy must be an object")
    cats = v.get("accepted_categories")
    if not isinstance(cats, list) or not cats or any(c not in EXPENSE_CATEGORIES for c in cats):
        raise ValueError(f"accepted_categories must list some of: {', '.join(EXPENSE_CATEGORIES)}")
    if not isinstance(v.get("max_receipt_age_days"), int) or not 1 <= v["max_receipt_age_days"] <= 730:
        raise ValueError("max_receipt_age_days must be 1 to 730")
    if not 0 <= float(v.get("amount_tolerance_pct", -1)) <= 50:
        raise ValueError("amount_tolerance_pct must be 0 to 50")
    if not 0 < float(v.get("low_ocr_confidence", 0)) < 1:
        raise ValueError("low_ocr_confidence must be between 0 and 1")


@validator("expense_routing")
def _v_routing(v):
    if not isinstance(v, dict) or not isinstance(v.get("president_final"), bool):
        raise ValueError("president_final must be true or false")
    for k in ("over_budget_role", "unsure_role"):
        if v.get(k) not in ROLES_OK:
            raise ValueError(f"{k} must be one of {', '.join(ROLES_OK)}")


@validator("expense_budgets")
def _v_budgets(v):
    if not isinstance(v, dict) or v.get("currency") != "PHP":
        raise ValueError("expense_budgets caps are in PHP")
    if not isinstance(v.get("default_monthly_minor"), int) or v["default_monthly_minor"] < 0:
        raise ValueError("default_monthly_minor must be whole PHP minor units")
    for k in ("by_role", "by_user"):
        m = v.get(k)
        if not isinstance(m, dict) or any(not isinstance(x, int) or x < 0 for x in m.values()):
            raise ValueError(f"{k} must map names to whole PHP minor units")


@validator("liquidation_rules")
def _v_liq(v):
    if not isinstance(v, dict) or v.get("due") != "month_end":
        raise ValueError("due must be month_end")
    if not isinstance(v.get("cutoff_day"), int) or not 1 <= v["cutoff_day"] <= 28:
        raise ValueError("cutoff_day must be 1 to 28")
    days = v.get("reminder_days_before")
    if not isinstance(days, list) or any(not isinstance(d, int) or not 0 <= d <= 31 for d in days):
        raise ValueError("reminder_days_before must be whole days 0 to 31")
    for k in ("block_new_advances", "deduct_unliquidated"):
        if not isinstance(v.get(k), bool):
            raise ValueError(f"{k} must be true or false")


@validator("petty_cash_rules")
def _v_pc(v):
    if not isinstance(v, dict) or not isinstance(v.get("max_disbursement_minor"), int) or v["max_disbursement_minor"] <= 0:
        raise ValueError("max_disbursement_minor must be whole minor units above 0")
    if not 0 <= int(v.get("replenish_below_pct", -1)) <= 100:
        raise ValueError("replenish_below_pct must be 0 to 100")


async def seed_rules(db):
    await seed(db, "expense_policy", DEFAULT_POLICY, category="expenses", label="Expense receipt policy",
               description="Accepted categories, receipt age, OCR amount tolerance, weekend and unreadable-receipt "
                           "checks the AI applies (EXP-02).", placeholder=True)
    await seed(db, "expense_routing", DEFAULT_ROUTING, category="expenses", label="Expense approval routing",
               description="President's final sign-off, the role added when a claim is over budget, and who checks "
                           "receipts the AI is unsure of (EXP-05). Amount tiers are in the authority matrix.",
               placeholder=True)
    await seed(db, "expense_budgets", DEFAULT_BUDGETS, category="expenses", label="Expense caps per person",
               description="Monthly expense cap per role or user in PHP minor units (EXP-04). Department and "
                           "company budgets come from Finance budgets.", placeholder=True)
    await seed(db, "liquidation_rules", DEFAULT_LIQUIDATION, category="expenses", label="Cash advance liquidation",
               description="Due at month end, hard cutoff day of the next month, reminders, blocking and payroll "
                           "deduction of unliquidated advances (EXP-07).", placeholder=True)
    await seed(db, "petty_cash_rules", DEFAULT_PETTY_CASH, category="expenses", label="Petty cash",
               description="Largest claim paid from a petty cash fund and when to replenish (EXP-03).",
               placeholder=True)
