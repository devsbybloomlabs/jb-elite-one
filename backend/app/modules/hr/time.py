"""HR-02 attendance, leave and overtime.

Contract (KPI reads it): `attendance` holds one record per employee per date {company_id, employee_id, user_id, date,
time_in, time_out, hours, late_minutes, status: present|late|absent|leave|holiday|rest_day, source}. Leave and
overtime go through approvals (doc types "leave" / "overtime", the employee's department head signs). Approved leave
writes attendance status "leave" for each working day it covers."""

import csv
import io
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field

from app.core import approvals, audit, files, jobs, seq
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.auth import current_user
from app.core.rbac import can, require, scope_filter
from app.modules.common import ensure_company, out
from app.core.dates import day_label, local_now, local_today, TZ
from app.modules.hr.common import attendance_policy, get_employee, leave_types, month_bounds, parse_day, working_days

router = APIRouter()
STATUSES = ("present", "late", "absent", "leave", "holiday", "rest_day")

register(Dataset("attendance", "Attendance", "attendance", "hr",
                 [("date", "Date"), ("employee_no", "Employee number"), ("employee_name", "Employee"),
                  ("company_id", "Company"), ("status", "Status"), ("time_in", "Time in"), ("time_out", "Time out"),
                  ("hours", "Hours"), ("late_minutes", "Late (min)"), ("source", "Source")],
                 scoped=True, sort=[("date", -1), ("employee_no", 1)]))
register(Dataset("leave_requests", "Leave requests", "leave_requests", "hr",
                 [("number", "Request"), ("employee_name", "Employee"), ("company_id", "Company"), ("type", "Type"),
                  ("start", "From"), ("end", "To"), ("days", "Days"), ("status", "Status")],
                 scoped=True, sort=[("start", -1)]))
register(Dataset("overtime_requests", "Overtime requests", "overtime_requests", "hr",
                 [("number", "Request"), ("employee_name", "Employee"), ("company_id", "Company"), ("date", "Date"),
                  ("hours", "Hours"), ("kind", "Kind"), ("status", "Status")], scoped=True, sort=[("date", -1)]))


# ---------- attendance ----------

