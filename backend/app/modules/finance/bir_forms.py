"""/api/accounting/bir (P14C): BIR forms inside Finance, auto-filled from payroll and the books.

1601-C, 1604-C and 2316 come from paid payslips (through hr/statutory_reports.py, which owns that math), 0619-E,
1601-EQ and 2307 from the expanded withholding register (`bir_ewt`: the books keep no EWT of their own yet), 2550Q from
the sales invoices, credit notes and the Input VAT account, 1702Q from the profit and loss. Each filled form returns its
items with number, value, whether the value is computed or overridden, the sources it came from and a list of gaps
(missing TIN, RDO and so on). The item numbers and layouts are PLACEHOLDERS until JB Elite's accountant confirms them
against the current BIR forms.

A form instance is (company, form, period, subject). Saving it as a draft stores manual overrides only; the figures are
recomputed on every open, and totals follow an overridden item. Marking it filed freezes a snapshot, so later payroll
or ledger changes cannot move a filed return."""

import re
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db, register_indexes
from app.core.dates import local_today
from app.core.ids import new_id, now
from app.core.rbac import require
from app.modules.common import actor, ensure_company
from app.modules.finance import ledger
from app.modules.finance.bir_render import render_csv, render_pdf, render_xlsx
from app.modules.finance.common import ACC, company
from app.modules.hr import statutory_reports as payroll_reports

router = APIRouter(prefix="/accounting/bir", tags=["bir"])

MISSING = object()
MONTHLY, QUARTERLY, ANNUAL = "month", "quarter", "year"
INCOME_TAX_RATE = 25.0  # RCIT (PLACEHOLDER: 20% applies to small corporations)
MCIT_RATE = 2.0  # minimum corporate income tax on gross income (PLACEHOLDER)

# What each form is, who files it and when (shown as the info tip and in the PDF). Deadlines are the usual manual-filing
# dates (PLACEHOLDER: eFPS filers have different days; JB Elite's accountant confirms).
FORMS = {
    "1601-C": {"title": "Monthly Remittance Return of Income Taxes Withheld on Compensation", "freq": MONTHLY, "subject": None,
               "what": "Reports the income tax you withheld from employees' pay in the month and remits it to BIR.",
               "who": "Every employer (withholding agent) with employees on payroll.", "deadline": "The 10th day of the following month."},
    "1604-C": {"title": "Annual Information Return of Income Taxes Withheld on Compensation", "freq": ANNUAL, "subject": None,
               "what": "The year's summary of compensation paid and tax withheld, with the alphalist of employees (Schedule 7.x).",
               "who": "Every employer, with the 2316s and the alphalist as attachments.", "deadline": "January 31 of the following year."},
    "2316": {"title": "Certificate of Compensation Payment / Tax Withheld", "freq": ANNUAL, "subject": "employee",
             "what": "One certificate per employee: what they earned in the year, what was non-taxable and what tax was withheld.",
             "who": "The employer gives each employee a signed copy and attaches copies to the 1604-C.", "deadline": "January 31 of the following year."},
    "0619-E": {"title": "Monthly Remittance Form of Creditable Income Taxes Withheld (Expanded)", "freq": MONTHLY, "subject": None,
               "what": "Remits the expanded withholding tax you took from supplier payments in the first and second month of a quarter.",
               "who": "Withholding agents that paid suppliers or professionals and withheld tax.", "deadline": "The 10th day of the following month (not filed for the quarter's last month)."},
    "1601-EQ": {"title": "Quarterly Remittance Return of Creditable Income Taxes Withheld (Expanded)", "freq": QUARTERLY, "subject": None,
                "what": "The quarter's expanded withholding tax, net of what the two 0619-E returns already remitted, with the QAP list of payees.",
                "who": "Withholding agents that paid suppliers or professionals and withheld tax.", "deadline": "The last day of the month after the quarter."},
    "2307": {"title": "Certificate of Creditable Tax Withheld at Source", "freq": QUARTERLY, "subject": "payee",
             "what": "One certificate per supplier for the quarter, so they can claim the tax you withheld as a credit.",
             "who": "The payor (JB Elite) gives it to each supplier it withheld from.", "deadline": "Within 20 days after the quarter ends."},
    "2550Q": {"title": "Quarterly Value-Added Tax Return", "freq": QUARTERLY, "subject": None,
              "what": "Output VAT on the quarter's sales less input VAT on purchases, and the VAT still payable.",
              "who": "VAT-registered businesses.", "deadline": "25 days after the quarter ends."},
    "1702Q": {"title": "Quarterly Income Tax Return for Corporations and Partnerships", "freq": QUARTERLY, "subject": None,
              "what": "Income tax on the profit year to date, less the tax already paid in earlier quarters and credits.",
              "who": "Corporations; filed for the first three quarters (the annual 1702 covers the year).", "deadline": "60 days after the quarter ends."},
}
GAP_LABEL = {"settings": "Company details"}


# ---------- periods ----------

def _month_end(y: int, m: int) -> date:
    return (date(y + (m == 12), m % 12 + 1, 1)) - timedelta(days=1)


def period_info(freq: str, period: str) -> dict:
    """Start (inclusive), end (inclusive and exclusive) dates and a label for 'YYYY-MM', 'YYYY-Qn' or 'YYYY'."""
    try:
        if freq == MONTHLY:
            y, m = int(period[:4]), int(period[5:7])
            if len(period) != 7 or period[4] != "-" or not 1 <= m <= 12:
                raise ValueError
            start, end, label = date(y, m, 1), _month_end(y, m), date(y, m, 1).strftime("%B %Y")
            months = [period]
        elif freq == QUARTERLY:
            m = re.fullmatch(r"(\d{4})-Q([1-4])", period)
            if not m:
                raise ValueError
            y, q = int(m[1]), int(m[2])
            start, end = date(y, 3 * q - 2, 1), _month_end(y, 3 * q)
            label = f"Q{q} {y}"
            months = [f"{y}-{mm:02d}" for mm in range(3 * q - 2, 3 * q + 1)]
        else:
            if not re.fullmatch(r"\d{4}", period):
                raise ValueError
            y = int(period)
            start, end, label = date(y, 1, 1), date(y, 12, 31), str(y)
            months = [f"{y}-{mm:02d}" for mm in range(1, 13)]
    except ValueError:
        want = {MONTHLY: "YYYY-MM", QUARTERLY: "YYYY-Q1 to YYYY-Q4", ANNUAL: "YYYY"}[freq]
        raise HTTPException(422, f"period must look like {want}")
    if not 2000 <= start.year <= 2100:
        raise HTTPException(422, "period must be between 2000 and 2100")
    return {"start": start.isoformat(), "end": end.isoformat(), "end_x": (end + timedelta(days=1)).isoformat(),
            "label": label, "year": start.year, "months": months, "end_date": end}


def due_date(form: str, period: str) -> str:
    p = period_info(FORMS[form]["freq"], period)
    e = p["end_date"]
    if form in ("1601-C", "0619-E"):
        return (e + timedelta(days=10)).isoformat()
    if form == "1601-EQ":
        return _month_end(*_next_month(e)).isoformat()
    if form == "2550Q":
        return (e + timedelta(days=25)).isoformat()
    if form == "1702Q":
        return (e + timedelta(days=60)).isoformat()
    if form == "2307":
        return (e + timedelta(days=20)).isoformat()
    return date(e.year + 1, 1, 31).isoformat()  # 1604-C, 2316


def _next_month(d: date) -> tuple[int, int]:
    return (d.year + (d.month == 12), d.month % 12 + 1)


# ---------- company details ----------

SETTING_KEYS = ("tin", "branch_code", "rdo_code", "registered_name", "trade_name", "address", "zip_code", "phone", "email",
                "line_of_business", "agent_category", "signatory_name", "signatory_title", "signatory_tin",
                "income_tax_rate_pct", "details_confirmed")
REQUIRED = {"tin": "TIN", "rdo_code": "RDO code", "registered_name": "registered name", "address": "registered address",
            "signatory_name": "authorized signatory"}


