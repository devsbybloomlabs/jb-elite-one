"""P5 HR rule defaults and validators (HR-02, HR-03, HR-05, HR-06, HR-07, INT-06).

Every value is a PLACEHOLDER until the client rulebook (input 3) and the TH/SG statutory values confirmed in
discovery (Sec. 7.2). Amounts are in the company currency's minor units. All of it is editable in super admin."""

from app.rules import seed, validator

COUNTRIES = ("PH", "TH", "SG", "US")
FREQUENCIES = ("semi_monthly", "monthly")
WITHHOLDING_METHODS = ("brackets_monthly", "annual_progressive", "flat", "none")

# ---------- HR-02 leave and attendance ----------
# P11.1 geo-tagged clock-in (PLACEHOLDER until JB Elite confirms, with its Data Privacy Act notice): field roles clock in
# with a photo and their location; office roles may add them. How long a clock-in queued offline keeps its capture
# time is the `offline_sync` rule (P20), not this one.
DEFAULT_CAPTURE = {"photo_required_roles": ["sales_rep", "sales_manager", "service_engineer", "service_manager"],
                   "location_required": True,
                   "fence_reason_required": True}
# P22 (PLACEHOLDER until JB Elite confirms): clocking in and out needs a passkey or the password, checked just then, so a
# signed-in phone or computer left with someone else cannot clock its owner in. `token_minutes`: how long the check
# lasts. A clock sent offline cannot be checked; it is kept with its time, flagged `not_verified` and sent to HR.
# `app_sessions_exempt`: the Expo app is not asked yet (it gets Face ID or fingerprint later).
DEFAULT_CLOCK_REAUTH = {"enabled": True, "methods": ["passkey", "password"], "token_minutes": 5, "app_sessions_exempt": True}


async def clock_reauth_rule() -> dict:
    from app.rules import get
    return {**DEFAULT_CLOCK_REAUTH, **(await get("clock_reauth", {}) or {})}


async def capture_rule() -> dict:
    from app.rules import get
    return {**DEFAULT_CAPTURE, **(await get("attendance_capture", {}) or {})}

DEFAULT_LEAVE_POLICY = {
    "PH": {"vacation": {"label": "Vacation leave", "days": 15, "paid": True},
           "sick": {"label": "Sick leave", "days": 15, "paid": True},
           "unpaid": {"label": "Leave without pay", "days": None, "paid": False}},
    "TH": {"annual": {"label": "Annual leave", "days": 6, "paid": True},
           "sick": {"label": "Sick leave", "days": 30, "paid": True},
           "personal": {"label": "Personal business leave", "days": 3, "paid": True},
           "unpaid": {"label": "Leave without pay", "days": None, "paid": False}},
    "SG": {"annual": {"label": "Annual leave", "days": 14, "paid": True},
           "sick": {"label": "Outpatient sick leave", "days": 14, "paid": True},
           "unpaid": {"label": "No-pay leave", "days": None, "paid": False}},
    "US": {"pto": {"label": "Paid time off", "days": 10, "paid": True},
           "sick": {"label": "Sick leave", "days": 5, "paid": True},
           "unpaid": {"label": "Unpaid leave", "days": None, "paid": False}},
}

DEFAULT_ATTENDANCE = {
    "shift_start": "08:30",       # local time (TIMEZONE); later than start + grace counts as late
    "grace_minutes": 10,
    "hours_per_day": 8,
    "work_days": [0, 1, 2, 3, 4],  # Monday..Friday
}

# P18B: the shift-start nudge (PLACEHOLDER until JB Elite confirms it is wanted and how long to wait)
DEFAULT_CLOCKIN_REMINDER = {"enabled": True, "minutes": 15}