def _late(policy: dict, d: date, t_in: datetime | None) -> int:
    if not t_in:
        return 0
    hh, mm = (int(x) for x in policy.get("shift_start", "08:30").split(":"))
    start = datetime.combine(d, time(hh, mm), TZ)
    mins = int((t_in.astimezone(TZ) - start).total_seconds() // 60)
    return mins if mins > int(policy.get("grace_minutes", 0)) else 0


def _hours(t_in, t_out) -> float:
    if not (t_in and t_out):
        return 0.0
    return round(max((t_out - t_in).total_seconds(), 0) / 3600, 2)


async def upsert_attendance(emp: dict, d: date, *, time_in: datetime | None = None, time_out: datetime | None = None,
                            status: str | None = None, source: str, keep_times: bool = False) -> dict:
    """Write the one record for (employee, date). Status defaults from the times (present / late / absent)."""
    pol = await attendance_policy()
    cur = await db.attendance.find_one({"employee_id": emp["_id"], "date": d.isoformat()}) or {}
    if keep_times:
        time_in = time_in or cur.get("time_in")
        time_out = time_out or cur.get("time_out")
    late = _late(pol, d, time_in)
    st = status or ("late" if late else "present") if time_in else (status or "absent")
    doc = {"company_id": emp["company_id"], "employee_id": emp["_id"], "user_id": emp.get("user_id"),
           "employee_no": emp.get("employee_no"), "employee_name": emp.get("name"), "department": emp.get("department"),
           "date": d.isoformat(), "time_in": time_in, "time_out": time_out, "hours": _hours(time_in, time_out),
           "late_minutes": late if st in ("present", "late") else 0, "status": st, "source": source, "updated_at": now()}
    await db.attendance.update_one({"employee_id": emp["_id"], "date": d.isoformat()},
                                   {"$set": doc, "$setOnInsert": {"_id": new_id("att")}}, upsert=True)
    return await db.attendance.find_one({"employee_id": emp["_id"], "date": d.isoformat()})


async def clock(emp: dict, action: str, at: datetime | None = None) -> dict:
    """Self-service clock in / out for today (local time). `at` is a phone's capture time for a clock-in queued
    offline (checked by the caller); the day is the local day of that time."""
    t = at.astimezone(TZ) if at else local_now()
    d = t.date()
    cur = await db.attendance.find_one({"employee_id": emp["_id"], "date": d.isoformat()})
    if action == "in":
        if cur and cur.get("time_in"):
            raise HTTPException(409, "You already clocked in today")
        if cur and cur.get("status") == "leave":
            raise HTTPException(409, "You are on approved leave today")
        return await upsert_attendance(emp, d, time_in=t, source="self_service")
    if action == "out":
        if not cur or not cur.get("time_in"):
            raise HTTPException(409, "Clock in first")
        if cur.get("time_out"):
            raise HTTPException(409, "You already clocked out today")
        return await upsert_attendance(emp, d, time_in=cur["time_in"], time_out=t, source=cur.get("source") or "self_service")
    raise HTTPException(400, "action must be in or out")


def att_out(a: dict | None) -> dict | None:
    if not a:
        return None
    d = out(a)
    for k in ("time_in", "time_out"):
        if isinstance(d.get(k), datetime):
            d[k] = d[k].isoformat()
    return d


async def month_summary(emp_ids: list[str], start: date, end: date) -> dict:
    """{employee_id: {present, late, absent, leave, hours, late_minutes, ot_hours}} for the range."""
    res = {e: {"present": 0, "late": 0, "absent": 0, "leave": 0, "holiday": 0, "rest_day": 0, "hours": 0.0,
               "late_minutes": 0, "ot_hours": 0.0} for e in emp_ids}
    async for a in db.attendance.find({"employee_id": {"$in": emp_ids}, "date": {"$gte": start.isoformat(),
                                                                                 "$lte": end.isoformat()}}):
        r = res[a["employee_id"]]
        r[a["status"]] = r.get(a["status"], 0) + 1
        r["hours"] = round(r["hours"] + float(a.get("hours") or 0), 2)
        r["late_minutes"] += int(a.get("late_minutes") or 0)
    async for o in db.overtime_requests.find({"employee_id": {"$in": emp_ids}, "status": "approved",
                                              "date": {"$gte": start.isoformat(), "$lte": end.isoformat()}}):
        res[o["employee_id"]]["ot_hours"] = round(res[o["employee_id"]]["ot_hours"] + float(o["hours"]), 2)
    return res


class AttendanceIn(BaseModel):
    employee_id: str
    date: str
    time_in: str | None = None   # HH:MM local
    time_out: str | None = None
    status: str | None = None


def _at(d: date, hhmm: str | None) -> datetime | None:
    if not hhmm:
        return None
    try:
        hh, mm = (int(x) for x in hhmm.strip()[:5].split(":"))
        return datetime.combine(d, time(hh, mm), TZ)
    except ValueError:
        raise HTTPException(400, f"Time {hhmm!r} must be HH:MM")


@router.get("/attendance/board")
async def board(user: dict = Depends(require("hr")), on: str | None = None, company_id: str | None = None):
    """HR daily board: every active employee and their record for the day."""
    d = parse_day(on) if on else local_today()
    if company_id:
        ensure_company(user, company_id)
    items, counts = await day_board(scope_filter(user), d, company_id)
    return {"date": d.isoformat(), "items": items, "counts": counts}


async def day_board(scope: dict, d: date, company_id: str | None = None) -> tuple[list[dict], dict]:
    """Every active employee in scope with their record for the day, and counts per status. `clocked_out` counts the
    records closed with a time out (P21 C: "in and out today"). The board and the Overview read this one function."""
    f = {**scope, "status": "active"}
    if company_id:
        f["company_id"] = company_id
    emps = await db.employees.find(f, {"name": 1, "employee_no": 1, "department": 1, "company_id": 1}).sort("name", 1).to_list(2000)
    recs = {a["employee_id"]: a async for a in db.attendance.find({"employee_id": {"$in": [e["_id"] for e in emps]},
                                                                    "date": d.isoformat()})}
    items, counts = [], {s: 0 for s in STATUSES + ("no_record", "clocked_out")}
    for e in emps:
        a = recs.get(e["_id"])
        st = a["status"] if a else "no_record"
        counts[st] += 1
        if a and a.get("time_out"):
            counts["clocked_out"] += 1
        items.append({"employee_id": e["_id"], "name": e["name"], "employee_no": e.get("employee_no"),
                      "department": e.get("department"), "company_id": e["company_id"], "status": st,
                      "record": att_out(a)})
    return items, counts


FLAGGED = {"$or": [{"clock_in_status": "flagged"}, {"face_check.status": "flagged"}]}


async def flagged_clockins(scope: dict, days: int = 7, company_id: str | None = None, on: date | None = None,
                           limit: int = 200) -> tuple[list[dict], int]:
    """P21 C: clock-ins of the last `days` days (today included) that carry a flag (outside the office area, rough or
    faked location, sent offline late...) or whose photo HR flagged after the face check. Newest first."""
    end = on or local_today()
    f = {**scope, **FLAGGED, "date": {"$gte": (end - timedelta(days=days - 1)).isoformat(), "$lte": end.isoformat()}}
    if company_id:
        f["company_id"] = company_id
    keep = {"employee_id": 1, "employee_name": 1, "employee_no": 1, "department": 1, "company_id": 1, "date": 1,
            "time_in": 1, "status": 1, "clock_in_flags": 1, "clock_in_status": 1, "face_check": 1, "inside_fence": 1,
            "out_of_fence_reason": 1, "clock_in_geo": 1, "clock_in_photo": 1, "offline_events": 1}
    rows = [att_out(a) async for a in db.attendance.find(f, keep).sort([("date", -1), ("time_in", -1)]).limit(limit)]
    return rows, await db.attendance.count_documents(f)


@router.get("/attendance/flagged")
async def attendance_flagged(user: dict = Depends(require("hr")), days: int = Query(7, ge=1, le=92),
                             company_id: str | None = None):
    """Flagged clock-ins for HR to look at (People Hub Overview). Face-check reviews still waiting on a person are
    in `/ai/reviews?action=clockin_face_check`."""
    if company_id:
        ensure_company(user, company_id)
    items, total = await flagged_clockins(scope_filter(user), days, company_id)
    return {"days": days, "items": items, "total": total}


@router.get("/attendance/{aid}/photo/{which}")
async def attendance_photo(aid: str, which: str, user: dict = Depends(current_user)):
    """The clock-in or clock-out photo of one attendance row: HR and managers (in scope) and the person themselves."""
    if which not in ("in", "out"):
        raise HTTPException(404, "Photo not found")
    a = await db.attendance.find_one({"_id": aid})
    ref = (a or {}).get(f"clock_{which}_photo")
    if not ref:
        raise HTTPException(404, "Photo not found")
    emp = await db.employees.find_one({"_id": a["employee_id"]}, {"user_id": 1})
    if (emp or {}).get("user_id") != user["_id"]:
        if not await can(user, "hr", "view"):
            raise HTTPException(403, "You don't have view access to hr")
        if await db.attendance.find_one({"_id": aid, **scope_filter(user)}, {"_id": 1}) is None:
            raise HTTPException(404, "Photo not found")
    from app.core import files
    return Response(await files.read(ref["id"]), media_type=ref.get("content_type") or "image/jpeg",
                    headers={"Cache-Control": "private, max-age=300"})


@router.get("/attendance")
async def list_attendance(user: dict = Depends(require("hr")), employee_id: str | None = None,
                          month: str | None = None, company_id: str | None = None,
                          limit: int = Query(500, ge=1, le=5000)):
    start, end = month_bounds(month or local_today().isoformat()[:7])
    f = {**scope_filter(user), "date": {"$gte": start.isoformat(), "$lte": end.isoformat()}}
    if employee_id:
        f["employee_id"] = employee_id
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    return {"items": [att_out(a) async for a in db.attendance.find(f).sort([("date", -1), ("employee_name", 1)]).limit(limit)]}


@router.put("/attendance")
async def set_attendance(body: AttendanceIn, user: dict = Depends(require("hr", "edit"))):
    emp = await get_employee(body.employee_id, user)
    d = parse_day(body.date)
    if body.status and body.status not in STATUSES:
        raise HTTPException(400, f"status must be one of {STATUSES}")
    before = await db.attendance.find_one({"employee_id": emp["_id"], "date": d.isoformat()})
    rec = await upsert_attendance(emp, d, time_in=_at(d, body.time_in), time_out=_at(d, body.time_out),
                                  status=body.status, source="hr")
    await audit.log(user, "attendance.set", "attendance", rec["_id"], before=before, after=rec, company_id=emp["company_id"])
    return att_out(rec)


@router.post("/attendance/import")
async def import_attendance(file: UploadFile = File(...), user: dict = Depends(require("hr", "edit"))):
    """CSV from the biometric/timekeeping export: employee_no, date, time_in, time_out[, status]."""
    raw = (await files.read_capped(file)).decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(raw)))
    if not rows or "employee_no" not in (rows[0].keys()) or "date" not in rows[0].keys():
        raise HTTPException(400, "The CSV needs the columns employee_no, date, time_in, time_out (status optional)")
    imported, errors = 0, []
    cache = {}
    for i, r in enumerate(rows, start=2):
        no = (r.get("employee_no") or "").strip()
        if no not in cache:
            cache[no] = await db.employees.find_one({"employee_no": no, **scope_filter(user)})
        emp = cache[no]
        if not emp:
            errors.append({"row": i, "error": f"Unknown employee {no!r}"})
            continue
        try:
            d = date.fromisoformat((r.get("date") or "").strip())
            st = (r.get("status") or "").strip() or None
            if st and st not in STATUSES:
                raise ValueError(f"status must be one of {STATUSES}")
            await upsert_attendance(emp, d, time_in=_at(d, r.get("time_in")), time_out=_at(d, r.get("time_out")),
                                    status=st, source="import")
            imported += 1
        except (ValueError, HTTPException) as e:
            errors.append({"row": i, "error": getattr(e, "detail", None) or str(e)})
    await audit.log(user, "attendance.imported", "attendance", None, meta={"rows": len(rows), "imported": imported,
                                                                          "errors": len(errors), "file": file.filename})
    return {"imported": imported, "errors": errors[:100], "rows": len(rows)}