async def load_settings(company_id: str) -> dict:
    """Company details for the forms. Everything here is a PLACEHOLDER until `details_confirmed` is set."""
    co = await company(company_id)
    saved = await db.bir_settings.find_one({"company_id": company_id}) or {}
    cfg = {"tin": "", "branch_code": "000", "rdo_code": "", "registered_name": co["name"], "trade_name": "", "address": "",
           "zip_code": "", "phone": "", "email": "", "line_of_business": "", "agent_category": "private",
           "signatory_name": "", "signatory_title": "", "signatory_tin": "", "income_tax_rate_pct": INCOME_TAX_RATE,
           "details_confirmed": False}
    cfg.update({k: saved[k] for k in SETTING_KEYS if k in saved and saved[k] is not None})
    cfg["placeholder"] = not cfg["details_confirmed"]
    cfg["currency"] = co["currency"]
    cfg["missing"] = [REQUIRED[k] for k in REQUIRED if not str(cfg.get(k) or "").strip()]
    return cfg


class SettingsIn(BaseModel):
    company_id: str
    tin: str | None = Field(None, max_length=20)
    branch_code: str | None = Field(None, max_length=5)
    rdo_code: str | None = Field(None, max_length=5)
    registered_name: str | None = Field(None, max_length=150)
    trade_name: str | None = Field(None, max_length=150)
    address: str | None = Field(None, max_length=250)
    zip_code: str | None = Field(None, max_length=10)
    phone: str | None = Field(None, max_length=30)
    email: str | None = Field(None, max_length=120)
    line_of_business: str | None = Field(None, max_length=120)
    agent_category: str | None = Field(None, pattern="^(private|government)$")
    signatory_name: str | None = Field(None, max_length=120)
    signatory_title: str | None = Field(None, max_length=80)
    signatory_tin: str | None = Field(None, max_length=20)
    income_tax_rate_pct: float | None = Field(None, ge=0, le=60)
    details_confirmed: bool | None = None


@router.get("/settings")
async def get_settings(company_id: str, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    cfg = await load_settings(company_id)
    return {"settings": {k: cfg[k] for k in SETTING_KEYS}, "placeholder": cfg["placeholder"], "missing": cfg["missing"],
            "note": "PLACEHOLDER until the accountant confirms these details against JB Elite's BIR registration."}


@router.put("/settings")
async def put_settings(body: SettingsIn, user: dict = Depends(require("finance", "edit"))):
    ensure_company(user, body.company_id)
    await company(body.company_id)
    before = await load_settings(body.company_id)
    patch = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.model_dump(exclude={"company_id"}).items() if v is not None}
    await db.bir_settings.update_one({"company_id": body.company_id}, {"$set": {**patch, "updated_at": now(), "updated_by": actor(user)},
                                                                       "$setOnInsert": {"created_at": now()}}, upsert=True)
    after = await load_settings(body.company_id)
    await audit.log(user, "bir.settings", "bir_settings", body.company_id, before={k: before[k] for k in SETTING_KEYS},
                    after={k: after[k] for k in SETTING_KEYS}, company_id=body.company_id)
    return {"settings": {k: after[k] for k in SETTING_KEYS}, "placeholder": after["placeholder"], "missing": after["missing"]}


# ---------- expanded withholding register ----------

class EwtIn(BaseModel):
    company_id: str
    date: date
    payee_name: str = Field(..., min_length=1, max_length=150)
    payee_code: str | None = Field(None, max_length=40, description="supplier code, to group one supplier's rows")
    tin: str | None = Field(None, max_length=20)
    address: str | None = Field(None, max_length=250)
    atc: str = Field("WC158", min_length=3, max_length=10, description="alphanumeric tax code, e.g. WC158 (1% goods)")
    nature: str | None = Field(None, max_length=120)
    income_payment_minor: int = Field(..., gt=0, le=10 ** 15)
    rate_pct: float = Field(..., gt=0, le=40)
    tax_withheld_minor: int | None = Field(None, ge=0, le=10 ** 15, description="defaults to income payment x rate")
    reference: str | None = Field(None, max_length=60, description="supplier invoice or payment number")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "payee"


def pct_of(amount: int, rate: float) -> int:
    return int((Decimal(amount) * Decimal(str(rate)) / 100).quantize(Decimal(1), ROUND_HALF_UP))


def _ewt_view(e: dict) -> dict:
    return {"id": e["_id"], **{k: e.get(k) for k in ("company_id", "date", "payee_name", "payee_key", "tin", "address", "atc", "nature",
            "income_payment_minor", "rate_pct", "tax_withheld_minor", "reference")}}


@router.get("/ewt")
async def list_ewt(company_id: str, start: str | None = None, end: str | None = None, user: dict = Depends(require("finance"))):
    ensure_company(user, company_id)
    q: dict = {"company_id": company_id}
    if start or end:
        q["date"] = {**({"$gte": start} if start else {}), **({"$lte": end} if end else {})}
    return {"items": [_ewt_view(e) async for e in db.bir_ewt.find(q).sort([("date", -1), ("created_at", -1)]).limit(500)]}


@router.post("/ewt")
async def add_ewt(body: EwtIn, user: dict = Depends(require("finance", "create"))):
    ensure_company(user, body.company_id)
    await company(body.company_id)
    d = body.date.isoformat()
    await _assert_open(body.company_id, d)
    tax = body.tax_withheld_minor if body.tax_withheld_minor is not None else pct_of(body.income_payment_minor, body.rate_pct)
    doc = {"_id": new_id("ewt"), "company_id": body.company_id, "date": d, "payee_name": body.payee_name.strip(),
           "payee_key": body.payee_code or _slug(body.payee_name), "tin": (body.tin or "").strip(), "address": (body.address or "").strip(),
           "atc": body.atc.strip().upper(), "nature": body.nature, "income_payment_minor": body.income_payment_minor,
           "rate_pct": body.rate_pct, "tax_withheld_minor": tax, "reference": body.reference, "created_by": actor(user), "created_at": now()}
    await db.bir_ewt.insert_one(doc)
    await audit.log(user, "bir.ewt_added", "bir_ewt", doc["_id"], after=_ewt_view(doc), company_id=body.company_id)
    return _ewt_view(doc)


@router.delete("/ewt/{eid}")
async def delete_ewt(eid: str, user: dict = Depends(require("finance", "edit"))):
    e = await db.bir_ewt.find_one({"_id": eid})
    if not e:
        raise HTTPException(404, "Entry not found")
    ensure_company(user, e["company_id"])
    await _assert_open(e["company_id"], e["date"])
    await db.bir_ewt.delete_one({"_id": eid})
    await audit.log(user, "bir.ewt_removed", "bir_ewt", eid, before=_ewt_view(e), company_id=e["company_id"])
    return {"ok": True}


async def _assert_open(company_id: str, on: str):
    """A withholding entry can't be added to or removed from a period whose 1601-EQ, 0619-E or 2307 is already filed."""
    y, m = int(on[:4]), int(on[5:7])
    q = f"{y}-Q{(m - 1) // 3 + 1}"
    hit = await db.bir_forms.find_one({"company_id": company_id, "status": "filed", "$or": [
        {"form": {"$in": ["0619-E"]}, "period": f"{y}-{m:02d}"}, {"form": {"$in": ["1601-EQ", "2307"]}, "period": q}]})
    if hit:
        raise HTTPException(409, f"{hit['form']} for {hit['period']} is already filed. Reopen it before changing the register.")


# ---------- form building blocks ----------

def fld(part: str, no, key: str, label: str, kind: str, calc, note: str | None = None) -> dict:
    return {"part": part, "no": str(no), "key": key, "label": label, "kind": kind, "calc": calc, "note": note}


def _v(v: dict, k: str) -> int:
    return int(v.get(k) or 0)


def _header(c: dict, start_no: int, period_fields: list[dict]) -> list[dict]:
    cfg, part, n = c["cfg"], "Part I  Background information", start_no
    out = list(period_fields)
    tin = " ".join(x for x in (cfg["tin"], cfg["branch_code"]) if x) if cfg["tin"] else ""
    for key, label, val in (("tin", "TIN", tin), ("rdo", "RDO code", cfg["rdo_code"]), ("agent_name", "Withholding agent's name", cfg["registered_name"]),
                            ("address", "Registered address", cfg["address"]), ("zip", "ZIP code", cfg["zip_code"]),
                            ("phone", "Contact number", cfg["phone"]), ("email", "Email address", cfg["email"]),
                            ("category", "Category of withholding agent", cfg["agent_category"].capitalize())):
        out.append(fld(part, n, key, label, "text", val, "From Company details"))
        n += 1
    return out


