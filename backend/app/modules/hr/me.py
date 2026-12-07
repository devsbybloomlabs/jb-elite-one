"""HR-08 employee self-service (/api/hr/me/*). Every route needs only a signed-in user and is always scoped to that
user's own employee record: profile, attendance clock, leave, overtime, payslips, requests and their approvals."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.db import db
from app.core.auth import current_user
from app.modules.activity import service as activity
from app.modules.common import out
from app.modules.hr import admin as adm
from app.modules.hr import time as tm
from app.core.dates import local_today
from app.modules.hr.common import employee_out, leave_types, month_bounds, my_employee

router = APIRouter(prefix="/me")


@router.get("")
async def profile(user: dict = Depends(current_user)):
    emp = await my_employee(user)
    d = await employee_out(emp, user, full=False)
    mgr = emp.get("manager_id") and await db.employees.find_one({"_id": emp["manager_id"]}, {"name": 1, "position": 1})
    d["manager"] = {"name": mgr["name"], "position": mgr.get("position")} if mgr else None
    d["assets"] = [{"tag": a["tag"], "name": a["name"], "category": a.get("category"), "serial_no": a.get("serial_no")}
                   async for a in db.company_assets.find({"assigned_to.id": emp["_id"], "status": "assigned"})]
    d["certifications"] = [out(c) async for c in db.certifications.find({"employee_id": emp["_id"]}).sort("expires_on", 1)]
    d["skills"] = [{"skill": s["skill"], "level": s["level"]}
                   async for s in db.employee_skills.find({"employee_id": emp["_id"]}).sort("level", -1)]
    d.pop("pay", None)  # pay detail is on the payslips
    return d


@router.get("/attendance")
async def my_attendance(user: dict = Depends(current_user), month: str | None = None):
    emp = await my_employee(user)
    m = month or local_today().isoformat()[:7]
    start, end = month_bounds(m)
    items = [tm.att_out(a) async for a in db.attendance.find({"employee_id": emp["_id"], "date": {
        "$gte": start.isoformat(), "$lte": end.isoformat()}}).sort("date", -1)]
    today = tm.att_out(await db.attendance.find_one({"employee_id": emp["_id"], "date": local_today().isoformat()}))
    summary = (await tm.month_summary([emp["_id"]], start, end))[emp["_id"]]
    return {"month": m, "today": today, "date": local_today().isoformat(), "items": items, "summary": summary}


class ClockIn(BaseModel):
    action: str
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0, le=100_000)
    via: str = "web"


@router.post("/clock")
async def my_clock(body: ClockIn, user: dict = Depends(current_user)):
    emp = await my_employee(user)
    att = await tm.clock(emp, body.action)
    geo = activity.geo_of(body.lat, body.lng, body.accuracy_m)
    if geo:  # Home shows where the clock-in happened, with its accuracy (Squadzip-style)
        await db.attendance.update_one({"_id": att["_id"]}, {"$set": {f"clock_{body.action}_geo": geo,
                                                                       "clock_geo": geo}})
        att = await db.attendance.find_one({"_id": att["_id"]})
    await activity.post("clock", user=user, module="hr", company_id=emp.get("company_id"),
                        title="Clocked in" if body.action == "in" else "Clocked out", geo=geo,
                        tags=[activity.activity_tag("Attendance")], via=body.via,
                        key=f"clock:{att['_id']}:{body.action}")
    return tm.att_out(att)


@router.get("/leave")
async def my_leave(user: dict = Depends(current_user)):
    emp = await my_employee(user)
    return {"balances": await tm.leave_balances(emp),
            "types": [{"type": k, **v} for k, v in (await leave_types(emp.get("country", "PH"))).items()],
            "items": [out(r) async for r in db.leave_requests.find({"employee_id": emp["_id"]}).sort("start", -1)]}


@router.post("/leave")
async def file_my_leave(body: tm.LeaveIn, user: dict = Depends(current_user)):
    return await tm.file_leave(await my_employee(user), user, body)


@router.post("/leave/{rid}/cancel")
async def cancel_my_leave(rid: str, user: dict = Depends(current_user)):
    return await tm.cancel_request("leave_requests", rid, (await my_employee(user))["_id"], user)


@router.get("/overtime")
async def my_overtime(user: dict = Depends(current_user)):
    emp = await my_employee(user)
    return {"items": [out(r) async for r in db.overtime_requests.find({"employee_id": emp["_id"]}).sort("date", -1)]}


@router.post("/overtime")
async def file_my_overtime(body: tm.OvertimeIn, user: dict = Depends(current_user)):
    return await tm.file_overtime(await my_employee(user), user, body)


@router.post("/overtime/{rid}/cancel")
async def cancel_my_overtime(rid: str, user: dict = Depends(current_user)):
    return await tm.cancel_request("overtime_requests", rid, (await my_employee(user))["_id"], user)


VISIBLE = ["approved", "paid"]


@router.get("/payslips")
async def my_payslips(user: dict = Depends(current_user)):
    emp = await my_employee(user)
    return {"items": [out(s) async for s in db.payslips.find({"employee_id": emp["_id"], "status": {"$in": VISIBLE}},
                                                             {"lines": 0}).sort([("period", -1), ("cycle", -1)])]}


@router.get("/payslips/{slip_id}")
async def my_payslip(slip_id: str, user: dict = Depends(current_user)):
    emp = await my_employee(user)
    s = await db.payslips.find_one({"_id": slip_id, "employee_id": emp["_id"], "status": {"$in": VISIBLE}})
    if not s:
        raise HTTPException(404, "Payslip not found")
    return out(s)


async def _approval_state(aid: str | None) -> dict | None:
    if not aid:
        return None
    a = await db.approvals.find_one({"_id": aid}, {"status": 1, "steps": 1, "current": 1})
    if not a:
        return None
    waiting = a["steps"][a["current"]]["role"] if a["status"] == "pending" and a["steps"] else None
    return {"id": aid, "status": a["status"], "waiting_on": waiting, "link": f"/approvals/{aid}"}


@router.get("/requests")
async def my_requests(user: dict = Depends(current_user)):
    """Everything this person filed in HR, newest first, with where each approval stands."""
    emp = await my_employee(user)
    items = []
    async for r in db.leave_requests.find({"employee_id": emp["_id"]}):
        items.append({"id": r["_id"], "kind": "leave", "number": r.get("number"), "status": r["status"],
                      "title": f"{r.get('type_label', r['type'])}: {r['start']} to {r['end']} ({r['days']} d)",
                      "created_at": r["created_at"], "approval": await _approval_state(r.get("approval_id"))})
    async for r in db.overtime_requests.find({"employee_id": emp["_id"]}):
        items.append({"id": r["_id"], "kind": "overtime", "number": r.get("number"), "status": r["status"],
                      "title": f"Overtime {r['hours']:g} h on {r['date']}", "created_at": r["created_at"],
                      "approval": await _approval_state(r.get("approval_id"))})
    async for r in db.admin_requests.find({"employee_id": emp["_id"]}):
        items.append({"id": r["_id"], "kind": "admin_request", "number": r.get("number"), "status": r["status"],
                      "title": f"{r['type_label']}: {r['details'][:80]}", "created_at": r["created_at"],
                      "approval": await _approval_state(r.get("approval_id"))})
    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {"items": items, "types": await adm.request_types()}


@router.post("/requests")
async def file_my_request(body: adm.AdminRequestIn, user: dict = Depends(current_user)):
    return await adm.file_admin_request(await my_employee(user), user, body)


@router.post("/requests/{rid}/cancel")
async def cancel_my_request(rid: str, user: dict = Depends(current_user)):
    return await tm.cancel_request("admin_requests", rid, (await my_employee(user))["_id"], user)