@router.get("/attendance/summary")
async def summary(user: dict = Depends(require("hr")), month: str | None = None, company_id: str | None = None):
    start, end = month_bounds(month or local_today().isoformat()[:7])
    f = {**scope_filter(user), "status": "active"}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    emps = await db.employees.find(f, {"name": 1, "employee_no": 1, "department": 1, "company_id": 1}).sort("name", 1).to_list(2000)
    sums = await month_summary([e["_id"] for e in emps], start, end)
    wd = len(await working_days(start, min(end, local_today())))
    return {"month": start.isoformat()[:7], "working_days_to_date": wd,
            "items": [{"employee_id": e["_id"], "name": e["name"], "employee_no": e.get("employee_no"),
                       "department": e.get("department"), "company_id": e["company_id"], **sums[e["_id"]]} for e in emps]}


async def close_attendance(on: date | None = None) -> dict:
    """Nightly: a working day with no record becomes absent (approved leave already wrote 'leave')."""
    d = on or (local_today() - timedelta(days=1))
    if d not in await working_days(d, d):
        return {"date": d.isoformat(), "absent": 0}
    n = 0
    async for e in db.employees.find({"status": "active", "hire_date": {"$lte": d.isoformat()}}):
        if not await db.attendance.find_one({"employee_id": e["_id"], "date": d.isoformat()}, {"_id": 1}):
            await upsert_attendance(e, d, status="absent", source="system")
            n += 1
    return {"date": d.isoformat(), "absent": n}