def _period_fields(c: dict) -> list[dict]:
    p, part = c["p"], "Part I  Background information"
    if c["freq"] == MONTHLY:
        return [fld(part, 1, "period", "For the month (MM/YYYY)", "text", f"{p['months'][0][5:7]}/{p['year']}")]
    if c["freq"] == QUARTERLY:
        return [fld(part, 1, "year", "For the year", "text", str(p["year"])), fld(part, 2, "quarter", "Quarter", "text", c["period"][-1]),
                fld(part, 3, "from", "From", "date", p["start"]), fld(part, 4, "to", "To", "date", p["end"])]
    return [fld(part, 1, "year", "For the year", "text", str(p["year"]))]


def _penalties(part: str, n: int, due_key: str, prefix: str = "") -> list[dict]:
    return [fld(part, n, f"{prefix}surcharge", "Add: surcharge", "money", 0, "Only if filed late (PLACEHOLDER 0)"),
            fld(part, n + 1, f"{prefix}interest", "Add: interest", "money", 0), fld(part, n + 2, f"{prefix}compromise", "Add: compromise", "money", 0),
            fld(part, n + 3, f"{prefix}penalties", "Total penalties", "money", lambda v: _v(v, f"{prefix}surcharge") + _v(v, f"{prefix}interest") + _v(v, f"{prefix}compromise")),
            fld(part, n + 4, f"{prefix}total_due", "Total amount still due", "money", lambda v: _v(v, due_key) + _v(v, f"{prefix}penalties"))]


def _gap(gaps: list, key: str, msg: str, where: str = "settings"):
    gaps.append({"key": key, "message": msg, "where": where})


async def _months_of_ewt(company_id: str, start: str, end_x: str) -> list[dict]:
    return [e async for e in db.bir_ewt.find({"company_id": company_id, "date": {"$gte": start, "$lt": end_x}}).sort([("date", 1), ("created_at", 1)])]


# ---------- the forms ----------

async def build_1601c(c: dict) -> dict:
    s = await payroll_reports.monthly_1601c(c["user"], c["company_id"], c["period"])
    comp, contrib, other_nt = s["total_compensation_minor"], s["statutory_contributions_minor"], s["non_taxable_minor"]
    part2 = "Part II  Computation of tax"
    f = _header(c, 2, _period_fields(c)) + [
        fld(part2, 10, "atc", "Alphanumeric tax code (ATC)", "text", "WW010", "Compensation, other than minimum wage earners"),
        fld(part2, 15, "total_comp", "Total amount of compensation", "money", comp, "Payslip earnings; reimbursements are not compensation, commissions are"),
        fld(part2, 16, "smw", "Statutory minimum wage earners", "money", 0, "Not tracked; enter by hand if any"),
        fld(part2, 17, "mwe_other", "Holiday, overtime, night differential and hazard pay of minimum wage earners", "money", 0),
        fld(part2, 18, "thirteenth", "13th month pay and other benefits (tax-exempt part)", "money", 0, "Enter in the month it is paid"),
        fld(part2, 19, "de_minimis", "De minimis benefits", "money", 0),
        fld(part2, 20, "contrib", "SSS, GSIS, PhilHealth, HDMF and union dues (employee share)", "money", contrib, "Employee contributions on the payslips"),
        fld(part2, 21, "other_nontaxable", "Other non-taxable compensation", "money", other_nt, "Earnings flagged non-taxable on the payslips"),
        fld(part2, 22, "total_nontaxable", "Total non-taxable compensation", "money",
            lambda v: sum(_v(v, k) for k in ("smw", "mwe_other", "thirteenth", "de_minimis", "contrib", "other_nontaxable"))),
        fld(part2, 23, "taxable", "Total taxable compensation", "money", lambda v: max(0, _v(v, "total_comp") - _v(v, "total_nontaxable"))),
        fld(part2, 24, "tax_required", "Tax required to be withheld (as withheld on the payslips)", "money", s["tax_withheld_minor"]),
        fld(part2, 25, "adjustment", "Add: adjustment from the previous month", "money", 0),
        fld(part2, 26, "tax_remit", "Tax required to be remitted", "money", lambda v: _v(v, "tax_required") + _v(v, "adjustment")),
        fld(part2, 27, "prev_remit", "Less: tax remitted in the return previously filed (if amended)", "money", 0),
        fld(part2, 28, "other_pay", "Less: other payments made", "money", 0),
        fld(part2, 29, "total_pay", "Total tax payments", "money", lambda v: _v(v, "prev_remit") + _v(v, "other_pay")),
        fld(part2, 30, "still_due", "Tax still due / (overpayment)", "money", lambda v: _v(v, "tax_remit") - _v(v, "total_pay"))]
    f += _penalties(part2, 31, "still_due")
    gaps: list = []
    if not s["employees"]:
        gaps.append({"key": "no_payslips", "message": "No approved or paid payslips for this month, so every figure is zero.", "where": "hr"})
    return {"fields": f, "schedules": [], "gaps": gaps, "sources": [
        {"type": "payroll", "id": c["period"], "label": f"Paid payslips {c['period']} ({s['employees']} employees)", "link": "/hr/statutory"}]}


def _alpha_rows(rows: list[dict]) -> list[dict]:
    out = []
    for i, r in enumerate(rows, 1):
        nt = r["non_taxable_minor"] + r["contrib_minor"]
        out.append({"seq": i, "tin": r["tin"], "name": r["name"], "employee_no": r["employee_no"], "gross": r["gross_minor"],
                    "non_taxable": nt, "taxable": max(0, r["gross_minor"] - nt), "tax": r["tax_withheld_minor"],
                    "thirteenth": r["thirteenth_month_minor"]})
    return out


async def build_1604c(c: dict) -> dict:
    rows = await payroll_reports.year_rows(c["user"], c["company_id"], c["p"]["year"], True)
    alpha = _alpha_rows(rows)
    monthly = []
    for m in c["p"]["months"]:
        s = await payroll_reports.monthly_1601c(c["user"], c["company_id"], m)
        monthly.append({"month": m, "employees": s["employees"], "comp": s["total_compensation_minor"], "tax": s["tax_withheld_minor"]})
    part2 = "Part II  Summary of remittances"
    f = _header(c, 2, _period_fields(c)) + [
        fld(part2, 10, "employees", "Total number of employees with compensation in the year", "int", len(alpha)),
        fld(part2, 11, "total_comp", "Total compensation paid", "money", sum(a["gross"] for a in alpha)),
        fld(part2, 12, "total_nontaxable", "Total non-taxable compensation (including employee contributions)", "money", sum(a["non_taxable"] for a in alpha)),
        fld(part2, 13, "total_taxable", "Total taxable compensation", "money", lambda v: max(0, _v(v, "total_comp") - _v(v, "total_nontaxable"))),
        fld(part2, 14, "total_tax", "Total taxes withheld (per payslips)", "money", sum(a["tax"] for a in alpha)),
        fld(part2, 15, "remitted", "Total taxes remitted on the 12 monthly 1601-C returns", "money", sum(m["tax"] for m in monthly)),
        fld(part2, 16, "diff", "Difference: still to remit / (over-remitted)", "money", lambda v: _v(v, "total_tax") - _v(v, "remitted")),
        fld(part2, 17, "thirteenth_memo", "Memo: 13th month pay computed from basic pay", "money", sum(a["thirteenth"] for a in alpha))]
    gaps = []
    for a in alpha:
        if not a["tin"]:
            _gap(gaps, f"tin_{a['employee_no']}", f"{a['name']} has no TIN on the employee record, so the alphalist row is incomplete.", "hr")
    if not alpha:
        gaps.append({"key": "no_payslips", "message": f"No approved or paid payslips in {c['p']['year']}.", "where": "hr"})
    tcols = [{"key": "seq", "label": "Seq", "kind": "int"}, {"key": "tin", "label": "TIN", "kind": "text"}, {"key": "name", "label": "Employee", "kind": "text"},
             {"key": "gross", "label": "Gross compensation", "kind": "money"}, {"key": "non_taxable", "label": "Non-taxable", "kind": "money"},
             {"key": "taxable", "label": "Taxable", "kind": "money"}, {"key": "tax", "label": "Tax withheld", "kind": "money"}]
    return {"fields": f, "gaps": gaps, "sources": [{"type": "payroll", "id": str(c["p"]["year"]), "label": f"Paid payslips {c['p']['year']}", "link": "/hr/statutory"}],
            "schedules": [{"key": "alphalist", "title": "Schedule 7.x  Alphalist of employees", "columns": tcols, "rows": alpha,
                           "totals": {k: sum(a[k] for a in alpha) for k in ("gross", "non_taxable", "taxable", "tax")}},
                          {"key": "monthly", "title": "Monthly 1601-C remittances",
                           "columns": [{"key": "month", "label": "Month", "kind": "text"}, {"key": "employees", "label": "Employees", "kind": "int"},
                                       {"key": "comp", "label": "Compensation", "kind": "money"}, {"key": "tax", "label": "Tax withheld", "kind": "money"}],
                           "rows": monthly, "totals": {"comp": sum(m["comp"] for m in monthly), "tax": sum(m["tax"] for m in monthly)}}]}


