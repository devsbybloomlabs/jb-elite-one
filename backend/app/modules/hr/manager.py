"""P26E People Hub in Manager.io's shape: payslip list (earnings, deductions, contributions as Manager shows them),
payslip items with default accounts and totals, employee balances and payroll reports. Read models over the payroll
engine (`payroll.py` writes the payslips, approvals and journals stay there); the items collection only labels and maps
the line codes the engine already produces. Money is integer minor units."""

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import ensure_company, out, search

router = APIRouter()
KINDS = ("earnings", "deduction", "contribution")
LINE_KIND = {"earning": "earnings", "deduction": "deduction", "employer": "contribution"}
LIVE = {"$in": ["computed", "pending_approval", "approved", "paid"]}  # a cancelled or rejected run is not payroll

# PH statutory set (PLACEHOLDER accounts follow finance/hooks.py: the posting stays there). `match` is the payslip line
# codes the item covers; a trailing * matches a prefix.
SEED = [
    ("earnings", "Basic pay", ["basic"], "6100"),
    ("earnings", "Absences", ["absences"], "6100"),
    ("earnings", "Leave without pay", ["unpaid_leave"], "6100"),
    ("earnings", "Tardiness", ["tardiness"], "6100"),
    ("earnings", "Overtime", ["ot_*"], "6100"),
    ("earnings", "Allowances", ["alw_*"], "6100"),
    ("earnings", "Commission", ["commission"], "2340"),
    ("earnings", "Reimbursement", ["reimbursement"], "2330"),
    ("earnings", "Adjustment", ["adjustment"], "6100"),
    ("deduction", "SSS (employee share)", ["ee_sss"], "2310"),
    ("deduction", "PhilHealth (employee share)", ["ee_philhealth"], "2310"),
    ("deduction", "Pag-IBIG (employee share)", ["ee_pagibig"], "2310"),
    ("deduction", "Withholding tax", ["withholding"], "2320"),
    ("deduction", "Cash advance deduction", ["advance"], "1250"),
    ("deduction", "Other deductions", ["ded_*"], "2200"),
    ("contribution", "SSS (employer share)", ["er_sss"], "6110"),
    ("contribution", "PhilHealth (employer share)", ["er_philhealth"], "6110"),
    ("contribution", "Pag-IBIG (employer share)", ["er_pagibig"], "6110"),
    # other countries' schemes (CPF, SSO) land in the catch-alls, which come last so the named items win
    ("deduction", "Other employee contributions", ["ee_*"], "2310"),
    ("contribution", "Other employer contributions", ["er_*"], "6110"),
]


async def ensure_items():
    """Seed the statutory set; HR can edit or switch off items, and items added in later releases appear on the next read."""
    have = {(i["kind"], i["name"]) async for i in db.payslip_items.find({"system": True}, {"kind": 1, "name": 1})}
    docs = [{"_id": new_id("pit"), "kind": k, "name": n, "match": m, "account": a, "default_amount_minor": 0,
             "system": True, "active": True, "created_at": now()} for k, n, m, a in SEED if (k, n) not in have]
    if docs:
        await db.payslip_items.insert_many(docs)


def _matches(item: dict, code: str) -> bool:
    return any(code == m or (m.endswith("*") and code.startswith(m[:-1])) for m in item.get("match") or [])


def _resolver(items: list[dict]):
    def find(code: str, line_type: str):
        kind = LINE_KIND.get(line_type, "earnings")
        for it in items:
            if it["kind"] == kind and _matches(it, code):
                return it
        return None
    return find


def _payslip_filter(user: dict, company_id=None, period_from=None, period_to=None, employee_id=None) -> dict:
    f = {**scope_filter(user), "status": LIVE}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if period_from or period_to:
        f["period"] = {**({"$gte": period_from} if period_from else {}), **({"$lte": period_to} if period_to else {})}
    if employee_id:
        f["employee_id"] = employee_id
    return f