# ---------- leave ----------

async def leave_balances(emp: dict, year: int | None = None) -> list[dict]:
    year = year or local_today().year
    types = await leave_types(emp.get("country", "PH"))
    used, pending = {}, {}
    async for r in db.leave_requests.find({"employee_id": emp["_id"], "status": {"$in": ["approved", "pending"]},
                                           "start": {"$gte": f"{year}-01-01", "$lte": f"{year}-12-31"}}):
        bucket = used if r["status"] == "approved" else pending
        bucket[r["type"]] = bucket.get(r["type"], 0) + r["days"]
    return [{"type": k, "label": t["label"], "paid": t["paid"], "entitled": t.get("days"), "used": used.get(k, 0),
             "pending": pending.get(k, 0),
             "balance": None if t.get("days") is None else t["days"] - used.get(k, 0) - pending.get(k, 0)}
            for k, t in types.items()]


class LeaveIn(BaseModel):
    type: str
    start: str
    end: str
    reason: str | None = Field(None, max_length=500)


def _leave_title(label: str, name: str, days: int, s: date, e: date) -> str:
    when = day_label(s) if s == e else f"{day_label(s)} to {day_label(e)}"
    return f"{label}: {name}, {days:g} day{'' if days == 1 else 's'}, {when}"


async def file_leave(emp: dict, user: dict, body: LeaveIn) -> dict:
    s, e = parse_day(body.start, "start"), parse_day(body.end, "end")
    if e < s:
        raise HTTPException(400, "The leave ends before it starts")
    types = await leave_types(emp.get("country", "PH"))
    if body.type not in types:
        raise HTTPException(400, f"Leave type must be one of {', '.join(types)}")
    days = len(await working_days(s, e))
    if not days:
        raise HTTPException(400, "Those dates have no working days")
    clash = await db.leave_requests.find_one({"employee_id": emp["_id"], "status": {"$in": ["pending", "approved"]},
                                              "start": {"$lte": e.isoformat()}, "end": {"$gte": s.isoformat()}})
    if clash:
        raise HTTPException(409, f"You already have leave filed for {clash['start']} to {clash['end']}")
    bal = next(b for b in await leave_balances(emp, s.year) if b["type"] == body.type)
    if bal["balance"] is not None and days > bal["balance"]:
        raise HTTPException(400, f"Not enough {bal['label'].lower()}: {bal['balance']} day(s) left, {days} requested")
    doc = {"_id": new_id("lv"), "number": await seq.next_number("LV", emp["company_id"]), "employee_id": emp["_id"],
           "user_id": emp.get("user_id"), "employee_name": emp["name"], "company_id": emp["company_id"],
           "department": emp.get("department"), "type": body.type, "type_label": types[body.type]["label"],
           "paid": types[body.type]["paid"], "start": s.isoformat(), "end": e.isoformat(), "days": days,
           "reason": body.reason, "status": "pending", "created_at": now(), "updated_at": now()}
    await db.leave_requests.insert_one(doc)
    apr = await approvals.request(doc_type="leave", doc_id=doc["_id"], requester=user, amount_minor=0,
                                  title=_leave_title(types[body.type]['label'], emp['name'], days, s, e),
                                  company_id=emp["company_id"], department=emp.get("department"),
                                  reason=body.reason, link=f"/hr/leave?req={doc['_id']}")
    await db.leave_requests.update_one({"_id": doc["_id"]}, {"$set": {"approval_id": apr["_id"]}})
    await audit.log(user, "leave.filed", "leave_request", doc["_id"], after=doc, company_id=emp["company_id"])
    doc["approval_id"] = apr["_id"]
    if apr["status"] == "approved":  # empty chain
        await _leave_decided(apr)
    return out(await db.leave_requests.find_one({"_id": doc["_id"]}))


