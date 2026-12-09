"""/api/hr/statutory (P13d, Sprout parity): Philippine statutory outputs from paid and approved payslips.

- versioned statutory tables (rule `statutory_tables`, PLACEHOLDER: 2026 values to verify with JB's payroll provider)
- monthly remittance lists for SSS, PhilHealth and Pag-IBIG (employee and employer share per person)
- BIR 1601-C monthly summary of compensation and tax withheld
- BIR 2316 per employee for a year, and the year-end alphalist (one row per employee)
- 13th month pay: basic pay earned in the year divided by 12, with the BIR tax-exempt ceiling

Every figure comes from what payroll actually computed and paid, so the reports match the payslips to the peso.
Government IDs are shown only to people with hr export rights. CSV with ?format=csv."""

from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from app.core import audit
from app.core.db import db
from app.core.export import to_csv
from app.core.rbac import can, require, scope_filter
from app.core.security import decrypt
from app.rules import get, seed

router = APIRouter(prefix="/statutory", tags=["hr"])

COUNTED = ("approved", "paid", "released")
EXEMPT_13TH_MINOR = 9_000_000  # PHP 90,000 ceiling for 13th month and other benefits (TRAIN law)

DEFAULT_TABLES = {
    "PH": [
        {"effective": "2025-01-01", "note": "SSS 15% (EE 5, ER 10) on MSC 5,000-35,000; PhilHealth 5% split on 10,000-100,000;"
                                            " Pag-IBIG 2% each on up to 10,000",
         "sss": {"ee_pct": 5.0, "er_pct": 10.0, "msc_min": 500_000, "msc_max": 3_500_000},
         "philhealth": {"ee_pct": 2.5, "er_pct": 2.5, "base_min": 1_000_000, "base_max": 10_000_000},
         "pagibig": {"ee_pct": 2.0, "er_pct": 2.0, "base_max": 1_000_000}},
        {"effective": "2026-01-01", "note": "2026: same rates as 2025 until the agencies publish changes (verify)",
         "sss": {"ee_pct": 5.0, "er_pct": 10.0, "msc_min": 500_000, "msc_max": 3_500_000},
         "philhealth": {"ee_pct": 2.5, "er_pct": 2.5, "base_min": 1_000_000, "base_max": 10_000_000},
         "pagibig": {"ee_pct": 2.0, "er_pct": 2.0, "base_max": 1_000_000}},
    ],
}

FORMS = {"sss": ("ee_sss", "er_sss", "SSS"), "philhealth": ("ee_philhealth", "er_philhealth", "PhilHealth"),
         "pagibig": ("ee_pagibig", "er_pagibig", "Pag-IBIG")}


async def seed_rules(db_):
    await seed(db_, "statutory_tables", DEFAULT_TABLES, category="hr", label="Statutory tables by year",
               description="Philippine SSS, PhilHealth and Pag-IBIG rates by effective date, for statutory reports "
                           "(P13d). Verify the 2026 rows with JB Elite's payroll provider.", placeholder=True)


async def table_for(country: str, on: str) -> dict:
    rows = sorted((await get("statutory_tables", DEFAULT_TABLES) or {}).get(country, []), key=lambda r: r["effective"])
    hit = [r for r in rows if r["effective"] <= on]
    if not hit:
        raise HTTPException(404, f"No statutory table for {country} on {on}")
    return hit[-1]


def _comp(slip: dict) -> tuple[int, int]:
    """(compensation, taxable compensation) from the payslip lines. Reimbursements are not compensation; commissions
    and other one-off pay are (they sit outside gross_minor on the payslip)."""
    comp = taxable = 0
    for ln in slip.get("lines") or []:
        if ln.get("type") != "earning" or ln.get("code") == "reimbursement":
            continue
        amt = int(ln.get("amount_minor") or 0)
        comp += amt
        if ln.get("taxable"):
            taxable += amt
    return comp, taxable


def _line(slip: dict, code: str) -> int:
    return sum(int(ln.get("amount_minor") or 0) for ln in slip.get("lines") or [] if ln.get("code") == code)


async def _slips(user: dict, company_id: str, start: str, end: str) -> list[dict]:
    q = {**scope_filter(user), "company_id": company_id, "status": {"$in": list(COUNTED)},
         "period": {"$gte": start[:7], "$lte": end[:7]}}
    return [s async for s in db.payslips.find(q)]


async def _employees(ids: list[str], show_ids: bool) -> dict:
    out = {}
    async for e in db.employees.find({"_id": {"$in": ids}}, {"name": 1, "employee_no": 1, "gov_ids_enc": 1, "department": 1}):
        gov = {}
        if show_ids:
            for k, v in (e.get("gov_ids_enc") or {}).items():
                try:
                    gov[k] = decrypt(v)
                except Exception:
                    gov[k] = ""
        out[e["_id"]] = {"name": e.get("name"), "employee_no": e.get("employee_no"), "department": e.get("department"), "gov": gov}
    return out