def _slip_ref(s: dict) -> str:
    """FLOW3-17: a payslip's own number: its run number plus the employee number (the run number alone is shared by the run)."""
    emp = (s.get("employee") or {}).get("employee_no")
    return f"{s.get('run_number')}-{emp}" if emp else str(s.get("run_number"))


def manager_totals(s: dict) -> dict:
    """Manager's four columns from the engine's payslip: gross = every earning line (commissions and reimbursements
    included), deduction = every deduction line, contribution = the employer's share, net = gross - deduction."""
    lines = s.get("lines") or []
    gross = sum(ln["amount_minor"] for ln in lines if ln["type"] == "earning")
    ded = sum(ln["amount_minor"] for ln in lines if ln["type"] == "deduction")
    con = sum(ln["amount_minor"] for ln in lines if ln["type"] == "employer")
    return {"gross_minor": gross, "deduction_minor": ded, "contribution_minor": con, "net_minor": s.get("net_minor", gross - ded)}


@router.get("/manager/payslips")
async def payslip_list(user: dict = Depends(require("hr")), company_id: str | None = None, period_from: str | None = None,
                       period_to: str | None = None, employee_id: str | None = None, q: str | None = None,
                       skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500)):
    f = {**_payslip_filter(user, company_id, period_from, period_to, employee_id),
         **search(q, "run_number", "employee.name", "employee.employee_no", "department")}
    total = await db.payslips.count_documents(f)
    items = []
    async for s in db.payslips.find(f).sort([("pay_date", -1), ("employee.name", 1)]).skip(skip).limit(limit):
        items.append({"id": s["_id"], "date": s.get("pay_date"), "period": s.get("period"), "reference": _slip_ref(s),
                      "run_id": s.get("run_id"), "employee": s.get("employee"), "employee_id": s.get("employee_id"),
                      "company_id": s.get("company_id"), "currency": s.get("currency"), "status": s.get("status"),
                      "description": f"{s.get('period')} cycle {s.get('cycle')}", **manager_totals(s)})
    return {"items": items, "total": total}


@router.get("/manager/payslips/{slip_id}")
async def payslip_form(slip_id: str, user: dict = Depends(require("hr"))):
    """The payslip as Manager's form shows it: the three line groups, each line pointing at its payslip item."""
    s = await db.payslips.find_one({"_id": slip_id, **scope_filter(user)})
    if not s:
        raise HTTPException(404, "Payslip not found")
    await ensure_items()
    items = [i async for i in db.payslip_items.find({})]
    find = _resolver(items)
    groups = {k: [] for k in KINDS}
    for ln in s.get("lines") or []:
        it = find(ln["code"], ln["type"])
        groups[LINE_KIND.get(ln["type"], "earnings")].append({
            "code": ln["code"], "label": ln["label"], "amount_minor": ln["amount_minor"],
            "item_id": it and it["_id"], "item": it and it["name"], "account": it and it["account"]})
    return {"id": s["_id"], "date": s.get("pay_date"), "period": s.get("period"), "start": s.get("start"), "end": s.get("end"),
            "reference": _slip_ref(s), "run_number": s.get("run_number"), "run_id": s.get("run_id"), "employee": s.get("employee"),
            "employee_id": s.get("employee_id"), "department": s.get("department"), "company_id": s.get("company_id"),
            "currency": s.get("currency"), "status": s.get("status"), "lines": groups, **manager_totals(s)}


class ItemIn(BaseModel):
    kind: str = Field(..., pattern="^(earnings|deduction|contribution)$")
    name: str = Field(..., min_length=2, max_length=80)
    account: str | None = Field(None, max_length=12)
    default_amount_minor: int = Field(0, ge=0, le=10**12)
    match: list[str] = Field(default_factory=list, max_length=20)


class ItemPatch(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=80)
    account: str | None = Field(None, max_length=12)
    default_amount_minor: int | None = Field(None, ge=0, le=10**12)
    active: bool | None = None
    match: list[str] | None = Field(None, max_length=20)  # FLOW3-3: the payslip line codes the item covers