@approvals.on_decided("leave")
async def _leave_decided(apr: dict):
    req = await db.leave_requests.find_one({"_id": apr["doc_id"]})
    if not req or req["status"] != "pending":
        return
    await db.leave_requests.update_one({"_id": req["_id"]}, {"$set": {"status": apr["status"], "decided_at": now(),
                                                                       "updated_at": now()}})
    if apr["status"] == "approved":
        emp = await db.employees.find_one({"_id": req["employee_id"]})
        for d in await working_days(date.fromisoformat(req["start"]), date.fromisoformat(req["end"])):
            await upsert_attendance(emp, d, status="leave", source="leave")


async def cancel_request(coll: str, rid: str, emp_id: str | None, user: dict) -> dict:
    """Withdraw a pending leave/overtime/admin request (the employee's own, or HR). P25 (FLOW2-5): approved leave can
    be cancelled too, by the employee before it starts and by HR at any time; its days stop counting as leave."""
    f = {"_id": rid, **({"employee_id": emp_id} if emp_id else scope_filter(user))}
    req = await db[coll].find_one(f)
    if not req:
        raise HTTPException(404, "Request not found")
    approved_leave = coll == "leave_requests" and req["status"] == "approved"
    if approved_leave and emp_id and req["start"] <= local_today().isoformat():
        raise HTTPException(409, "This leave has started. Ask HR to change it.")
    if req["status"] != "pending" and not approved_leave:
        raise HTTPException(409, f"Only pending requests can be cancelled (this one is {req['status']})")
    res = await db[coll].update_one({"_id": rid, "status": req["status"]},
                                    {"$set": {"status": "cancelled", "updated_at": now(),
                                              "cancelled_by": {"id": user["_id"], "name": user.get("name")}}})
    if not res.modified_count:
        raise HTTPException(409, "This request just changed. Reload and try again.")
    if approved_leave:  # the days go back to normal working days (no clock times are touched)
        await db.attendance.delete_many({"employee_id": req["employee_id"], "date": {"$gte": req["start"], "$lte": req["end"]},
                                         "source": "leave", "time_in": None})
    if req.get("approval_id"):
        await db.approvals.update_one({"_id": req["approval_id"], "status": "pending"},
                                      {"$set": {"status": "cancelled"}})
    await audit.log(user, f"{coll}.cancelled", coll, rid, before={"status": req["status"]}, after={"status": "cancelled"},
                    company_id=req.get("company_id"))
    return out(await db[coll].find_one({"_id": rid}))


