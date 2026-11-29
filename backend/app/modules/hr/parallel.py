"""INT-06 parallel run: the current payroll tool's register for a period (CSV upload or adapter pull) compared with
the platform's payslips, employee by employee. Differences above the `parallel_run` tolerance are flagged."""

import csv
import io
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.integrations.payroll_tools import get_tool
from app.modules.common import ensure_company, out
from app.modules.hr.common import company_currency
from app.modules.hr.rules import DEFAULT_PARALLEL_RUN
from app.rules import get

router = APIRouter()


def _minor(v: str | None, field: str, row: int) -> int:
    try:
        return int((Decimal(str(v or "0").replace(",", "").strip() or "0") * 100).quantize(Decimal(1)))
    except InvalidOperation:
        raise ValueError(f"row {row}: {field} {v!r} is not a number")


async def _store(company_id: str, period: str, source: str, rows: list[dict], user: dict, filename: str | None = None):
    doc = {"_id": new_id("lpr"), "company_id": company_id, "period": period, "source": source, "file": filename,
           "currency": await company_currency(company_id), "lines": rows, "imported_at": now(),
           "imported_by": {"id": user["_id"], "name": user.get("name")}}
    await db.legacy_payroll.delete_many({"company_id": company_id, "period": period})  # latest register wins
    await db.legacy_payroll.insert_one(doc)
    await audit.log(user, "payroll.legacy_imported", "legacy_payroll", doc["_id"],
                    meta={"rows": len(rows), "source": source, "period": period}, company_id=company_id)
    return doc


@router.post("/parallel/import")
async def import_register(company_id: str = Form(...), period: str = Form(..., pattern=r"^\d{4}-\d{2}$"),
                          file: UploadFile = File(...), user: dict = Depends(require("hr", "edit"))):
    """CSV export of the current payroll register: employee_no, name, gross, deductions, net (major units)."""
    ensure_company(user, company_id)
    text = (await file.read()).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    need = {"employee_no", "net"}
    if not reader.fieldnames or not need.issubset({f.strip() for f in reader.fieldnames}):
        raise HTTPException(400, "The CSV needs at least the columns employee_no and net (gross, deductions, name optional)")
    rows = []
    try:
        for n, r in enumerate(reader, start=2):
            r = {k.strip(): v for k, v in r.items() if k}
            if not (r.get("employee_no") or "").strip():
                continue
            rows.append({"employee_no": r["employee_no"].strip(), "name": (r.get("name") or "").strip(),
                         "gross_minor": _minor(r.get("gross"), "gross", n),
                         "deductions_minor": _minor(r.get("deductions"), "deductions", n),
                         "net_minor": _minor(r.get("net"), "net", n)})
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not rows:
        raise HTTPException(400, "No register rows found")
    doc = await _store(company_id, period, "csv", rows, user, file.filename)
    return {"id": doc["_id"], "rows": len(rows)}


class PullIn(BaseModel):
    company_id: str
    period: str = Field(pattern=r"^\d{4}-\d{2}$")


@router.post("/parallel/pull")
async def pull_register(body: PullIn, user: dict = Depends(require("hr", "edit"))):
    ensure_company(user, body.company_id)
    cfg = await get("parallel_run", DEFAULT_PARALLEL_RUN)
    tool = get_tool(cfg.get("tool", "mock"))
    rows = await tool.fetch_register(body.company_id, body.period)
    if not rows:
        raise HTTPException(409, f"The {tool.name} payroll tool has no register for {body.period}")
    doc = await _store(body.company_id, body.period, tool.name, rows, user)
    return {"id": doc["_id"], "rows": len(rows)}


@router.get("/parallel/compare")
async def compare(company_id: str, period: str, user: dict = Depends(require("hr"))):
    ensure_company(user, company_id)
    tol = int((await get("parallel_run", DEFAULT_PARALLEL_RUN)).get("tolerance_minor", 100))
    legacy = await db.legacy_payroll.find_one({"company_id": company_id, "period": period, **scope_filter(user)})
    platform: dict = {}
    async for s in db.payslips.find({"company_id": company_id, "period": period,
                                     "status": {"$in": ["computed", "approved", "paid"]}}):
        no = s["employee"].get("employee_no")
        p = platform.setdefault(no, {"name": s["employee"]["name"], "gross_minor": 0, "net_minor": 0})
        p["gross_minor"] += s["gross_minor"] + s["commission_minor"] + s["reimbursement_minor"]
        p["net_minor"] += s["net_minor"]
    lrows = {r["employee_no"]: r for r in (legacy or {}).get("lines", [])}
    items = []
    for no in sorted(set(lrows) | set(platform), key=lambda x: x or ""):
        lr, pr = lrows.get(no), platform.get(no)
        diff = (pr["net_minor"] if pr else 0) - (lr["net_minor"] if lr else 0)
        status = ("missing_in_platform" if not pr else "missing_in_legacy" if not lr
                  else "difference" if abs(diff) > tol else "match")
        items.append({"employee_no": no, "name": (pr or {}).get("name") or (lr or {}).get("name"),
                      "legacy_net_minor": lr["net_minor"] if lr else None,
                      "platform_net_minor": pr["net_minor"] if pr else None,
                      "legacy_gross_minor": lr.get("gross_minor") if lr else None,
                      "platform_gross_minor": pr["gross_minor"] if pr else None,
                      "diff_minor": diff, "status": status, "flagged": status != "match"})
    flagged = sum(1 for i in items if i["flagged"])
    return {"company_id": company_id, "period": period, "currency": await company_currency(company_id),
            "tolerance_minor": tol, "legacy": out({k: v for k, v in legacy.items() if k != "lines"}) if legacy else None,
            "items": items, "summary": {"employees": len(items), "flagged": flagged, "matched": len(items) - flagged,
                                        "legacy_net_minor": sum(r["net_minor"] for r in lrows.values()),
                                        "platform_net_minor": sum(p["net_minor"] for p in platform.values())}}
