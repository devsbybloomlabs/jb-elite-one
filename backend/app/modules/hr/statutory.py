"""HR-03 payroll arithmetic: statutory contributions, withholding and a payslip from its inputs. Pure functions
(no database) so they can be unit tested; amounts are integer minor units in the company currency.

Contributions and tax are worked out on monthly equivalents and then scaled to the cycle (a semi-monthly cycle
is half a month), so both halves of a PH month add up to the monthly table values."""

from decimal import ROUND_HALF_UP, Decimal


def _r(x) -> int:
    return int(Decimal(str(x)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def contribution(c: dict, monthly_base: int) -> tuple[int, int]:
    """(employee, employer) monthly amounts for one contribution table."""
    base = max(int(monthly_base), int(c.get("base_min") or 0))
    if c.get("base_max") is not None:
        base = min(base, int(c["base_max"]))
    step = int(c.get("round_to") or 0)
    if step:  # e.g. SSS monthly salary credit in steps of 500
        base = _r(Decimal(base) / step) * step
    return _r(base * c["ee_pct"] / 100), _r(base * c["er_pct"] / 100)


def bracket_tax(brackets: list[dict], income: int) -> int:
    if income <= 0:
        return 0
    row = [b for b in brackets if income > b["over"]] or [brackets[0]]
    b = row[-1]
    return _r(b["base"] + (income - b["over"]) * b["rate_pct"] / 100)


def withholding(w: dict, monthly_taxable: int) -> int:
    """Monthly tax withheld on taxable pay (after employee contributions)."""
    method = (w or {}).get("method", "none")
    if monthly_taxable <= 0 or method == "none":
        return 0
    if method == "flat":
        return _r(monthly_taxable * w["rate_pct"] / 100)
    if method == "brackets_monthly":
        return bracket_tax(w["brackets"], monthly_taxable)
    if method == "annual_progressive":  # TH: annualise, take the expense deduction and personal allowance
        annual = monthly_taxable * 12
        expense = min(_r(annual * w.get("expense_pct", 0) / 100), int(w.get("expense_cap_minor") or 0))
        net = annual - expense - int(w.get("personal_allowance_minor") or 0)
        return _r(bracket_tax(w["brackets"], net) / 12)
    raise ValueError(f"Unknown withholding method {method}")


def payslip(*, cfg: dict, employee: dict, fraction: float, attendance: dict, ot_hours: dict, inputs: list[dict]) -> dict:
    """One employee's payslip for a cycle.

    attendance: {absent_days, unpaid_leave_days, late_minutes} inside the cycle.
    ot_hours: {"regular": h, "rest_day": h, "holiday": h} approved overtime inside the cycle.
    inputs: payroll inputs already converted to the company currency [{id, kind, amount_minor, label}].
    """
    pay = employee.get("pay") or {}
    days = Decimal(str(cfg["working_days_per_month"]))
    monthly = Decimal(int(pay.get("base_minor") or 0))
    if pay.get("basis") == "daily":
        monthly = monthly * days
    daily = monthly / days
    hourly = daily / Decimal(str(cfg["hours_per_day"]))
    f = Decimal(str(fraction))
    lines = []

    def add(code, label, typ, amount, **extra):
        amount = int(amount)
        if amount:
            lines.append({"code": code, "label": label, "type": typ, "amount_minor": amount, **extra})
        return amount

    basic = add("basic", "Basic pay", "earning", _r(monthly * f), taxable=True)
    absent = add("absences", f"Absences ({attendance.get('absent_days', 0)} d)", "earning",
                 -_r(daily * attendance.get("absent_days", 0)), taxable=True)
    unpaid = add("unpaid_leave", f"Leave without pay ({attendance.get('unpaid_leave_days', 0)} d)", "earning",
                 -_r(daily * attendance.get("unpaid_leave_days", 0)), taxable=True)
    late = 0
    if cfg.get("late_deduction") and attendance.get("late_minutes"):
        late = add("tardiness", f"Tardiness ({attendance['late_minutes']} min)", "earning",
                   -_r(hourly / 60 * attendance["late_minutes"]), taxable=True)
    # never deduct more than the basic pay of the cycle
    if basic + absent + unpaid + late < 0:
        over = -(basic + absent + unpaid + late)
        for ln in reversed(lines):
            if ln["amount_minor"] < 0 and over:
                cut = min(over, -ln["amount_minor"])
                ln["amount_minor"] += cut
                over -= cut
        lines[:] = [ln for ln in lines if ln["amount_minor"]]
    ot_total = 0
    for kind, hours in (ot_hours or {}).items():
        mult = (cfg.get("ot_multipliers") or {}).get(kind, (cfg.get("ot_multipliers") or {}).get("regular", 1.25))
        if hours:
            ot_total += add(f"ot_{kind}", f"Overtime {kind.replace('_', ' ')} ({hours:g} h x {mult:g})", "earning",
                            _r(hourly * Decimal(str(hours)) * Decimal(str(mult))), taxable=True)
    allowances = list(cfg.get("allowances") or []) + list(pay.get("allowances") or [])
    for a in allowances:
        add(f"alw_{a['code']}", a["label"], "earning", _r(Decimal(int(a["amount_minor"])) * f),
            taxable=bool(a.get("taxable", True)))
    commission = reimbursement = adjustments = advance = 0
    for i in inputs:
        if i["kind"] == "commission":
            commission += add("commission", i["label"], "earning", i["amount_minor"], taxable=True, input_id=i["id"])
        elif i["kind"] == "reimbursement":
            reimbursement += add("reimbursement", i["label"], "earning", i["amount_minor"], taxable=False,
                                 input_id=i["id"])
        elif i["kind"] == "adjustment":
            adjustments += add("adjustment", i["label"], "earning", i["amount_minor"], taxable=True, input_id=i["id"])
        elif i["kind"] == "advance_deduction":
            advance += add("advance", i["label"], "deduction", i["amount_minor"], input_id=i["id"])
    earnings = [ln for ln in lines if ln["type"] == "earning"]
    gross = sum(ln["amount_minor"] for ln in earnings if ln["code"] not in ("commission", "reimbursement"))
    taxable = sum(ln["amount_minor"] for ln in earnings if ln.get("taxable"))

    # statutory on the monthly basic salary, scaled to the cycle
    st = cfg.get("statutory") or {}
    ee_total = er_total = 0
    for c in st.get("contributions") or []:
        ee, er = contribution(c, int(monthly))
        ee_total += add(f"ee_{c['code']}", f"{c['label']} (employee)", "deduction", _r(ee * f))
        er_total += add(f"er_{c['code']}", f"{c['label']} (employer)", "employer", _r(er * f))
    monthly_taxable = _r((Decimal(taxable) / f) - Decimal(ee_total) / f) if f else 0
    wht = add("withholding", (st.get("withholding") or {}).get("label", "Withholding tax"), "deduction",
              _r(withholding(st.get("withholding") or {}, monthly_taxable) * f))
    other = 0
    for d in list(cfg.get("deductions") or []) + list(pay.get("deductions") or []):
        other += add(f"ded_{d['code']}", d["label"], "deduction", _r(Decimal(int(d["amount_minor"])) * f))
    net = gross + commission + reimbursement - ee_total - wht - other - advance
    return {
        "lines": lines, "gross_minor": gross, "commission_minor": commission, "reimbursement_minor": reimbursement,
        "employee_contrib_minor": ee_total, "employer_contrib_minor": er_total, "withholding_minor": wht,
        "other_deductions_minor": other, "advance_deductions_minor": advance, "net_minor": net,
        "taxable_minor": taxable, "overtime_minor": ot_total, "adjustments_minor": adjustments,
        "rates": {"monthly_minor": _r(monthly), "daily_minor": _r(daily), "hourly_minor": _r(hourly)},
    }