def _req_filter(user, company_id, status, employee_id):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if status and status != "all":
        f["status"] = status
    if employee_id:
        f["employee_id"] = employee_id
    return f


async def _with_waiting(items: list[dict]) -> list[dict]:
    """Who each pending request waits on (the current approval step's role) and for how many days."""
    ids = [r["approval_id"] for r in items if r.get("approval_id") and r.get("status") == "pending"]
    if ids:
        info = {a["_id"]: a async for a in db.approvals.find({"_id": {"$in": ids}, "status": "pending"},
                                                           {"steps": 1, "current": 1, "step_started_at": 1, "created_at": 1})}
        for r in items:
            a = info.get(r.get("approval_id"))
            if a and a.get("steps"):
                r["waiting_on"] = a["steps"][a["current"]]["role"]
                r["waiting_since"] = a.get("step_started_at") or a.get("created_at")
    return items


async def _viewer_link(user: dict, req: dict, hr_link: str, own_path: str) -> str | None:
    """FIN-6: People Hub for HR, the requester's own page for the requester, and nothing for an approver outside HR
    (department heads cannot open People Hub; the Sign-off Desk card carries the details instead)."""
    if await can(user, "hr", "view"):
        return hr_link
    if req.get("user_id") and req["user_id"] == user["_id"]:
        return own_path
    return None


