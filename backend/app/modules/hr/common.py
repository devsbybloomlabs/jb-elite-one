"""Shared HR helpers: employee lookups, sensitive-field encryption and masking, dates and working days."""

import calendar
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from app.core import config
from app.core.db import db
from app.core.rbac import scope_filter
from app.core.security import decrypt, encrypt
from app.modules.common import out
from app.modules.hr.rules import DEFAULT_ATTENDANCE, DEFAULT_LEAVE_POLICY, DEFAULT_PAYROLL_CONFIG
from app.rules import get

TZ = ZoneInfo(config.TIMEZONE)
SENSITIVE = ("gov_ids", "bank")
PLAIN_KEYS = {"bank_name"}  # stored encrypted with the rest, but not secret enough to mask  # stored encrypted as <field>_enc {key: ciphertext}
COUNTRY_OF = {"JBE-PH": "PH", "JBE-TH": "TH", "JBE-SG": "SG", "JBE-US": "US"}
CURRENCY_OF = {"JBE-PH": "PHP", "JBE-TH": "THB", "JBE-SG": "SGD", "JBE-US": "USD"}


def local_today() -> date:
    return datetime.now(TZ).date()


def local_now() -> datetime:
    return datetime.now(TZ)


def parse_day(s: str, name: str = "date") -> date:
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        raise HTTPException(400, f"{name} must be YYYY-MM-DD")


def month_bounds(month: str) -> tuple[date, date]:
    try:
        y, m = (int(x) for x in month.split("-"))
        return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    except (ValueError, AttributeError):
        raise HTTPException(400, "month must be YYYY-MM")


def days_between(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


async def attendance_policy() -> dict:
    return await get("attendance_policy", DEFAULT_ATTENDANCE)


async def working_days(start: date, end: date) -> list[date]:
    wd = (await attendance_policy()).get("work_days", [0, 1, 2, 3, 4])
    return [d for d in days_between(start, end) if d.weekday() in wd]


async def leave_types(country: str) -> dict:
    pol = await get("leave_policy", DEFAULT_LEAVE_POLICY)
    return pol.get(country) or pol.get("PH") or {}


async def payroll_cfg(company_id: str) -> dict:
    cfgs = await get("payroll_config", DEFAULT_PAYROLL_CONFIG)
    cfg = cfgs.get(company_id)
    if not cfg:
        raise HTTPException(400, f"No payroll settings for {company_id} yet. A super admin adds them under Rules, Payroll configuration.")
    return cfg


async def company_currency(company_id: str) -> str:
    c = await db.companies.find_one({"_id": company_id}, {"currency": 1})
    return (c or {}).get("currency") or CURRENCY_OF.get(company_id, "PHP")


# ---------- sensitive fields ----------

def encrypt_fields(values: dict | None) -> dict:
    return {k: encrypt(str(v)) for k, v in (values or {}).items() if v not in (None, "")}


def _mask(v: str) -> str:
    return f"•••• {v[-4:]}" if len(v) > 4 else "••••"


def reveal(enc: dict | None, show: bool) -> dict:
    res = {}
    for k, v in (enc or {}).items():
        try:
            plain = decrypt(v)
        except Exception:  # key rotated: show that it is set without the value
            plain = "????"
        res[k] = plain if show or k in PLAIN_KEYS else _mask(plain)
    return res


# Least privilege (placeholder until the client confirms): only HR sees government IDs in full; finance managers also
# see bank details because they release salaries. Everyone else, including other hr:edit holders, gets masked values.
GOV_ID_ROLES = {"hr_officer", "super_admin"}
BANK_ROLES = GOV_ID_ROLES | {"finance_manager"}


def sensitive_access(user: dict | None) -> dict:
    roles = set((user or {}).get("role_ids") or [])
    return {"gov_ids": bool(roles & GOV_ID_ROLES), "bank": bool(roles & BANK_ROLES)}


async def employee_out(emp: dict, user: dict | None, *, full: bool | None = None) -> dict:
    """Employee for the API. Government IDs are shown in full only to HR, bank details to HR and finance managers;
    `full=False` masks both for everyone (lists, self-service)."""
    acc = sensitive_access(user) if full is None else {"gov_ids": full, "bank": full}
    d = out({k: v for k, v in emp.items() if not k.endswith("_enc")})
    for f in SENSITIVE:
        d[f] = reveal(emp.get(f"{f}_enc"), acc[f])
    d["sensitive_visible"] = acc["gov_ids"] and acc["bank"]
    d["bank_visible"] = acc["bank"]
    return d


async def get_employee(eid: str, user: dict) -> dict:
    emp = await db.employees.find_one({"_id": eid, **scope_filter(user)})
    if not emp:
        raise HTTPException(404, "Employee not found")
    return emp


async def my_employee(user: dict) -> dict:
    emp = await db.employees.find_one({"user_id": user["_id"]})
    if not emp:
        raise HTTPException(404, "There is no employee record linked to your account yet. Ask HR to link it.")
    return emp


def emp_ref(emp: dict) -> dict:
    return {"id": emp["_id"], "name": emp.get("name"), "employee_no": emp.get("employee_no")}
