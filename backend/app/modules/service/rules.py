"""P6 service rule defaults and validators. PLACEHOLDER until the client's service terms, SLA table, PM intervals and
PM parts kits arrive (rulebook, input 3). Every value is editable in super admin."""

from app.rules import seed, validator

PRIORITIES = ("low", "normal", "high", "critical")

DEFAULT_SLA = {  # SVC-08: hours from ticket creation, per priority; warn when this share of the window is used
    "response_hours": {"low": 24, "normal": 8, "high": 4, "critical": 2},
    "resolution_hours": {"low": 120, "normal": 72, "high": 48, "critical": 24},
    "warn_at_pct": 75,
    "warn_minutes_before": 60,  # OPS-14: also at risk this close to a deadline (a critical 2 h window warns at 60 min)
    "contract_tiers": {"standard": 1.0, "premium": 0.5},  # multiplier on the windows for contract customers
}
DEFAULT_PM = {  # SVC-09 / SVC-11
    "interval_days": 90,            # next PM = last repair or PM + interval, unless the contract sets its own
    "by_model": {},                 # optional per machine model override, e.g. {"JH-5000": 60}
    "reminder_days_before": [14, 3],
    "open_work_order_days_before": 14,
    "quote_days_before": 21,        # parts quotation prepared this many days ahead of the PM visit
}
DEFAULT_PM_KITS = {  # SVC-11: spare parts per machine model for a PM visit (sku -> qty); "*" for any model
    "*": [{"sku": "SPR-VAC-PAD", "qty": 1}, {"sku": "SPR-SUCTION", "qty": 2}, {"sku": "SPR-BELT-TH", "qty": 1}],
    "Test handler TH-9100": [{"sku": "SPR-VAC-PAD", "qty": 2}, {"sku": "SPR-SUCTION", "qty": 4},
                             {"sku": "SPR-BELT-TH", "qty": 2}, {"sku": "PIN-POGO-38", "qty": 1}],
}
DEFAULT_PM_QUOTE_MODE = "staff_approval"  # or "direct_to_client"
DEFAULT_CONTRACT_RENEWAL = {"days_before": [60, 30, 7]}  # SVC-10
DEFAULT_DISPATCH = {  # SVC-03 weights for the engineer ranking (each factor scored 0..1)
    "weights": {"skill": 0.45, "distance": 0.30, "load": 0.25},
    "max_open_jobs": 5,
    "max_distance_km": 300,
}
DEFAULT_REPAIR = {"repeat_failure_days": 30, "false_urgency_min_history": 3}  # SVC-07 / SVC-02
DEFAULT_CHECKIN_RADIUS_M = 500


async def seed_rules(db):
    await seed(db, "service_sla", DEFAULT_SLA, category="service", label="Service SLAs",
               description="Response and resolution hours per ticket priority, the warning point and contract tier "
                           "multipliers (SVC-08)", placeholder=True)
    # OPS-14: a stored SLA rule from before warn_minutes_before gets the default added (nothing else changes)
    await db.rules.update_one({"_id": "service_sla", "value.warn_minutes_before": {"$exists": False}},
                              {"$set": {"value.warn_minutes_before": DEFAULT_SLA["warn_minutes_before"]}})
    await seed(db, "pm_policy", DEFAULT_PM, category="service", label="Preventive maintenance",
               description="PM interval (days, with per-model overrides), reminders, when PM work orders open and "
                           "when the parts quotation is prepared (SVC-09/11)", placeholder=True)
    await seed(db, "pm_parts_kits", DEFAULT_PM_KITS, category="service", label="PM parts kits",
               description="Spare parts quoted ahead of a PM visit, per machine model ('*' = any model) (SVC-11)",
               placeholder=True)
    await seed(db, "pm_parts_quote_mode", DEFAULT_PM_QUOTE_MODE, category="service", label="PM parts quote routing",
               description="staff_approval: a person approves the PM parts quotation first; direct_to_client: it is "
                           "sent straight to the client (SVC-11)", placeholder=True)
    await seed(db, "contract_renewal", DEFAULT_CONTRACT_RENEWAL, category="service", label="Contract renewals",
               description="Days before a service contract ends when renewal flags are raised (SVC-10)", placeholder=True)
    await seed(db, "dispatch_policy", DEFAULT_DISPATCH, category="service", label="Engineer dispatch",
               description="Weights for skill, distance and workload when ranking engineers, and the limits (SVC-03)",
               placeholder=True)
    await seed(db, "repair_policy", DEFAULT_REPAIR, category="service", label="Repair KPIs",
               description="Days within which a second failure on the same machine counts as a repeat; tickets of "
                           "history needed before false urgency is flagged (SVC-02/07)", placeholder=True)
    await seed(db, "service_checkin_radius_m", DEFAULT_CHECKIN_RADIUS_M, category="service",
               label="Engineer check-in radius (m)", description="How close to the site an engineer must be to check "
               "in on a work order (SVC-05)", placeholder=True)