async def build_2316(c: dict) -> dict:
    rows = await payroll_reports.year_rows(c["user"], c["company_id"], c["p"]["year"], True)
    r = next((x for x in rows if x["employee_id"] == c["subject"]), None)
    if not r:
        raise HTTPException(404, "No approved or paid payslips for this employee in that year")
    a = _alpha_rows([r])[0]
    emp = await db.employees.find_one({"_id": c["subject"]}, {"address": 1, "name": 1}) or {}
    c["subject_label"] = r["name"]
    p1, p2, p3 = "Part I  Employee", "Part II  Employer", "Part IV-A  Summary of compensation and tax withheld"
    cfg = c["cfg"]
    f = [fld(p1, 1, "year", "For the year", "text", str(c["p"]["year"])), fld(p1, 2, "from", "Period from", "date", c["p"]["start"]),
         fld(p1, 3, "to", "Period to", "date", c["p"]["end"]),
         fld(p1, 4, "emp_tin", "Employee TIN", "text", r["tin"], "From the employee record"),
         fld(p1, 5, "emp_name", "Employee's name", "text", r["name"]), fld(p1, 6, "emp_no", "Employee no.", "text", r["employee_no"] or ""),
         fld(p1, 7, "emp_address", "Registered address", "text", emp.get("address") or "", "Not kept on the employee record yet"),
         fld(p2, 10, "tin", "Employer TIN", "text", cfg["tin"]), fld(p2, 11, "agent_name", "Employer's name", "text", cfg["registered_name"]),
         fld(p2, 12, "address", "Registered address", "text", cfg["address"]), fld(p2, 13, "zip", "ZIP code", "text", cfg["zip_code"]),
         fld(p3, 19, "gross", "Gross compensation income from the present employer", "money", a["gross"], "Payslip earnings; reimbursements excluded, commissions included"),
         fld(p3, 20, "contrib", "Less: SSS, GSIS, PhilHealth, HDMF contributions and union dues (employee share)", "money", r["contrib_minor"]),
         fld(p3, 21, "other_nt", "Less: other non-taxable compensation (13th month, de minimis and so on)", "money", r["non_taxable_minor"]),
         fld(p3, 22, "total_nt", "Total non-taxable / exempt compensation", "money", lambda v: _v(v, "contrib") + _v(v, "other_nt")),
         fld(p3, 23, "taxable", "Taxable compensation income", "money", lambda v: max(0, _v(v, "gross") - _v(v, "total_nt"))),
         fld(p3, 24, "tax_due", "Tax due (as withheld through the year)", "money", r["tax_withheld_minor"], "Payroll withholds on the payslip; no year-end annualisation"),
         fld(p3, 25, "tax_withheld", "Tax withheld by the present employer", "money", r["tax_withheld_minor"]),
         fld(p3, 26, "adjust", "Year-end adjustment: still to withhold / (over-withheld)", "money", lambda v: _v(v, "tax_due") - _v(v, "tax_withheld")),
         fld(p3, 27, "memo13", "Memo: 13th month pay computed from basic pay", "money", r["thirteenth_month_minor"])]
    gaps = []
    if not r["tin"]:
        _gap(gaps, "emp_tin", f"{r['name']} has no TIN on the employee record.", "hr")
    if not emp.get("address"):
        _gap(gaps, "emp_address", f"{r['name']} has no registered address on the employee record.", "hr")
    return {"fields": f, "schedules": [], "gaps": gaps, "subject_label": r["name"], "sources": [
        {"type": "payroll", "id": c["subject"], "label": f"{r['name']}: {r['payslips']} payslips in {c['p']['year']}", "link": "/hr/statutory"}]}


def _sched_by_atc(entries: list[dict]) -> list[dict]:
    by: dict = {}
    for e in entries:
        x = by.setdefault(e["atc"], {"atc": e["atc"], "nature": e.get("nature") or "", "rate": e["rate_pct"], "income": 0, "tax": 0})
        x["income"] += e["income_payment_minor"]
        x["tax"] += e["tax_withheld_minor"]
    return sorted(by.values(), key=lambda x: x["atc"])


ATC_COLS = [{"key": "atc", "label": "ATC", "kind": "text"}, {"key": "nature", "label": "Nature of income payment", "kind": "text"},
            {"key": "rate", "label": "Rate %", "kind": "pct"}, {"key": "income", "label": "Income payments", "kind": "money"},
            {"key": "tax", "label": "Tax withheld", "kind": "money"}]


def _ewt_gaps(entries: list[dict]) -> list[dict]:
    gaps, seen = [], set()
    for e in entries:
        if not e.get("tin") and e["payee_key"] not in seen:
            seen.add(e["payee_key"])
            _gap(gaps, f"tin_{e['payee_key']}", f"{e['payee_name']} has no TIN in the withholding register.", "ewt")
    return gaps


EWT_SOURCE = {"type": "ewt", "id": "register", "label": "Expanded withholding register", "link": "/finance/tax-forms"}


async def build_0619e(c: dict) -> dict:
    if int(c["period"][5:7]) % 3 == 0:
        raise HTTPException(422, "0619-E is not filed for the last month of a quarter; that month goes on the 1601-EQ")
    entries = await _months_of_ewt(c["company_id"], c["p"]["start"], c["p"]["end_x"])
    total = sum(e["tax_withheld_minor"] for e in entries)
    part2 = "Part II  Tax remitted"
    f = _header(c, 2, _period_fields(c)) + [
        fld(part2, 10, "any_tax", "Any taxes withheld this month?", "text", "Yes" if total else "No"),
        fld(part2, 11, "atc", "Alphanumeric tax code(s)", "text", ", ".join(sorted({e["atc"] for e in entries})) or "WC158"),
        fld(part2, 14, "remittance", "Amount of remittance", "money", total, f"{len(entries)} register entries"),
        fld(part2, 15, "prev", "Less: amount remitted in the return previously filed (if amended)", "money", 0),
        fld(part2, 16, "net", "Net amount of remittance", "money", lambda v: _v(v, "remittance") - _v(v, "prev"))]
    f += _penalties(part2, 17, "net")
    gaps = _ewt_gaps(entries)
    if not entries:
        gaps.append({"key": "no_ewt", "message": "No expanded withholding entries for this month. Add them in the register if suppliers were paid with tax withheld.", "where": "ewt"})
    return {"fields": f, "gaps": gaps, "sources": [{**EWT_SOURCE, "label": f"Expanded withholding register, {c['period']} ({len(entries)} entries)"}],
            "schedules": [{"key": "by_atc", "title": "Tax withheld by ATC", "columns": ATC_COLS, "rows": _sched_by_atc(entries),
                           "totals": {"income": sum(e["income_payment_minor"] for e in entries), "tax": total}}]}


def _qap_rows(entries: list[dict]) -> list[dict]:
    by: dict = {}
    for e in entries:
        x = by.setdefault((e["payee_key"], e["atc"]), {"tin": e.get("tin") or "", "name": e["payee_name"], "atc": e["atc"], "nature": e.get("nature") or "",
                                                       "rate": e["rate_pct"], "income": 0, "tax": 0})
        x["income"] += e["income_payment_minor"]
        x["tax"] += e["tax_withheld_minor"]
    rows = sorted(by.values(), key=lambda r: (r["name"], r["atc"]))
    return [{"seq": i, **r} for i, r in enumerate(rows, 1)]