@approvals.describe("leave")
async def _leave_card(apr: dict, user: dict) -> dict:
    req = await db.leave_requests.find_one({"_id": apr["doc_id"]})
    if not req:
        return {}
    start = date.fromisoformat(req["start"])
    facts = [{"label": "Type", "value": req.get("type_label") or req["type"]},
             {"label": "Dates", "kind": "date_range", "start": req["start"], "end": req["end"]},
             {"label": "Working days", "value": f"{req['days']:g} day{'' if req['days'] == 1 else 's'}"}]
    if not req.get("paid", True):
        facts.append({"label": "Pay", "value": "Unpaid leave"})
    emp = await db.employees.find_one({"_id": req["employee_id"]})
    others = []
    if emp:
        bal = next((b for b in await leave_balances(emp, start.year) if b["type"] == req["type"]), None)
        if bal and bal["entitled"] is not None:
            # leave_balances already counts a pending or approved request; a decided-against one is not in it
            after = bal["balance"] if req["status"] in ("pending", "approved") else bal["balance"] - req["days"]
            facts.append({"label": "Balance after this", "tone": "red" if after < 0 else None,
                          "value": f"{after:g} of {bal['entitled']:g} days ({start.year})"})
            other_pending = bal["pending"] - (req["days"] if req["status"] == "pending" else 0)
            if other_pending:
                facts.append({"label": "Other requests waiting", "value": f"{other_pending:g} day{'' if other_pending == 1 else 's'}"})
        async for r in db.leave_requests.find({"employee_id": req["employee_id"], "_id": {"$ne": req["_id"]},
                                               "status": {"$in": ["pending", "approved"]},
                                               "start": {"$gte": f"{start.year}-01-01", "$lte": f"{start.year}-12-31"}},
                                              {"number": 1, "type_label": 1, "start": 1, "end": 1, "days": 1, "status": 1}
                                              ).sort("start", 1).limit(10):
            others.append({"label": r.get("type_label"), "start": r["start"], "end": r["end"], "days": r["days"],
                           "status": r["status"]})
    if req.get("reason"):
        facts.append({"label": "Reason", "value": req["reason"]})
    # FIN-25: requests filed before the titles were reworded still read "2 day(s) from 2026-12-17"; show today's wording
    title = _leave_title(req.get("type_label") or req["type"], req["employee_name"], req["days"], start,
                         date.fromisoformat(req["end"]))
    return {"title": title, "document": {"label": f"{req['number']}: {req['employee_name']}", "facts": facts,
                         "history": others, "history_title": f"Other leave in {start.year}"},
            "link": await _viewer_link(user, req, f"/hr/leave?req={req['_id']}", "/account/work/leave")}


@approvals.describe("overtime")
async def _ot_card(apr: dict, user: dict) -> dict:
    req = await db.overtime_requests.find_one({"_id": apr["doc_id"]})
    if not req:
        return {}
    kinds = {"regular": "Regular day", "rest_day": "Rest day", "holiday": "Holiday"}
    facts = [{"label": "Date", "kind": "date", "value": req["date"]},
             {"label": "Hours", "value": f"{req['hours']:g} h"},
             {"label": "Day", "value": kinds.get(req.get("kind"), req.get("kind"))}]
    if req.get("reason"):
        facts.append({"label": "Reason", "value": req["reason"]})
    title = f"Overtime: {req['employee_name']}, {req['hours']:g} h on {day_label(date.fromisoformat(req['date']))}"
    return {"title": title, "document": {"label": f"{req['number']}: {req['employee_name']}", "facts": facts},
            "link": await _viewer_link(user, req, f"/hr/leave?req={req['_id']}", "/account/work/overtime")}


