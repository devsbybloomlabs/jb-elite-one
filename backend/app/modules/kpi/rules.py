"""P5 KPI and commission rule defaults and validators (PLACEHOLDER until the client rulebook, input 3).

`commission_plan` (SAL-12, P3) holds JB Elite's standard rate and the windfall multiplier; `commission_policy`
(here) adds how a commission run applies it: the basis, per product category rates and an attainment
accelerator. `kpi_targets` sets the non-sales targets (engineers, attendance, tasks) by role."""

from app.rules import seed, validator

BASES = ("po_value", "collected")
DEFAULT_POLICY = {
    # po_value: a deal is commissioned in the month of its customer PO, on the PO value net of tax.
    # collected: a deal is commissioned in the month its invoices are fully paid, on the same value.
    "basis": "po_value",
    # optional standard-rate override per product category (handler, kit, part, consumable); the windfall
    # multiplier from commission_plan still applies on top
    "category_rates": {},
    # worked commission is multiplied when the rep's month attainment (PO value against sales_targets) reaches the threshold
    "accelerator": {"enabled": False, "threshold_pct": 100, "multiplier": 1.25},
}
DEFAULT_KPI_TARGETS = {
    "*": {"attendance_rate_pct": 95, "late_count_max": 3, "task_completion_pct": 90},
    "sales_rep": {"visits_per_month": 12, "quote_win_rate_pct": 30},
    "service_engineer": {"tickets_per_month": 10, "response_minutes": 240, "resolution_hours": 48},
}
TARGET_KEYS = {"attendance_rate_pct", "late_count_max", "task_completion_pct", "visits_per_month", "quote_win_rate_pct",
               "tickets_per_month", "response_minutes", "resolution_hours"}
LOWER_IS_BETTER = {"late_count_max", "response_minutes", "resolution_hours"}


async def seed_rules(db):
    await seed(db, "commission_policy", DEFAULT_POLICY, category="kpi", label="Commission policy",
               description="How commission runs apply commission_plan: basis (po_value or collected), per category "
                           "rates and the target attainment accelerator (KPI-04/05)", placeholder=True)
    await seed(db, "kpi_targets", DEFAULT_KPI_TARGETS, category="kpi", label="KPI targets",
               description="Non-sales targets by role ('*' applies to everyone): attendance, lateness, task "
                           "completion, visits, quote win rate, engineer tickets, response and resolution (KPI-02/06)",
               placeholder=True)


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _categories() -> set[str]:
    from app.modules.finance.common import REVENUE_BY_CATEGORY  # the item categories the books know
    return set(REVENUE_BY_CATEGORY)


@validator("commission_policy")
def _v_policy(value):
    if not isinstance(value, dict):
        raise ValueError("commission_policy must be an object")
    unknown = set(value) - set(DEFAULT_POLICY)
    if unknown:
        raise ValueError(f"unknown commission_policy keys: {', '.join(sorted(unknown))}")
    if value.get("basis", "po_value") not in BASES:
        raise ValueError(f"basis must be one of {', '.join(BASES)}")
    rates = value.get("category_rates") or {}
    if not isinstance(rates, dict):
        raise ValueError("category_rates must be an object of category -> rate")
    cats = _categories()
    for cat, r in rates.items():
        if cat not in cats:
            raise ValueError(f"unknown category {cat}; use one of {', '.join(sorted(cats))}")
        if not _number(r) or not 0 <= float(r) <= 100:
            raise ValueError(f"rate for {cat} must be a percentage between 0 and 100")
    acc = value.get("accelerator") or {}
    if not isinstance(acc, dict):
        raise ValueError("accelerator must be an object")
    if acc:
        unknown = set(acc) - set(DEFAULT_POLICY["accelerator"])
        if unknown:
            raise ValueError(f"unknown accelerator keys: {', '.join(sorted(unknown))}")
        if "enabled" in acc and not isinstance(acc["enabled"], bool):
            raise ValueError("accelerator enabled must be true or false")
        for k in ("threshold_pct", "multiplier"):
            if k in acc and not _number(acc[k]):
                raise ValueError(f"accelerator {k} must be a number")
        if not 0 < float(acc.get("threshold_pct", 0)) <= 1000:
            raise ValueError("accelerator threshold_pct must be above 0 and at most 1000")
        if not 1 <= float(acc.get("multiplier", 0)) <= 5:
            raise ValueError("accelerator multiplier must be between 1 and 5")


@validator("kpi_targets")
def _v_targets(value):
    if not isinstance(value, dict):
        raise ValueError("kpi_targets must be an object of role -> {metric: target}")
    for role, targets in value.items():
        if not isinstance(targets, dict):
            raise ValueError(f"{role}: targets must be an object")
        for k, v in targets.items():
            if k not in TARGET_KEYS:
                raise ValueError(f"{role}: unknown metric {k}")
            if not isinstance(v, (int, float)) or v < 0:
                raise ValueError(f"{role}: {k} must be a number, 0 or more")