async def build_1601eq(c: dict) -> dict:
    entries = await _months_of_ewt(c["company_id"], c["p"]["start"], c["p"]["end_x"])
    per_month = {m: sum(e["tax_withheld_minor"] for e in entries if e["date"][:7] == m) for m in c["p"]["months"]}
    m1, m2, m3 = (per_month[m] for m in c["p"]["months"])
    total = m1 + m2 + m3
    part2 = "Part II  Computation of tax"
    f = _header(c, 5, _period_fields(c)) + [
        fld(part2, 14, "withheld", "Total taxes withheld for the quarter", "money", total, f"{len(entries)} register entries"),
        fld(part2, 15, "month1", "Less: remitted on the 0619-E for the first month", "money", m1, "Assumes the 0619-E was filed for the amount withheld that month"),
        fld(part2, 16, "month2", "Less: remitted on the 0619-E for the second month", "money", m2),
        fld(part2, 17, "prev", "Less: tax remitted in the return previously filed (if amended)", "money", 0),
        fld(part2, 18, "other", "Less: other payments made", "money", 0),
        fld(part2, 19, "total_pay", "Total remittances made", "money", lambda v: sum(_v(v, k) for k in ("month1", "month2", "prev", "other"))),
        fld(part2, 20, "still_due", "Tax still due / (overpayment)", "money", lambda v: _v(v, "withheld") - _v(v, "total_pay"))]
    f += _penalties(part2, 21, "still_due")
    gaps = _ewt_gaps(entries)
    if not entries:
        gaps.append({"key": "no_ewt", "message": "No expanded withholding entries in this quarter.", "where": "ewt"})
    qap = _qap_rows(entries)
    qcols = [{"key": "seq", "label": "Seq", "kind": "int"}, {"key": "tin", "label": "TIN", "kind": "text"}, {"key": "name", "label": "Payee", "kind": "text"},
             {"key": "atc", "label": "ATC", "kind": "text"}, {"key": "nature", "label": "Nature of income payment", "kind": "text"},
             {"key": "income", "label": "Income payments", "kind": "money"}, {"key": "rate", "label": "Rate %", "kind": "pct"},
             {"key": "tax", "label": "Tax withheld", "kind": "money"}]
    return {"fields": f, "gaps": gaps, "sources": [{**EWT_SOURCE, "label": f"Expanded withholding register, {c['p']['label']} ({len(entries)} entries)"}],
            "schedules": [{"key": "qap", "title": "QAP: Quarterly alphalist of payees", "columns": qcols, "rows": qap,
                           "totals": {"income": sum(r["income"] for r in qap), "tax": sum(r["tax"] for r in qap)}},
                          {"key": "by_atc", "title": "Tax withheld by ATC", "columns": ATC_COLS, "rows": _sched_by_atc(entries),
                           "totals": {"income": sum(e["income_payment_minor"] for e in entries), "tax": total}}]}


async def build_2307(c: dict) -> dict:
    entries = [e for e in await _months_of_ewt(c["company_id"], c["p"]["start"], c["p"]["end_x"]) if e["payee_key"] == c["subject"]]
    if not entries:
        raise HTTPException(404, "No withholding entries for this payee in that quarter")
    first, cfg = entries[0], c["cfg"]
    c["subject_label"] = first["payee_name"]
    by: dict = {}
    for e in entries:
        x = by.setdefault(e["atc"], {"atc": e["atc"], "nature": e.get("nature") or "", "rate": e["rate_pct"], "m1": 0, "m2": 0, "m3": 0, "income": 0, "tax": 0})
        x[("m1", "m2", "m3")[c["p"]["months"].index(e["date"][:7])]] += e["income_payment_minor"]
        x["income"] += e["income_payment_minor"]
        x["tax"] += e["tax_withheld_minor"]
    rows = sorted(by.values(), key=lambda r: r["atc"])
    p1, p2, p3 = "Part I  Payee", "Part II  Payor", "Part III  Details of income payments and tax withheld"
    f = [fld(p1, 1, "from", "For the period from", "date", c["p"]["start"]), fld(p1, 2, "to", "To", "date", c["p"]["end"]),
         fld(p1, 3, "payee_tin", "Payee TIN", "text", first.get("tin") or "", "From the withholding register"),
         fld(p1, 4, "payee_name", "Payee's name", "text", first["payee_name"]),
         fld(p1, 5, "payee_address", "Registered address", "text", first.get("address") or ""),
         fld(p2, 6, "tin", "Payor TIN", "text", cfg["tin"]), fld(p2, 7, "agent_name", "Payor's name", "text", cfg["registered_name"]),
         fld(p2, 8, "address", "Registered address", "text", cfg["address"]),
         fld(p3, 9, "income", "Total income payments", "money", sum(r["income"] for r in rows)),
         fld(p3, 10, "tax", "Total taxes withheld", "money", sum(r["tax"] for r in rows)),
         fld(p3, 11, "signatory", "Authorized signatory", "text", cfg["signatory_name"]),
         fld(p3, 12, "signatory_title", "Title / position", "text", cfg["signatory_title"])]
    gaps = _ewt_gaps(entries)
    if not first.get("address"):
        _gap(gaps, "payee_address", f"{first['payee_name']} has no address in the withholding register.", "ewt")
    cols = [{"key": "atc", "label": "ATC", "kind": "text"}, {"key": "nature", "label": "Nature of income payment", "kind": "text"},
            {"key": "m1", "label": c["p"]["months"][0], "kind": "money"}, {"key": "m2", "label": c["p"]["months"][1], "kind": "money"},
            {"key": "m3", "label": c["p"]["months"][2], "kind": "money"}, {"key": "income", "label": "Total", "kind": "money"},
            {"key": "tax", "label": "Tax withheld", "kind": "money"}]
    return {"fields": f, "gaps": gaps, "subject_label": first["payee_name"], "sources": [{**EWT_SOURCE, "label": f"{first['payee_name']}: {len(entries)} withholding entries"}],
            "schedules": [{"key": "income_payments", "title": "Income payments subject to withholding", "columns": cols, "rows": rows,
                           "totals": {k: sum(r[k] for r in rows) for k in ("m1", "m2", "m3", "income", "tax")}}]}


def _fx_amt(amount: int, inv: dict) -> int:
    rate = (inv.get("functional") or {}).get("rate") or 1
    return int(round(amount * float(rate))) if rate != 1 else int(amount)