@router.get("/leave")
async def list_leave(user: dict = Depends(require("hr")), company_id: str | None = None, status: str | None = None,
                     employee_id: str | None = None):
    f = _req_filter(user, company_id, status, employee_id)
    return {"items": await _with_waiting([out(r) async for r in db.leave_requests.find(f).sort("start", -1).limit(1000)])}


@router.post("/leave/{rid}/cancel")
async def hr_cancel_leave(rid: str, user: dict = Depends(require("hr", "edit"))):
    """P25 (FLOW2-5): HR cancels a pending or approved leave request (a trip called off, a mistake)."""
    return await cancel_request("leave_requests", rid, None, user)


@router.get("/leave/balances/{eid}")
async def balances(eid: str, user: dict = Depends(require("hr")), year: int | None = None):
    return {"items": await leave_balances(await get_employee(eid, user), year)}


@router.get("/leave/types")
async def types_for(user: dict = Depends(require("hr")), country: str = "PH"):
    return {"items": [{"type": k, **v} for k, v in (await leave_types(country)).items()]}


# ---------- overtime ----------

class OvertimeIn(BaseModel):
    date: str
    hours: float = Field(gt=0, le=16)
    kind: str = Field("regular", pattern="^(regular|rest_day|holiday)$")
    reason: str | None = Field(None, max_length=500)


async def file_overtime(emp: dict, user: dict, body: OvertimeIn) -> dict:
    d = parse_day(body.date)
    if d > local_today() + timedelta(days=31):
        raise HTTPException(400, "Overtime can be filed up to a month ahead")
    if await db.overtime_requests.find_one({"employee_id": emp["_id"], "date": d.isoformat(),
                                            "status": {"$in": ["pending", "approved"]}}):
        raise HTTPException(409, "You already filed overtime for that day")
    doc = {"_id": new_id("ot"), "number": await seq.next_number("OT", emp["company_id"]), "employee_id": emp["_id"],
           "user_id": emp.get("user_id"), "employee_name": emp["name"], "company_id": emp["company_id"],
           "department": emp.get("department"), "date": d.isoformat(), "hours": round(body.hours, 2), "kind": body.kind,
           "reason": body.reason, "status": "pending", "created_at": now(), "updated_at": now()}
    await db.overtime_requests.insert_one(doc)
    apr = await approvals.request(doc_type="overtime", doc_id=doc["_id"], requester=user, amount_minor=0,
                                  title=f"Overtime: {emp['name']}, {body.hours:g} h on {day_label(d)}",
                                  company_id=emp["company_id"], department=emp.get("department"), reason=body.reason,
                                  link=f"/hr/leave?req={doc['_id']}")
    await db.overtime_requests.update_one({"_id": doc["_id"]}, {"$set": {"approval_id": apr["_id"]}})
    await audit.log(user, "overtime.filed", "overtime_request", doc["_id"], after=doc, company_id=emp["company_id"])
    if apr["status"] == "approved":
        await _ot_decided(apr)
    return out(await db.overtime_requests.find_one({"_id": doc["_id"]}))


@approvals.on_decided("overtime")
async def _ot_decided(apr: dict):
    await db.overtime_requests.update_one({"_id": apr["doc_id"], "status": "pending"},
                                          {"$set": {"status": apr["status"], "decided_at": now(), "updated_at": now()}})


@router.get("/overtime")
async def list_overtime(user: dict = Depends(require("hr")), company_id: str | None = None, status: str | None = None,
                        employee_id: str | None = None):
    f = _req_filter(user, company_id, status, employee_id)
    return {"items": await _with_waiting([out(r) async for r in db.overtime_requests.find(f).sort("date", -1).limit(1000)])}


async def _close_job() -> dict:
    return await close_attendance()


jobs.register("hr_attendance_close", _close_job, description="Mark working days with no time record as absent (HR-02)",
              hour=0, minute=45)