# ---------- HR-03 payroll ----------
_PH_BIR = [  # TRAIN monthly table (2023 onwards): over, base tax, rate on the excess. Amounts in PHP minor units.
    {"over": 0, "base": 0, "rate_pct": 0},
    {"over": 2_083_300, "base": 0, "rate_pct": 15},
    {"over": 3_333_300, "base": 187_500, "rate_pct": 20},
    {"over": 6_666_700, "base": 854_180, "rate_pct": 25},
    {"over": 16_666_700, "base": 3_354_180, "rate_pct": 30},
    {"over": 66_666_700, "base": 18_354_180, "rate_pct": 35},
]
_TH_PIT = [  # annual taxable income brackets (THB minor units)
    {"over": 0, "base": 0, "rate_pct": 0},
    {"over": 15_000_000, "base": 0, "rate_pct": 5},
    {"over": 30_000_000, "base": 750_000, "rate_pct": 10},
    {"over": 50_000_000, "base": 2_750_000, "rate_pct": 15},
    {"over": 75_000_000, "base": 6_500_000, "rate_pct": 20},
    {"over": 100_000_000, "base": 11_500_000, "rate_pct": 25},
    {"over": 200_000_000, "base": 36_500_000, "rate_pct": 30},
    {"over": 500_000_000, "base": 126_500_000, "rate_pct": 35},
]
_OT = {"regular": 1.25, "rest_day": 1.3, "holiday": 2.0}

DEFAULT_PAYROLL_CONFIG = {
    "JBE-PH": {
        "country": "PH", "currency": "PHP", "frequency": "semi_monthly", "working_days_per_month": 22,
        "hours_per_day": 8, "ot_multipliers": _OT, "late_deduction": True,
        "allowances": [{"code": "rice", "label": "Rice subsidy", "amount_minor": 200_000, "taxable": False},
                       {"code": "transport", "label": "Transport allowance", "amount_minor": 150_000, "taxable": True}],
        "deductions": [],
        "statutory": {
            "contributions": [
                {"code": "sss", "label": "SSS", "ee_pct": 5.0, "er_pct": 10.0, "base_min": 500_000,
                 "base_max": 3_500_000, "round_to": 50_000},
                {"code": "philhealth", "label": "PhilHealth", "ee_pct": 2.5, "er_pct": 2.5, "base_min": 1_000_000,
                 "base_max": 10_000_000},
                {"code": "pagibig", "label": "Pag-IBIG", "ee_pct": 2.0, "er_pct": 2.0, "base_min": 0,
                 "base_max": 1_000_000},
            ],
            "withholding": {"method": "brackets_monthly", "label": "BIR withholding tax", "brackets": _PH_BIR},
        },
    },
    "JBE-TH": {
        "country": "TH", "currency": "THB", "frequency": "monthly", "working_days_per_month": 22, "hours_per_day": 8,
        "ot_multipliers": {"regular": 1.5, "rest_day": 2.0, "holiday": 3.0}, "late_deduction": True,
        "allowances": [], "deductions": [],
        "statutory": {
            "contributions": [
                {"code": "sso", "label": "Social security", "ee_pct": 5.0, "er_pct": 5.0, "base_min": 165_000,
                 "base_max": 1_500_000},
            ],
            "withholding": {"method": "annual_progressive", "label": "Personal income tax", "brackets": _TH_PIT,
                            "expense_pct": 50, "expense_cap_minor": 10_000_000, "personal_allowance_minor": 6_000_000},
        },
    },
    "JBE-SG": {
        "country": "SG", "currency": "SGD", "frequency": "monthly", "working_days_per_month": 22, "hours_per_day": 8,
        "ot_multipliers": {"regular": 1.5, "rest_day": 1.5, "holiday": 2.0}, "late_deduction": False,
        "allowances": [], "deductions": [],
        "statutory": {
            "contributions": [
                {"code": "cpf", "label": "CPF", "ee_pct": 20.0, "er_pct": 17.0, "base_min": 0, "base_max": 800_000},
            ],
            "withholding": {"method": "none", "label": "Income tax (filed annually, no monthly withholding)"},
        },
    },
    "JBE-US": {
        "country": "US", "currency": "USD", "frequency": "monthly", "working_days_per_month": 22, "hours_per_day": 8,
        "ot_multipliers": {"regular": 1.5, "rest_day": 1.5, "holiday": 1.5}, "late_deduction": False,
        "allowances": [], "deductions": [],
        "statutory": {
            "contributions": [
                {"code": "fica", "label": "Social Security and Medicare", "ee_pct": 7.65, "er_pct": 7.65,
                 "base_min": 0, "base_max": None},
            ],
            "withholding": {"method": "flat", "label": "Federal withholding (placeholder)", "rate_pct": 15.0},
        },
    },
}