def _csv_or_json(rows, cols, name, fmt, extra=None):
    if fmt == "csv":
        return Response(to_csv(rows, cols), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    return {"items": rows, "columns": [{"key": c[0], "label": c[1]} for c in cols], **(extra or {})}


def _month(period: str) -> tuple[str, str]:
    try:
        y, m = int(period[:4]), int(period[5:7])
        return date(y, m, 1).isoformat(), period
    except (ValueError, IndexError):
        raise HTTPException(422, "period must be YYYY-MM")


@router.get("/tables")
async def tables(user: dict = Depends(require("hr")), country: str = "PH", on: str | None = None):
    return {"country": country, "current": await table_for(country, on or date.today().isoformat()),
            "all": (await get("statutory_tables", DEFAULT_TABLES) or {}).get(country, [])}


@router.get("/remittance")
async def remittance(user: dict = Depends(require("hr", "export")), form: str = Query(..., pattern="^(sss|philhealth|pagibig)$"),
                     period: str = Query(...), company_id: str = "JBE-PH", format: str = "json"):
    """Monthly contribution list for one agency: employee share, employer share and total per person."""
    start, _ = _month(period)
    ee_code, er_code, label = FORMS[form]
    slips = await _slips(user, company_id, start, start)
    per = defaultdict(lambda: {"ee_minor": 0, "er_minor": 0})
    for s in slips:
        per[s["employee_id"]]["ee_minor"] += _line(s, ee_code)
        per[s["employee_id"]]["er_minor"] += _line(s, er_code)
    emps = await _employees(list(per), True)
    id_key = {"sss": "sss", "philhealth": "philhealth", "pagibig": "pagibig"}[form]
    rows = [{"employee_no": emps.get(eid, {}).get("employee_no"), "name": emps.get(eid, {}).get("name"),
             "gov_id": emps.get(eid, {}).get("gov", {}).get(id_key, ""), "ee_minor": v["ee_minor"], "er_minor": v["er_minor"],
             "total_minor": v["ee_minor"] + v["er_minor"]} for eid, v in per.items() if v["ee_minor"] or v["er_minor"]]
    rows.sort(key=lambda r: r["name"] or "")
    totals = {k: sum(r[k] for r in rows) for k in ("ee_minor", "er_minor", "total_minor")}
    await audit.log(user, "statutory.exported", "statutory", f"{form}:{period}", meta={"rows": len(rows), "company": company_id})
    cols = [("employee_no", "Employee no."), ("name", "Name"), ("gov_id", f"{label} no."), ("ee_minor", "Employee share", "money"),
            ("er_minor", "Employer share", "money"), ("total_minor", "Total", "money")]
    return _csv_or_json(rows, cols, f"{form}-remittance-{company_id}-{period}", format,
                        {"form": form, "label": label, "period": period, "totals": totals})


async def monthly_1601c(user: dict, company_id: str, period: str) -> dict:
    """The 1601-C month figures (also used by Finance > Tax forms, which reads payroll only through here)."""
    start, _ = _month(period)
    slips = await _slips(user, company_id, start, start)
    gross = sum(_comp(s)[0] for s in slips)
    taxable = sum(_comp(s)[1] for s in slips)
    return {"period": period, "employees": len({s["employee_id"] for s in slips}), "total_compensation_minor": gross,
            "statutory_contributions_minor": sum(int(s.get("employee_contrib_minor") or 0) for s in slips),
            "non_taxable_minor": max(0, gross - taxable), "taxable_compensation_minor": taxable,
            "tax_withheld_minor": sum(int(s.get("withholding_minor") or 0) for s in slips)}


@router.get("/1601c")
async def bir_1601c(user: dict = Depends(require("hr", "export")), period: str = Query(...), company_id: str = "JBE-PH",
                    format: str = "json"):
    """BIR 1601-C: monthly remittance of tax withheld on compensation."""
    row = await monthly_1601c(user, company_id, period)
    await audit.log(user, "statutory.exported", "statutory", f"1601c:{period}", meta={"company": company_id})
    cols = [("period", "Month"), ("employees", "Employees"), ("total_compensation_minor", "Total compensation", "money"),
            ("statutory_contributions_minor", "SSS, PhilHealth, Pag-IBIG (employee)", "money"),
            ("non_taxable_minor", "Non-taxable compensation", "money"), ("taxable_compensation_minor", "Taxable compensation", "money"),
            ("tax_withheld_minor", "Tax withheld", "money")]
    return _csv_or_json([row], cols, f"bir-1601c-{company_id}-{period}", format, {"summary": row})


async def _year_rows(user: dict, company_id: str, year: int, show_ids: bool) -> list[dict]:
    slips = await _slips(user, company_id, f"{year}-01-01", f"{year}-12-31")
    per = defaultdict(lambda: {"gross_minor": 0, "taxable_minor": 0, "contrib_minor": 0, "tax_minor": 0, "basic_minor": 0, "slips": 0})
    for s in slips:
        p = per[s["employee_id"]]
        comp, tx = _comp(s)
        p["gross_minor"] += comp
        p["taxable_minor"] += tx
        p["contrib_minor"] += int(s.get("employee_contrib_minor") or 0)
        p["tax_minor"] += int(s.get("withholding_minor") or 0)
        p["basic_minor"] += _line(s, "basic") + _line(s, "tardiness")
        p["slips"] += 1
    emps = await _employees(list(per), show_ids)
    rows = []
    for eid, p in per.items():
        e = emps.get(eid, {})
        thirteenth = p["basic_minor"] // 12
        rows.append({"employee_id": eid, "employee_no": e.get("employee_no"), "name": e.get("name"), "tin": e.get("gov", {}).get("tin", ""),
                     "gross_minor": p["gross_minor"], "contrib_minor": p["contrib_minor"],
                     "non_taxable_minor": max(0, p["gross_minor"] - p["taxable_minor"]), "taxable_minor": p["taxable_minor"],
                     "tax_withheld_minor": p["tax_minor"], "thirteenth_month_minor": thirteenth,
                     "thirteenth_exempt_minor": min(thirteenth, EXEMPT_13TH_MINOR),
                     "thirteenth_taxable_minor": max(0, thirteenth - EXEMPT_13TH_MINOR), "payslips": p["slips"]})
    rows.sort(key=lambda r: r["name"] or "")
    return rows


@router.get("/alphalist")
async def alphalist(user: dict = Depends(require("hr", "export")), year: int = Query(..., ge=2000, le=2100),
                    company_id: str = "JBE-PH", format: str = "json"):
    """Year-end alphalist of employees: compensation, non-taxable and taxable pay, and tax withheld."""
    rows = await _year_rows(user, company_id, year, True)
    await audit.log(user, "statutory.exported", "statutory", f"alphalist:{year}", meta={"rows": len(rows), "company": company_id})
    cols = [("employee_no", "Employee no."), ("name", "Name"), ("tin", "TIN"), ("gross_minor", "Gross compensation", "money"),
            ("non_taxable_minor", "Non-taxable", "money"), ("taxable_minor", "Taxable", "money"),
            ("tax_withheld_minor", "Tax withheld", "money")]
    return _csv_or_json(rows, cols, f"alphalist-{company_id}-{year}", format, {"year": year})


@router.get("/2316/{employee_id}")
async def bir_2316(employee_id: str, user: dict = Depends(require("hr", "export")), year: int = Query(..., ge=2000, le=2100),
                   company_id: str = "JBE-PH"):
    """BIR 2316 figures for one employee and year (the certificate of compensation and tax withheld)."""
    row = next((r for r in await _year_rows(user, company_id, year, True) if r["employee_id"] == employee_id), None)
    if not row:
        raise HTTPException(404, "No paid payslips for this employee in that year")
    await audit.log(user, "statutory.exported", "statutory", f"2316:{employee_id}:{year}", meta={"company": company_id})
    return {"year": year, "company_id": company_id, **row}


@router.get("/13th-month")
async def thirteenth_month(user: dict = Depends(require("hr")), year: int = Query(..., ge=2000, le=2100),
                           company_id: str = "JBE-PH", format: str = "json"):
    """13th month pay preview: basic pay earned in the year (after tardiness) divided by 12 (PD 851)."""
    rows = await _year_rows(user, company_id, year, await can(user, "hr", "export"))
    cols = [("employee_no", "Employee no."), ("name", "Name"), ("thirteenth_month_minor", "13th month pay", "money"),
            ("thirteenth_exempt_minor", "Tax-exempt part", "money"), ("thirteenth_taxable_minor", "Taxable part", "money")]
    total = sum(r["thirteenth_month_minor"] for r in rows)
    return _csv_or_json(rows, cols, f"13th-month-{company_id}-{year}", format, {"year": year, "total_minor": total})


async def year_rows(user: dict, company_id: str, year: int, show_ids: bool = True) -> list[dict]:
    """One row per employee for the year (the alphalist and 2316 figures), for Finance > Tax forms."""
    return await _year_rows(user, company_id, year, show_ids)