async def build_2550q(c: dict) -> dict:
    cid, p = c["company_id"], c["p"]
    sales = {"vat": 0, "zero_rated": 0, "exempt": 0}
    output = 0
    inv_rows = []
    async for inv in db.invoices.find({"company_id": cid, "issue_date": {"$gte": p["start"], "$lt": p["end_x"]},
                                       "status": {"$nin": ["draft", "issuing", "void", "cancelled"]}}).sort("issue_date", 1):
        tax = _fx_amt(int(inv.get("tax_minor") or 0), inv)
        sub = _fx_amt(int(inv.get("subtotal_minor") or 0), inv)
        lines = [ln for ln in inv.get("lines") or [] if ln.get("tax_code") in sales]
        if lines and len(lines) == len(inv.get("lines") or []):
            for ln in lines:
                sales[ln["tax_code"]] += _fx_amt(int(ln.get("amount_minor") or 0), inv)
        elif tax > 0:
            sales["vat"] += sub
        elif (inv.get("tax_rate_pct") or 0) == 0 and any(ln.get("tax_code") == "exempt" for ln in inv.get("lines") or []):
            sales["exempt"] += sub
        else:
            sales["zero_rated"] += sub
        output += tax
        inv_rows.append({"date": inv.get("issue_date"), "number": inv.get("number"), "customer": inv.get("customer_name"), "net": sub, "tax": tax})
    cn_net = cn_tax = 0
    async for cn in db.credit_notes.find({"company_id": cid, "date": {"$gte": p["start"], "$lt": p["end_x"]}}):
        inv = await db.invoices.find_one({"_id": cn.get("invoice_id")}, {"functional": 1}) or {}
        t, n = _fx_amt(int(cn.get("tax_minor") or 0), inv), _fx_amt(int(cn.get("net_minor") or 0), inv)
        cn_tax += t
        cn_net += n
        inv_rows.append({"date": cn.get("date"), "number": cn.get("number"), "customer": f"{cn.get('customer_name')} (credit note)", "net": -n, "tax": -t})
    sales["vat"] -= cn_net
    output -= cn_tax
    books = await ledger.balances(cid, start=p["start"], end=p["end_x"])
    gl_out = sum(ledger.natural(r) for r in books if r["account"] == ACC["vat_out"])
    gl_in = sum(ledger.natural(r) for r in books if r["account"] == ACC["vat_in"])
    part2, part3, part4 = "Part II  Sales and output tax", "Part III  Input tax", "Part IV  Tax payable"
    f = _header(c, 5, _period_fields(c)) + [
        fld(part2, 31, "vatable", "Vatable sales / receipts (private)", "money", max(0, sales["vat"]), "Sales invoices issued in the quarter, less credit notes"),
        fld(part2, 32, "govt", "Sales to government", "money", 0, "Not tracked separately; enter by hand if any"),
        fld(part2, 33, "zero", "Zero-rated sales / receipts", "money", sales["zero_rated"], "Invoices to customers in another country"),
        fld(part2, 34, "exempt", "Exempt sales / receipts", "money", sales["exempt"]),
        fld(part2, 35, "total_sales", "Total sales / receipts", "money", lambda v: sum(_v(v, k) for k in ("vatable", "govt", "zero", "exempt"))),
        fld(part2, 36, "out_private", "Output tax on vatable sales (private)", "money", max(0, output)),
        fld(part2, 37, "out_govt", "Output tax on sales to government", "money", 0),
        fld(part2, 38, "output", "Total output tax due", "money", lambda v: _v(v, "out_private") + _v(v, "out_govt")),
        fld(part3, 39, "carry", "Input tax carried over from the previous quarter", "money", 0, "Enter from last quarter's return if there is an excess"),
        fld(part3, 40, "capital", "Input tax deferred on capital goods", "money", 0),
        fld(part3, 41, "other_begin", "Transitional and other input tax", "money", 0),
        fld(part3, 42, "current", "Input tax on the quarter's purchases of goods and services", "money", max(0, gl_in), "Account 1200 Input VAT in the books"),
        fld(part3, 43, "available", "Total available input tax", "money", lambda v: sum(_v(v, k) for k in ("carry", "capital", "other_begin", "current"))),
        fld(part3, 44, "deductions", "Less: input tax allocable to exempt sales and other deductions", "money", 0),
        fld(part3, 45, "allowable", "Total allowable input tax", "money", lambda v: _v(v, "available") - _v(v, "deductions")),
        fld(part4, 46, "net_vat", "Net VAT payable / (excess input tax)", "money", lambda v: _v(v, "output") - _v(v, "allowable")),
        fld(part4, 47, "cwv", "Less: creditable VAT withheld", "money", 0),
        fld(part4, 48, "advance", "Less: advance VAT payments", "money", 0),
        fld(part4, 49, "prev", "Less: VAT paid in the return previously filed (if amended)", "money", 0),
        fld(part4, 50, "credits", "Total tax credits / payments", "money", lambda v: _v(v, "cwv") + _v(v, "advance") + _v(v, "prev")),
        fld(part4, 51, "still_due", "Tax still payable / (overpayment)", "money", lambda v: _v(v, "net_vat") - _v(v, "credits"))]
    f += _penalties(part4, 52, "still_due")
    gaps = []
    if abs(output - gl_out) > 100:
        gaps.append({"key": "vat_mismatch", "message": f"Output VAT on the invoices ({output / 100:,.2f}) differs from the Output VAT account in the books "
                     f"({gl_out / 100:,.2f}). Check for adjustments posted by hand.", "where": "books"})
    if gl_in <= 0:
        gaps.append({"key": "no_input_vat", "message": "No input VAT is booked for this quarter. Purchases do not record VAT yet, so enter input tax by hand from supplier invoices.", "where": "books"})
    cols = [{"key": "date", "label": "Date", "kind": "text"}, {"key": "number", "label": "Document", "kind": "text"}, {"key": "customer", "label": "Customer", "kind": "text"},
            {"key": "net", "label": "Net sales", "kind": "money"}, {"key": "tax", "label": "Output VAT", "kind": "money"}]
    return {"fields": f, "gaps": gaps, "sources": [
        {"type": "invoices", "id": c["period"], "label": f"Sales invoices and credit notes {p['label']} ({len(inv_rows)})", "link": "/finance/sales-invoices"},
        {"type": "ledger", "id": "2100", "label": f"Output VAT {gl_out / 100:,.2f} and Input VAT {gl_in / 100:,.2f} in the books", "link": "/finance/accounts/2100"}],
        "schedules": [{"key": "sales", "title": "Sales listing", "columns": cols, "rows": inv_rows,
                       "totals": {"net": sum(r["net"] for r in inv_rows), "tax": sum(r["tax"] for r in inv_rows)}}]}


async def build_1702q(c: dict) -> dict:
    cid, p = c["company_id"], c["p"]
    q = int(c["period"][-1])
    ytd_start = date(p["year"], 1, 1).isoformat()
    rows = await ledger.balances(cid, start=ytd_start, end=p["end_x"])
    pnl = [r for r in rows if r["type"] in ("income", "expense") and not r.get("ic")]
    income = sum(ledger.natural(r) for r in pnl if r["type"] == "income")
    cogs = sum(ledger.natural(r) for r in pnl if r["type"] == "expense" and r["account"].startswith("5"))
    opex = sum(ledger.natural(r) for r in pnl if r["type"] == "expense" and not r["account"].startswith("5"))
    rate = float(c["cfg"]["income_tax_rate_pct"])
    prior = 0
    async for d in db.bir_forms.find({"company_id": cid, "form": "1702Q", "status": "filed", "period": {"$in": [f"{p['year']}-Q{i}" for i in range(1, q)]}}):
        prior += max(0, int((d.get("snapshot") or {}).get("values", {}).get("still_due") or 0))
    part2 = "Part II  Computation of income tax (year to date)"
    f = _header(c, 5, _period_fields(c)) + [
        fld(part2, 20, "revenue", "Sales / revenues / receipts / fees (year to date)", "money", income, "Income accounts in the books, intercompany left out"),
        fld(part2, 21, "cogs", "Less: cost of sales", "money", cogs),
        fld(part2, 22, "gross", "Gross income from operations", "money", lambda v: _v(v, "revenue") - _v(v, "cogs")),
        fld(part2, 23, "other_income", "Add: other taxable income", "money", 0),
        fld(part2, 24, "total_gross", "Total gross income", "money", lambda v: _v(v, "gross") + _v(v, "other_income")),
        fld(part2, 25, "deductions", "Less: deductions (operating expenses)", "money", opex),
        fld(part2, 26, "taxable", "Taxable income to date", "money", lambda v: max(0, _v(v, "total_gross") - _v(v, "deductions"))),
        fld(part2, 27, "rate", "Income tax rate (%)", "pct", rate, "PLACEHOLDER: 25% regular rate; 20% for qualifying small corporations"),
        fld(part2, 28, "rcit", "Income tax due (regular rate)", "money", lambda v: pct_of(_v(v, "taxable"), float(v.get("rate") or 0))),
        fld(part2, 29, "mcit", f"Minimum corporate income tax ({MCIT_RATE:g}% of gross income)", "money", lambda v: pct_of(max(0, _v(v, "total_gross")), MCIT_RATE),
            "PLACEHOLDER: applies from the fourth taxable year"),
        fld(part2, 30, "tax_due", "Income tax due (higher of the two)", "money", lambda v: max(_v(v, "rcit"), _v(v, "mcit"))),
        fld(part2, 31, "prior_paid", "Less: tax paid in the previous quarter(s)", "money", prior, "From the filed 1702Q returns of this year"),
        fld(part2, 32, "prior_cwt", "Less: creditable tax withheld in previous quarter(s)", "money", 0),
        fld(part2, 33, "cwt", "Less: creditable tax withheld this quarter (2307s received)", "money", 0, "Customers' 2307s are not tracked; enter by hand"),
        fld(part2, 34, "other_credits", "Less: other tax credits and payments", "money", 0),
        fld(part2, 35, "credits", "Total credits / payments", "money", lambda v: sum(_v(v, k) for k in ("prior_paid", "prior_cwt", "cwt", "other_credits"))),
        fld(part2, 36, "still_due", "Tax still due / (overpayment)", "money", lambda v: _v(v, "tax_due") - _v(v, "credits"))]
    f += _penalties(part2, 37, "still_due")
    gaps = []
    if q > 1 and not prior:
        gaps.append({"key": "prior_quarters", "message": "No filed 1702Q found for the earlier quarters of this year, so tax paid so far is 0. Enter it in item 31 if it was paid.", "where": "forms"})
    if rate == INCOME_TAX_RATE and c["cfg"]["placeholder"]:
        gaps.append({"key": "rate", "message": "The 25% income tax rate is a placeholder until the accountant confirms the company's rate.", "where": "settings"})
    return {"fields": f, "gaps": gaps, "schedules": [], "sources": [
        {"type": "pnl", "id": c["period"], "label": f"Profit and loss, {ytd_start} to {p['end']}", "link": "/finance/statements"}]}