# ---------- HR-05/06/07, INT-06 ----------
DEFAULT_HR_ALERTS = {"cert_expiry_days": 30}
# P21 C: how long probation lasts when HR leaves the end date blank (PLACEHOLDER until JB Elite confirms; the Labor
# Code allows up to 6 months), and how far ahead People Hub's Overview looks for probations and contracts ending.
DEFAULT_PROBATION = {"months": 6, "ending_within_days": 30}


async def probation_rule() -> dict:
    from app.rules import get
    return {**DEFAULT_PROBATION, **(await get("hr_probation_months", {}) or {})}


DEFAULT_ONBOARDING = [
    {"key": "contract", "task": "Sign employment contract", "owner": "hr_officer", "due_days": 0},
    {"key": "gov_ids", "task": "Submit government IDs and bank details", "owner": "employee", "due_days": 3},
    {"key": "account", "task": "Create platform account and email", "owner": "super_admin", "due_days": 1},
    {"key": "equipment", "task": "Issue laptop, phone and ID", "owner": "hr_officer", "due_days": 1},
    {"key": "orientation", "task": "Company orientation and rulebook walkthrough", "owner": "hr_officer", "due_days": 5},
    {"key": "manager_intro", "task": "First week plan with manager", "owner": "manager", "due_days": 5},
    {"key": "probation_review", "task": "Probation review scheduled", "owner": "hr_officer", "due_days": 150},
]
DEFAULT_ADMIN_REQUEST_TYPES = {
    "coe": "Certificate of employment", "id_replacement": "ID replacement", "equipment": "Equipment request",
    "travel_booking": "Travel booking", "facilities": "Facilities or office request", "other": "Other",
}
DEFAULT_PARALLEL_RUN = {"tolerance_minor": 100, "tool": "mock"}  # net difference that is flagged (1.00)


def _num(v, name, allow_none=False):
    if v is None and allow_none:
        return
    if not isinstance(v, (int, float)) or v < 0:
        raise ValueError(f"{name} must be a number >= 0")


@validator("leave_policy")
def _v_leave(value):
    if not isinstance(value, dict) or not value:
        raise ValueError("leave_policy must map country -> leave types")
    for country, types in value.items():
        if not isinstance(types, dict) or not types:
            raise ValueError(f"{country}: needs at least one leave type")
        for key, t in types.items():
            if not isinstance(t, dict) or not t.get("label"):
                raise ValueError(f"{country}.{key}: needs a label")
            _num(t.get("days"), f"{country}.{key}.days", allow_none=True)
            if not isinstance(t.get("paid"), bool):
                raise ValueError(f"{country}.{key}.paid must be true or false")


@validator("clock_reauth")
def _v_clock_reauth(value):
    if not isinstance(value, dict):
        raise ValueError("clock_reauth must be an object")
    if not isinstance(value.get("enabled", True), bool):
        raise ValueError("enabled must be true or false")
    methods = value.get("methods", ["passkey", "password"])
    if not isinstance(methods, list) or not methods or any(m not in ("passkey", "password") for m in methods):
        raise ValueError("methods must list passkey and/or password")
    m = value.get("token_minutes", 5)
    if not isinstance(m, int) or not 1 <= m <= 30:
        raise ValueError("token_minutes must be a whole number from 1 to 30")


@validator("attendance_policy")
def _v_att(value):
    if not isinstance(value, dict):
        raise ValueError("attendance_policy must be an object")
    hh, _, mm = str(value.get("shift_start", "")).partition(":")
    if not (hh.isdigit() and mm.isdigit() and 0 <= int(hh) < 24 and 0 <= int(mm) < 60):
        raise ValueError("shift_start must be HH:MM")
    _num(value.get("grace_minutes"), "grace_minutes")
    if not value.get("hours_per_day") or value["hours_per_day"] <= 0:
        raise ValueError("hours_per_day must be > 0")
    if not isinstance(value.get("work_days"), list) or any(d not in range(7) for d in value["work_days"]):
        raise ValueError("work_days must list weekday numbers 0 (Mon) to 6 (Sun)")