async def _totals_by_code(f: dict) -> dict:
    rows = db.payslips.aggregate([
        {"$match": f}, {"$unwind": "$lines"},
        {"$group": {"_id": {"code": "$lines.code", "type": "$lines.type"}, "amount": {"$sum": "$lines.amount_minor"},
                    "slips": {"$sum": 1}, "emps": {"$addToSet": "$employee_id"}}}])
    return [r async for r in rows]


@router.get("/manager/line-codes")
async def line_codes(user: dict = Depends(require("hr")), kind: str | None = Query(None, pattern="^(earnings|deduction|contribution)$")):
    """FLOW3-3: the payslip line codes that exist (from payslips in scope), so an item can be mapped to them from a picker."""
    rows = db.payslips.aggregate([
        {"$match": _payslip_filter(user)}, {"$unwind": "$lines"},
        {"$group": {"_id": {"code": "$lines.code", "type": "$lines.type"}, "label": {"$first": "$lines.label"}}},
        {"$limit": 500}])
    out_ = []
    async for r in rows:
        k = LINE_KIND.get(r["_id"]["type"], "earnings")
        if not kind or k == kind:
            out_.append({"code": r["_id"]["code"], "label": r["label"], "kind": k})
    return {"items": sorted(out_, key=lambda x: x["code"])}


@router.get("/manager/items")
async def list_items(user: dict = Depends(require("hr")), kind: str | None = Query(None, pattern="^(earnings|deduction|contribution)$"),
                     company_id: str | None = None):
    await ensure_items()
    items = [i async for i in db.payslip_items.find({}).sort("created_at", 1)]
    find = _resolver(items)
    agg = {i["_id"]: {"amount_minor": 0, "payslips": 0, "employees": set()} for i in items}
    other = {k: {"amount_minor": 0, "payslips": 0, "employees": set()} for k in KINDS}
    for r in await _totals_by_code(_payslip_filter(user, company_id)):
        it = find(r["_id"]["code"], r["_id"]["type"])
        tgt = agg[it["_id"]] if it else other[LINE_KIND.get(r["_id"]["type"], "earnings")]
        tgt["amount_minor"] += r["amount"]
        tgt["payslips"] += r["slips"]
        tgt["employees"].update(r["emps"])
    rows = []
    for i in items:
        if kind and i["kind"] != kind:
            continue
        a = agg[i["_id"]]
        rows.append(out(i) | {"amount_minor": a["amount_minor"], "payslips": a["payslips"], "employees": len(a["employees"])})
    for k, a in other.items():
        if (not kind or k == kind) and a["payslips"]:
            rows.append({"id": f"other-{k}", "kind": k, "name": "Unmapped lines", "account": None, "system": True, "active": True,
                         "amount_minor": a["amount_minor"], "payslips": a["payslips"], "employees": len(a["employees"])})
    return {"items": rows, "total_minor": sum(r["amount_minor"] for r in rows)}


@router.post("/manager/items")
async def add_item(body: ItemIn, user: dict = Depends(require("hr", "edit"))):
    await ensure_items()
    if await db.payslip_items.find_one({"kind": body.kind, "name": {"$regex": f"^{re.escape(body.name.strip())}$", "$options": "i"}}):
        raise HTTPException(409, "There is already an item with that name")
    doc = {"_id": new_id("pit"), "kind": body.kind, "name": body.name.strip(), "match": body.match, "account": body.account,
           "default_amount_minor": body.default_amount_minor, "system": False, "active": True, "created_at": now()}
    await db.payslip_items.insert_one(doc)
    await audit.log(user, "payslip_item.created", "payslip_item", doc["_id"], after={"name": doc["name"], "kind": doc["kind"]})
    return out(doc)