BUILDERS = {"1601-C": build_1601c, "1604-C": build_1604c, "2316": build_2316, "0619-E": build_0619e, "1601-EQ": build_1601eq,
            "2307": build_2307, "2550Q": build_2550q, "1702Q": build_1702q}


# ---------- resolving, drafts and views ----------

def resolve(specs: list[dict], overrides: dict) -> tuple[list[dict], dict]:
    """Fill each item in order: an override wins over the computed value, and later totals use whichever value won."""
    vals: dict = {}
    out = []
    for s in specs:
        computed = s["calc"](vals) if callable(s["calc"]) else s["calc"]
        ov = overrides.get(s["key"], MISSING)
        value = computed if ov is MISSING else ov
        vals[s["key"]] = value
        out.append({"part": s["part"], "no": s["no"], "key": s["key"], "label": s["label"], "kind": s["kind"], "value": value, "computed": computed,
                    "overridden": ov is not MISSING and ov != computed, "note": s["note"]})
    return out, vals


def _check_override(spec: dict, val):
    k = spec["kind"]
    if k in ("money", "int"):
        if isinstance(val, bool) or not isinstance(val, int):
            raise HTTPException(422, f"Item {spec['no']} ({spec['label']}) takes a whole number" + (" of centavos" if k == "money" else ""))
        if abs(val) > 10 ** 15:
            raise HTTPException(422, f"Item {spec['no']} is too large")
    elif k == "pct":
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not 0 <= val <= 100:
            raise HTTPException(422, f"Item {spec['no']} takes a percentage from 0 to 100")
    else:
        if not isinstance(val, str) or len(val) > 250:
            raise HTTPException(422, f"Item {spec['no']} takes text up to 250 characters")


def _key(company_id: str, form: str, period: str, subject: str | None) -> dict:
    return {"company_id": company_id, "form": form, "period": period, "subject": subject or ""}


def _status(draft: dict | None) -> str:
    return draft["status"] if draft else "not_started"


async def build_view(user: dict, form: str, company_id: str, period: str, subject: str | None = None) -> dict:
    if form not in FORMS:
        raise HTTPException(404, f"Unknown form {form}")
    ensure_company(user, company_id)
    meta = FORMS[form]
    if meta["subject"] and not subject:
        raise HTTPException(422, f"{form} is one per {meta['subject']}; pass subject")
    if not meta["subject"]:
        subject = None
    p = period_info(meta["freq"], period)
    cfg = await load_settings(company_id)
    c = {"user": user, "company_id": company_id, "period": period, "freq": meta["freq"], "p": p, "cfg": cfg, "subject": subject, "subject_label": None}
    draft = await db.bir_forms.find_one(_key(company_id, form, period, subject))
    base = {"form": form, "title": meta["title"], "company_id": company_id, "period": period, "period_label": p["label"], "subject": subject or None,
            "due_date": due_date(form, period), "info": {k: meta[k] for k in ("what", "who", "deadline")}, "currency": cfg["currency"],
            "placeholder_layout": True, "details_placeholder": cfg["placeholder"]}
    if draft and draft["status"] == "filed" and draft.get("snapshot"):
        snap = draft["snapshot"]
        return {**base, **{k: snap[k] for k in ("parts", "schedules", "sources", "gaps", "subject_label")}, "draft_id": draft["_id"], "status": "filed",
                "filing": draft.get("filing"), "frozen": True, "overrides": draft.get("overrides") or {}}
    built = await BUILDERS[form](c)
    specs = built["fields"]
    overrides = (draft or {}).get("overrides") or {}
    by_key = {s["key"]: s for s in specs}
    items, _ = resolve(specs, {k: v for k, v in overrides.items() if k in by_key})
    parts: list[dict] = []
    for it in items:
        if not parts or parts[-1]["title"] != it["part"]:
            parts.append({"title": it["part"], "fields": []})
        parts[-1]["fields"].append(it)
    gaps = list(built["gaps"])
    if cfg["missing"]:
        _gap(gaps, "company_details", "Company details are missing: " + ", ".join(cfg["missing"]) + ".")
    if cfg["placeholder"]:
        _gap(gaps, "details_unconfirmed", "Company details are PLACEHOLDERS until an accountant confirms them.")
    return {**base, "parts": parts, "schedules": built["schedules"], "sources": built["sources"], "gaps": gaps,
            "subject_label": built.get("subject_label") or c["subject_label"], "draft_id": (draft or {}).get("_id"), "status": _status(draft),
            "filing": (draft or {}).get("filing"), "frozen": False, "overrides": overrides}


@router.get("/forms/{form}")
async def get_form(form: str, company_id: str, period: str, subject: str | None = None, user: dict = Depends(require("finance"))):
    """The form filled from the books and payroll now, with any saved overrides applied."""
    return await build_view(user, form, company_id, period, subject)


class DraftIn(BaseModel):
    company_id: str
    period: str
    subject: str | None = None
    overrides: dict | None = None


async def _save_overrides(user: dict, form: str, body: DraftIn, view: dict, draft: dict | None) -> dict:
    spec_keys = {f["key"]: f for part in view["parts"] for f in part["fields"]}
    merged = dict((draft or {}).get("overrides") or {})
    for k, v in (body.overrides or {}).items():
        if k not in spec_keys:
            raise HTTPException(422, f"{form} has no item '{k}'")
        if v is None:
            merged.pop(k, None)
            continue
        _check_override(spec_keys[k], v)
        merged[k] = v
    return merged


@router.post("/forms/{form}/draft")
async def save_draft(form: str, body: DraftIn, user: dict = Depends(require("finance", "edit"))):
    """Save the form as a draft (first time), or change overrides on it. An override of null clears that item."""
    view = await build_view(user, form, body.company_id, body.period, body.subject)
    key = _key(body.company_id, form, body.period, view["subject"])
    draft = await db.bir_forms.find_one(key)
    if draft and draft["status"] == "filed":
        raise HTTPException(409, "This form is filed. Reopen it to change it.")
    merged = await _save_overrides(user, form, body, view, draft)
    before = (draft or {}).get("overrides") or {}
    if draft:
        await db.bir_forms.update_one({"_id": draft["_id"], "status": "draft"}, {"$set": {"overrides": merged, "updated_at": now(), "updated_by": actor(user)}})
        did = draft["_id"]
    else:
        did = new_id("bir")
        await db.bir_forms.insert_one({"_id": did, **key, "status": "draft", "overrides": merged, "subject_label": view.get("subject_label"),
                                       "created_by": actor(user), "created_at": now(), "updated_at": now(), "updated_by": actor(user)})
    changed = {k: {"from": before.get(k), "to": merged.get(k)} for k in set(before) | set(merged) if before.get(k) != merged.get(k)}
    await audit.log(user, "bir.draft_saved" if not draft else "bir.overrides", "bir_form", did, before={"overrides": before}, after={"overrides": merged},
                    meta={"form": form, "period": body.period, "subject": view["subject"], "changed": changed}, company_id=body.company_id)
    return await build_view(user, form, body.company_id, body.period, view["subject"])


@router.post("/forms/{form}/recalculate")
async def recalculate(form: str, body: DraftIn, clear_overrides: bool = False, user: dict = Depends(require("finance", "edit"))):
    """Read the books and payroll again. Overrides stay unless clear_overrides is set. Nothing is stored for an unsaved form."""
    key = _key(body.company_id, form, body.period, body.subject if FORMS.get(form, {}).get("subject") else None)
    draft = await db.bir_forms.find_one(key)
    if draft and draft["status"] == "filed":
        raise HTTPException(409, "This form is filed. Reopen it to recalculate.")
    if draft and clear_overrides and draft.get("overrides"):
        await db.bir_forms.update_one({"_id": draft["_id"]}, {"$set": {"overrides": {}, "updated_at": now(), "updated_by": actor(user)}})
        await audit.log(user, "bir.overrides_cleared", "bir_form", draft["_id"], before={"overrides": draft["overrides"]}, after={"overrides": {}},
                        meta={"form": form, "period": body.period}, company_id=body.company_id)
    return await build_view(user, form, body.company_id, body.period, body.subject)


class FileIn(BaseModel):
    company_id: str
    period: str
    subject: str | None = None
    filed_on: date
    reference_no: str = Field(..., min_length=1, max_length=60)