def _v_brackets(brackets, where):
    if not isinstance(brackets, list) or not brackets:
        raise ValueError(f"{where}: needs brackets")
    overs = [b.get("over") for b in brackets]
    if overs[0] != 0 or any(not isinstance(o, int) or o < 0 for o in overs) or overs != sorted(set(overs)):
        raise ValueError(f"{where}: bracket 'over' values must start at 0 and ascend")
    for b in brackets:
        _num(b.get("base"), f"{where}.base")
        if not isinstance(b.get("rate_pct"), (int, float)) or not 0 <= b["rate_pct"] <= 100:
            raise ValueError(f"{where}: rate_pct must be 0 to 100")


def validate_company_payroll(cid: str, cfg: dict):
    if not isinstance(cfg, dict):
        raise ValueError(f"{cid}: must be an object")
    if cfg.get("country") not in COUNTRIES:
        raise ValueError(f"{cid}: country must be one of {COUNTRIES}")
    if cfg.get("frequency") not in FREQUENCIES:
        raise ValueError(f"{cid}: frequency must be one of {FREQUENCIES}")
    for k in ("working_days_per_month", "hours_per_day"):
        if not isinstance(cfg.get(k), (int, float)) or cfg[k] <= 0:
            raise ValueError(f"{cid}: {k} must be > 0")
    ot = cfg.get("ot_multipliers") or {}
    if not isinstance(ot.get("regular"), (int, float)) or ot["regular"] < 1:
        raise ValueError(f"{cid}: ot_multipliers.regular must be >= 1")
    for group in ("allowances", "deductions"):
        for a in cfg.get(group) or []:
            if not a.get("code") or not a.get("label"):
                raise ValueError(f"{cid}: each of {group} needs a code and label")
            if not isinstance(a.get("amount_minor"), int) or a["amount_minor"] < 0:
                raise ValueError(f"{cid}: {group}.{a.get('code')}.amount_minor must be a whole number >= 0")
    st = cfg.get("statutory") or {}
    for c in st.get("contributions") or []:
        if not c.get("code") or not c.get("label"):
            raise ValueError(f"{cid}: each contribution needs a code and label")
        for k in ("ee_pct", "er_pct"):
            if not isinstance(c.get(k), (int, float)) or not 0 <= c[k] <= 100:
                raise ValueError(f"{cid}: {c['code']}.{k} must be 0 to 100")
        _num(c.get("base_min", 0), f"{cid}.{c['code']}.base_min")
        _num(c.get("base_max"), f"{cid}.{c['code']}.base_max", allow_none=True)
        if c.get("base_max") is not None and c["base_max"] < (c.get("base_min") or 0):
            raise ValueError(f"{cid}: {c['code']} base_max must be >= base_min")
    w = st.get("withholding") or {}
    if w.get("method") not in WITHHOLDING_METHODS:
        raise ValueError(f"{cid}: withholding.method must be one of {WITHHOLDING_METHODS}")
    if w["method"] in ("brackets_monthly", "annual_progressive"):
        _v_brackets(w.get("brackets"), f"{cid}.withholding")
    if w["method"] == "flat" and (not isinstance(w.get("rate_pct"), (int, float)) or not 0 <= w["rate_pct"] <= 100):
        raise ValueError(f"{cid}: flat withholding needs rate_pct 0 to 100")


@validator("payroll_config")
def _v_payroll(value):
    if not isinstance(value, dict) or not value:
        raise ValueError("payroll_config must map company id -> settings")
    for cid, cfg in value.items():
        validate_company_payroll(cid, cfg)


@validator("onboarding_template")
def _v_onb(value):
    if not isinstance(value, list) or not value:
        raise ValueError("onboarding_template needs at least one task")
    keys = [t.get("key") for t in value]
    if any(not k for k in keys) or len(set(keys)) != len(keys):
        raise ValueError("each task needs a unique key")
    for t in value:
        if not t.get("task"):
            raise ValueError(f"{t['key']}: needs a task")
        _num(t.get("due_days", 0), f"{t['key']}.due_days")


@validator("hr_alerts")
def _v_alerts(value):
    if not isinstance(value, dict) or not isinstance(value.get("cert_expiry_days"), int) or value["cert_expiry_days"] < 1:
        raise ValueError("cert_expiry_days must be a whole number >= 1")