def _pos(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def _day_list(v, name):
    if not isinstance(v, list) or not all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 365 for x in v):
        raise ValueError(f"{name} must be a list of days (0-365)")


@validator("service_sla")
def _v_sla(v):
    if not isinstance(v, dict):
        raise ValueError("service_sla must be an object")
    for key in ("response_hours", "resolution_hours"):
        hours = v.get(key)
        if not isinstance(hours, dict) or set(hours) != set(PRIORITIES) or not all(_pos(h) for h in hours.values()):
            raise ValueError(f"{key} needs a positive number of hours for each of {', '.join(PRIORITIES)}")
        if key == "resolution_hours" and any(hours[p] < v["response_hours"][p] for p in PRIORITIES):
            raise ValueError("resolution hours cannot be shorter than response hours")
    w = v.get("warn_at_pct")
    if not _pos(w) or w >= 100:
        raise ValueError("warn_at_pct must be between 0 and 100")
    m = v.get("warn_minutes_before")
    if m is not None and (isinstance(m, bool) or not isinstance(m, (int, float)) or m < 0 or m > 24 * 60):
        raise ValueError("warn_minutes_before must be 0-1440 minutes (0 turns it off)")
    tiers = v.get("contract_tiers") or {}
    if not isinstance(tiers, dict) or not all(_pos(m) and m <= 1 for m in tiers.values()):
        raise ValueError("contract_tiers multipliers must be between 0 and 1")


@validator("pm_policy")
def _v_pm(v):
    if not isinstance(v, dict) or not _pos(v.get("interval_days")) or v["interval_days"] > 3650:
        raise ValueError("interval_days must be 1-3650")
    by_model = v.get("by_model") or {}
    if not isinstance(by_model, dict) or not all(_pos(d) and d <= 3650 for d in by_model.values()):
        raise ValueError("by_model must map model -> days (1-3650)")
    _day_list(v.get("reminder_days_before"), "reminder_days_before")
    for key in ("open_work_order_days_before", "quote_days_before"):
        x = v.get(key)
        if not isinstance(x, int) or isinstance(x, bool) or not 0 <= x <= 365:
            raise ValueError(f"{key} must be 0-365")


@validator("pm_parts_kits")
def _v_kits(v):
    if not isinstance(v, dict):
        raise ValueError("pm_parts_kits must map model -> [{sku, qty}]")
    for model, lines in v.items():
        if not isinstance(lines, list) or not all(isinstance(l, dict) and isinstance(l.get("sku"), str) and l["sku"]
                                                  and isinstance(l.get("qty"), int) and 0 < l["qty"] <= 10_000
                                                  for l in lines):
            raise ValueError(f"{model}: each line needs a sku and a qty (1-10000)")


@validator("pm_parts_quote_mode")
def _v_mode(v):
    if v not in ("staff_approval", "direct_to_client"):
        raise ValueError("pm_parts_quote_mode must be staff_approval or direct_to_client")


@validator("contract_renewal")
def _v_renewal(v):
    if not isinstance(v, dict):
        raise ValueError("contract_renewal must be an object")
    _day_list(v.get("days_before"), "days_before")


@validator("dispatch_policy")
def _v_dispatch(v):
    if not isinstance(v, dict):
        raise ValueError("dispatch_policy must be an object")
    w = v.get("weights")
    if not isinstance(w, dict) or set(w) != {"skill", "distance", "load"} or \
            not all(isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0 for x in w.values()) or \
            sum(w.values()) <= 0:
        raise ValueError("weights needs non-negative skill, distance and load (not all zero)")
    if not isinstance(v.get("max_open_jobs"), int) or not 1 <= v["max_open_jobs"] <= 100:
        raise ValueError("max_open_jobs must be 1-100")
    if not _pos(v.get("max_distance_km")) or v["max_distance_km"] > 20_000:
        raise ValueError("max_distance_km must be 1-20000")


@validator("repair_policy")
def _v_repair(v):
    if not isinstance(v, dict):
        raise ValueError("repair_policy must be an object")
    for key in ("repeat_failure_days", "false_urgency_min_history"):
        x = v.get(key)
        if not isinstance(x, int) or isinstance(x, bool) or not 1 <= x <= 365:
            raise ValueError(f"{key} must be 1-365")


@validator("service_checkin_radius_m")
def _v_radius(v):
    if not _pos(v) or v > 50_000:
        raise ValueError("radius must be 1-50000 metres")