@router.patch("/manager/items/{item_id}")
async def edit_item(item_id: str, body: ItemPatch, user: dict = Depends(require("hr", "edit"))):
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "name" in upd:
        upd["name"] = upd["name"].strip()
    if "match" in upd:
        upd["match"] = [m.strip() for m in upd["match"] if m.strip()]
    if not upd:
        raise HTTPException(422, "Nothing to change")
    doc = await db.payslip_items.find_one_and_update({"_id": item_id}, {"$set": upd | {"updated_at": now()}}, return_document=True)
    if not doc:
        raise HTTPException(404, "Item not found")
    await audit.log(user, "payslip_item.updated", "payslip_item", item_id, after=upd)
    return out(doc)


@router.delete("/manager/items/{item_id}")
async def delete_item(item_id: str, user: dict = Depends(require("hr", "edit"))):
    it = await db.payslip_items.find_one({"_id": item_id})
    if not it:
        raise HTTPException(404, "Item not found")
    if it.get("system"):
        raise HTTPException(409, "Statutory items can be switched off but not deleted")
    await db.payslip_items.delete_one({"_id": item_id})
    await audit.log(user, "payslip_item.deleted", "payslip_item", item_id)
    return {"ok": True}


@router.get("/manager/employee-balances")
async def employee_balances(user: dict = Depends(require("hr")), company_id: str | None = None):
    """Manager's Employees Balance: net pay on approved payslips not yet paid (owed to the employee)."""
    f = {**scope_filter(user), "status": "approved"}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    rows = db.payslips.aggregate([{"$match": f}, {"$group": {"_id": "$employee_id", "balance": {"$sum": "$net_minor"}}}])
    return {"items": {r["_id"]: r["balance"] async for r in rows}}


@router.get("/manager/reports/{kind}")
async def payroll_report(kind: str, user: dict = Depends(require("hr")), company_id: str | None = None,
                         period_from: str | None = None, period_to: str | None = None, employee_id: str | None = None):
    """summary-employee / summary-period: Payslip Summary; items: payslip totals by item (earnings, deductions,
    contributions with the account each posts to)."""
    if kind not in ("summary-employee", "summary-period", "items"):
        raise HTTPException(404, "Unknown report")
    f = _payslip_filter(user, company_id, period_from, period_to, employee_id)
    if kind == "items":
        res = await list_items(user, None, company_id)
        return {"kind": kind, "rows": [r for r in res["items"] if r["payslips"]], "total_minor": res["total_minor"]}
    key = "employee" if kind == "summary-employee" else "period"
    groups: dict = {}
    async for s in db.payslips.find(f, {"lines": 1, "net_minor": 1, "employee": 1, "period": 1, "employee_id": 1, "department": 1}):
        gk = s["employee_id"] if key == "employee" else s["period"]
        g = groups.setdefault(gk, {"key": gk, "label": (s.get("employee") or {}).get("name") if key == "employee" else s["period"],
                                   "department": s.get("department") if key == "employee" else None, "payslips": 0,
                                   "gross_minor": 0, "deduction_minor": 0, "contribution_minor": 0, "net_minor": 0})
        t = manager_totals(s)
        g["payslips"] += 1
        for k2 in ("gross_minor", "deduction_minor", "contribution_minor", "net_minor"):
            g[k2] += t[k2]
    rows = sorted(groups.values(), key=lambda g: (g["label"] or "") if key == "employee" else g["key"], reverse=key == "period")
    totals = {k2: sum(r[k2] for r in rows) for k2 in ("payslips", "gross_minor", "deduction_minor", "contribution_minor", "net_minor")}
    return {"kind": kind, "rows": rows, "totals": totals}


@router.get("/manager/counts")
async def counts(user: dict = Depends(require("hr"))):
    """Record counts for the People Hub side list, keyed like Treasury's /accounting/tabs."""
    await ensure_items()
    n = {"employees": await db.employees.count_documents({**scope_filter(user), "status": "active"}),
         "payslips": await db.payslips.count_documents({**scope_filter(user), "status": LIVE})}
    for k in KINDS:
        n[k] = await db.payslip_items.count_documents({"kind": k, "active": True})
    return {"items": {k: {"count": v} for k, v in n.items()}}