@validator("hr_probation_months")
def _v_probation(value):
    if not isinstance(value, dict):
        raise ValueError("hr_probation_months must be an object")
    m = value.get("months")
    if not isinstance(m, int) or isinstance(m, bool) or not 1 <= m <= 24:
        raise ValueError("months must be a whole number from 1 to 24")
    d = value.get("ending_within_days", DEFAULT_PROBATION["ending_within_days"])
    if not isinstance(d, int) or isinstance(d, bool) or not 1 <= d <= 365:
        raise ValueError("ending_within_days must be a whole number from 1 to 365")


@validator("admin_request_types")
def _v_types(value):
    if not isinstance(value, dict) or not value or any(not isinstance(v, str) or not v for v in value.values()):
        raise ValueError("admin_request_types maps a key to its label")


@validator("parallel_run")
def _v_parallel(value):
    if not isinstance(value, dict):
        raise ValueError("parallel_run must be an object")
    _num(value.get("tolerance_minor"), "tolerance_minor")


async def seed_rules(db):
    await seed(db, "leave_policy", DEFAULT_LEAVE_POLICY, category="hr", label="Leave types and entitlements",
               description="Leave types per country: days per year (null = no limit) and whether they are paid "
                           "(HR-02).", placeholder=True)
    await seed(db, "attendance_capture", DEFAULT_CAPTURE, category="hr", label="Clock-in photo and location",
               description="Which roles clock in with a photo and location, and how long an offline clock-in may wait "
                           "(P11.1)", placeholder=True)
    await seed(db, "clock_reauth", DEFAULT_CLOCK_REAUTH, category="hr", label="Confirm it's you to clock in",
               description="Clocking in and out needs a passkey or the password, checked just then (P22). Offline clocks are "
                           "kept, flagged not verified and sent to HR.", placeholder=True)
    await seed(db, "attendance_policy", DEFAULT_ATTENDANCE, category="hr", label="Attendance policy",
               description="Shift start, grace minutes before a clock-in counts as late, hours per day and working "
                           "days (HR-02).", placeholder=True)
    await seed(db, "payroll_config", DEFAULT_PAYROLL_CONFIG, category="hr", label="Payroll configuration",
               description="Per company: pay frequency, working days, overtime multipliers, allowances, deductions and "
                           "statutory tables (PH SSS, PhilHealth, Pag-IBIG, BIR; TH social security and PIT; SG CPF; "
                           "US placeholder). Amounts in minor units (HR-03, Sec. 7.2).", placeholder=True)
    await seed(db, "hr_alerts", DEFAULT_HR_ALERTS, category="hr", label="HR alerts",
               description="Days before a certification expires when HR and the employee are alerted (HR-05).",
               placeholder=True)
    await seed(db, "hr_probation_months", DEFAULT_PROBATION, category="hr", label="Probation length",
               description="Months of probation from the hire date when HR leaves the end date blank, and how many days "
                           "ahead People Hub's Overview lists probations and contracts ending (P21 C).", placeholder=True)
    await seed(db, "onboarding_template", DEFAULT_ONBOARDING, category="hr", label="Onboarding checklist",
               description="Tasks created for every new hire, with owner and days from the start date (HR-06).",
               placeholder=True)
    await seed(db, "admin_request_types", DEFAULT_ADMIN_REQUEST_TYPES, category="hr", label="Admin request types",
               description="Administrative requests employees can file from self-service (HR-07).", placeholder=True)
    await seed(db, "parallel_run", DEFAULT_PARALLEL_RUN, category="hr", label="Payroll parallel run",
               description="Net pay difference (minor units) flagged when comparing the current payroll tool with the "
                           "platform during the parallel run (INT-06).", placeholder=True)
    await seed(db, "clockin_reminder", DEFAULT_CLOCKIN_REMINDER, category="hr", label="Clock-in reminder",
               description="Push \"You haven't clocked in yet\" this many minutes after shift start plus grace, once a day, "
                           "to staff with an employee record who have not clocked in (P18B). Skips rest days and leave.",
               placeholder=True)