@router.post("/forms/{form}/file")
async def mark_filed(form: str, body: FileIn, user: dict = Depends(require("finance", "approve"))):
    """Mark the form filed with BIR: stores the filing date and reference number and freezes the figures."""
    view = await build_view(user, form, body.company_id, body.period, body.subject)
    key = _key(body.company_id, form, body.period, view["subject"])
    draft = await db.bir_forms.find_one(key)
    if draft and draft["status"] == "filed":
        raise HTTPException(409, "This form is already filed")
    if body.filed_on > local_today():
        raise HTTPException(422, "The filing date can't be in the future")
    values = {f["key"]: f["value"] for part in view["parts"] for f in part["fields"]}
    snap = {k: view[k] for k in ("parts", "schedules", "sources", "gaps", "subject_label")}
    snap["values"] = values
    filing = {"filed_on": body.filed_on.isoformat(), "reference_no": body.reference_no.strip(), "by": actor(user), "at": now()}
    if draft:
        res = await db.bir_forms.update_one({"_id": draft["_id"], "status": "draft"}, {"$set": {"status": "filed", "filing": filing, "snapshot": snap, "updated_at": now()}})
        if not res.modified_count:
            raise HTTPException(409, "This form is already filed")
        did = draft["_id"]
    else:
        did = new_id("bir")
        await db.bir_forms.insert_one({"_id": did, **key, "status": "filed", "overrides": {}, "filing": filing, "snapshot": snap,
                                       "subject_label": view.get("subject_label"), "created_by": actor(user), "created_at": now(), "updated_at": now()})
    await audit.log(user, "bir.filed", "bir_form", did, after={"filing": {**filing, "by": None, "at": None}}, meta={"form": form, "period": body.period, "subject": view["subject"]},
                    company_id=body.company_id)
    return await build_view(user, form, body.company_id, body.period, view["subject"])


class ReopenIn(BaseModel):
    company_id: str
    period: str
    subject: str | None = None
    reason: str = Field(..., min_length=3, max_length=300)


@router.post("/forms/{form}/reopen")
async def reopen(form: str, body: ReopenIn, user: dict = Depends(require("finance", "approve"))):
    """Take a filed form back to draft (for example to file an amended return). The reason is kept in the audit trail."""
    ensure_company(user, body.company_id)
    key = _key(body.company_id, form, body.period, body.subject if FORMS.get(form, {}).get("subject") else None)
    draft = await db.bir_forms.find_one(key)
    if not draft or draft["status"] != "filed":
        raise HTTPException(409, "This form is not filed")
    await db.bir_forms.update_one({"_id": draft["_id"]}, {"$set": {"status": "draft", "updated_at": now()}, "$unset": {"snapshot": "", "filing": ""}})
    await audit.log(user, "bir.reopened", "bir_form", draft["_id"], before={"filing": {**draft.get("filing", {}), "by": None, "at": None}}, reason=body.reason,
                    meta={"form": form, "period": body.period}, company_id=body.company_id)
    return await build_view(user, form, body.company_id, body.period, body.subject)


# ---------- list of forms per year ----------

def _periods(form: str, year: int) -> list[str]:
    f = FORMS[form]["freq"]
    if f == ANNUAL:
        return [str(year)]
    if f == QUARTERLY:
        return [f"{year}-Q{q}" for q in range(1, 5 if form != "1702Q" else 4)]
    return [f"{year}-{m:02d}" for m in range(1, 13) if form != "0619-E" or m % 3]


@router.get("/catalog")
async def catalog(company_id: str, year: int = Query(default_factory=lambda: local_today().year, ge=2000, le=2100), user: dict = Depends(require("finance"))):
    """Every form for the year with its status (not started, draft, filed), due date and whether it is overdue."""
    ensure_company(user, company_id)
    await company(company_id)
    today = local_today().isoformat()
    drafts = [d async for d in db.bir_forms.find({"company_id": company_id, "period": {"$regex": f"^{year}"}},
                                                 {"form": 1, "period": 1, "subject": 1, "status": 1, "filing": 1})]
    out = []
    for form, meta in FORMS.items():
        for per in _periods(form, year):
            mine = [d for d in drafts if d["form"] == form and d["period"] == per]
            end = period_info(meta["freq"], per)["end"]
            due = due_date(form, per)
            if meta["subject"]:
                status = "filed" if mine and all(d["status"] == "filed" for d in mine) else ("draft" if mine else "not_started")
                n_filed = sum(d["status"] == "filed" for d in mine)
                row = {"drafts": len(mine), "filed": n_filed}
            else:
                d = mine[0] if mine else None
                status = _status(d)
                row = {"draft_id": d["_id"] if d else None, "filed_on": ((d or {}).get("filing") or {}).get("filed_on"),
                       "reference_no": ((d or {}).get("filing") or {}).get("reference_no")}
            out.append({"form": form, "title": meta["title"], "period": per, "period_label": period_info(meta["freq"], per)["label"], "freq": meta["freq"],
                        "per": meta["subject"], "due_date": due, "status": status, "ended": end < today, "overdue": status != "filed" and due < today, **row})
    order = list(FORMS)
    out.sort(key=lambda r: (r["due_date"], order.index(r["form"])))
    return {"year": year, "items": out, "forms": [{"form": k, "title": v["title"], **{x: v[x] for x in ("what", "who", "deadline")}} for k, v in FORMS.items()],
            "details_placeholder": (await load_settings(company_id))["placeholder"]}


@router.get("/subjects")
async def subjects(form: str, company_id: str, period: str, user: dict = Depends(require("finance"))):
    """People or payees a per-subject form (2316 per employee, 2307 per payee) can be made for, with each one's status."""
    ensure_company(user, company_id)
    meta = FORMS.get(form)
    if not meta or not meta["subject"]:
        raise HTTPException(422, "Only 2316 and 2307 are made per employee or payee")
    p = period_info(meta["freq"], period)
    if form == "2316":
        rows = await payroll_reports.year_rows(user, company_id, p["year"], True)
        people = [{"subject": r["employee_id"], "name": r["name"], "tin": r["tin"], "amount_minor": r["tax_withheld_minor"]} for r in rows]
    else:
        by: dict = {}
        for e in await _months_of_ewt(company_id, p["start"], p["end_x"]):
            x = by.setdefault(e["payee_key"], {"subject": e["payee_key"], "name": e["payee_name"], "tin": e.get("tin") or "", "amount_minor": 0})
            x["amount_minor"] += e["tax_withheld_minor"]
        people = sorted(by.values(), key=lambda r: r["name"])
    status = {d["subject"]: d["status"] async for d in db.bir_forms.find({"company_id": company_id, "form": form, "period": period})}
    return {"items": [{**x, "status": status.get(x["subject"], "not_started")} for x in people]}


# ---------- exports ----------

@router.get("/forms/{form}/export")
async def export_form(form: str, company_id: str, period: str, subject: str | None = None, format: str = Query("pdf", pattern="^(pdf|xlsx|csv)$"),
                      schedule: str | None = None, user: dict = Depends(require("finance", "export"))):
    """PDF on a BIR-style layout, Excel (the form plus one sheet per schedule) or CSV (the form's items, or one schedule)."""
    view = await build_view(user, form, company_id, period, subject)
    cfg = await load_settings(company_id)
    name = f"bir-{form}-{company_id}-{period}" + (f"-{_slug(view['subject_label'] or '')}" if view["subject"] else "")
    if format == "pdf":
        body, media = render_pdf(view, cfg), "application/pdf"
    elif format == "xlsx":
        body, media = render_xlsx(view), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        if schedule and schedule not in {s["key"] for s in view["schedules"]}:
            raise HTTPException(404, f"{form} has no schedule '{schedule}'")
        body, media = render_csv(view, schedule), "text/csv"
        name += f"-{schedule}" if schedule else ""
    await audit.log(user, "bir.exported", "bir_form", view.get("draft_id") or f"{form}:{period}", meta={"form": form, "period": period, "format": format,
                    "schedule": schedule, "status": view["status"]}, company_id=company_id)
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}.{format}"'})


@register_indexes
async def ensure_bir_indexes():
    await db.bir_forms.create_index([("company_id", 1), ("form", 1), ("period", 1), ("subject", 1)], unique=True)
    await db.bir_settings.create_index("company_id", unique=True)
    await db.bir_ewt.create_index([("company_id", 1), ("date", 1)])
