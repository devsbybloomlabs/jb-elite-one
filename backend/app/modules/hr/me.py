"""HR-08 employee self-service (/api/hr/me/*). Every route needs only a signed-in user and is always scoped to that
user's own employee record: profile, attendance clock, leave, overtime, payslips, requests and their approvals."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError

from app.core import events, files
from app.core.ids import now

from app.core.db import db
from app.core.auth import current_user
from app.modules.activity import service as activity
from app.modules.common import out
from app.modules.hr import admin as adm
from app.modules.hr import time as tm
from app.core.dates import local_today
from app.modules.hr.common import employee_out, leave_types, month_bounds, my_employee
from app.modules.hr.rules import capture_rule
from app.modules.geo import place as places
from app.modules.geo import router as geofence
from app.modules.hr import face_check, privacy

LOW_ACCURACY_M = 150

router = APIRouter(prefix="/me")


async def _maybe_employee(user: dict) -> dict | None:
    """Super admin, CEO and other accounts may have no employee record: the read routes answer empty, not 404."""
    return await db.employees.find_one({"user_id": user["_id"]})


@router.get("")
async def profile(user: dict = Depends(current_user)):
    emp = await _maybe_employee(user)
    if not emp:  # a friendly state for the page: who they are and what they can still do
        return {"has_employee": False, "name": user.get("name"), "email": user.get("email"),
                "roles": user.get("role_ids") or [], "company_id": None, "department": None, "position": None}
    d = await employee_out(emp, user, full=False)
    mgr = emp.get("manager_id") and await db.employees.find_one({"_id": emp["manager_id"]}, {"name": 1, "position": 1})
    d["has_employee"] = True
    d["manager"] = {"name": mgr["name"], "position": mgr.get("position")} if mgr else None
    d["assets"] = [{"tag": a["tag"], "name": a["name"], "category": a.get("category"), "serial_no": a.get("serial_no")}
                   async for a in db.company_assets.find({"assigned_to.id": emp["_id"], "status": "assigned"})]
    d["certifications"] = [out(c) async for c in db.certifications.find({"employee_id": emp["_id"]}).sort("expires_on", 1)]
    d["skills"] = [{"skill": s["skill"], "level": s["level"]}
                   async for s in db.employee_skills.find({"employee_id": emp["_id"]}).sort("level", -1)]
    d["trainings"] = [{"id": t["_id"], "title": t["title"], "date": t.get("date"), "hours": t.get("hours"),
                       "provider": t.get("provider"), "status": a.get("status")}
                      async for t in db.trainings.find({"attendees.id": emp["_id"]}).sort("date", -1).limit(20)
                      for a in t["attendees"] if a["id"] == emp["_id"]]
    d.pop("pay", None)  # pay detail is on the payslips
    return d


@router.get("/attendance")
async def my_attendance(user: dict = Depends(current_user), month: str | None = None):
    emp = await _maybe_employee(user)
    m = month or local_today().isoformat()[:7]
    start, end = month_bounds(m)
    if not emp:
        return {"month": m, "today": None, "date": local_today().isoformat(), "items": [], "has_employee": False,
                "summary": {"present": 0, "late": 0, "absent": 0, "leave": 0, "holiday": 0, "late_minutes": 0, "hours": 0, "ot_hours": 0}}
    items = [tm.att_out(a) async for a in db.attendance.find({"employee_id": emp["_id"], "date": {
        "$gte": start.isoformat(), "$lte": end.isoformat()}}).sort("date", -1)]
    today = tm.att_out(await db.attendance.find_one({"employee_id": emp["_id"], "date": local_today().isoformat()}))
    summary = (await tm.month_summary([emp["_id"]], start, end))[emp["_id"]]
    return {"month": m, "today": today, "date": local_today().isoformat(), "items": items, "summary": summary}


@router.get("/clock")
async def my_clock_state(user: dict = Depends(current_user)):
    """Light state for the top-bar clock button and the Home card: today's times, what the capture rule asks of this
    role, and the privacy notice (P14B). `has_employee` is false for users with no employee record."""
    emp = await db.employees.find_one({"user_id": user["_id"]}, {"_id": 1})
    cfg = await capture_rule()
    field_role = bool(set(user.get("role_ids") or []) & set(cfg["photo_required_roles"]))
    n = await privacy.notice()
    d = {"has_employee": bool(emp), "time_in": None, "time_out": None, "status": None, "geo": None,
         "photo_required": field_role, "location_required": field_role and bool(cfg.get("location_required")),
         "fence_reason_required": bool(cfg.get("fence_reason_required")),
         "privacy": {"version": n["version"], "text": n["text"], "accepted": await privacy.accepted(user["_id"])}}
    if emp:
        att = await db.attendance.find_one({"employee_id": emp["_id"], "date": local_today().isoformat()})
        if att:
            a = tm.att_out(att)
            d.update(time_in=a.get("time_in"), time_out=a.get("time_out"), status=a.get("status"), geo=a.get("clock_geo"),
                     photo=bool((a.get("clock_in_photo") or {}).get("id")))
    return d


class ClockIn(BaseModel):
    action: str
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0, le=100_000)
    via: str = "web"
    captured_at: datetime | None = None  # when the phone took the clock-in (queued offline)
    # P13b: the quick approximate fix shown first, the device's permission level and where the fix came from
    approx_lat: float | None = Field(None, ge=-90, le=90)
    approx_lng: float | None = Field(None, ge=-180, le=180)
    approx_accuracy_m: float | None = Field(None, ge=0, le=1_000_000)
    permission: str | None = Field(None, pattern="^(full|reduced|fine|coarse|denied)$")
    source: str | None = Field(None, pattern="^(gps|network|last_known|browser)$")
    mocked: bool = False
    reason: str | None = Field(None, max_length=300)  # why outside a geofence, when the rule asks
    privacy_ack: str | None = None  # the privacy notice version accepted with this clock-in (P13e)


PHOTO_TYPES = {"image/png", "image/jpeg", "image/webp", "image/heic"}


async def _clock_body(request: Request) -> tuple[ClockIn, UploadFile | None]:
    """JSON (older clients, no photo) or multipart with a `photo` (geo-tagged clock-in, P11.1)."""
    if (request.headers.get("content-type") or "").startswith("multipart/"):
        form = await request.form()
        photo = form.get("photo")
        data = {k: v for k, v in form.items() if k != "photo" and v not in (None, "")}
        try:
            body = ClockIn.model_validate(data)
        except ValidationError as e:
            raise HTTPException(422, e.errors(include_url=False, include_context=False))
        return body, photo if getattr(photo, "filename", None) is not None else None
    try:
        return ClockIn.model_validate(await request.json()), None
    except (ValueError, ValidationError) as e:
        raise HTTPException(422, str(e))


@router.post("/clock")
async def my_clock(request: Request, user: dict = Depends(current_user)):
    body, photo = await _clock_body(request)
    if body.action not in ("in", "out"):
        raise HTTPException(400, "action must be in or out")
    emp = await my_employee(user)
    cfg = await capture_rule()
    field_role = bool(set(user.get("role_ids") or []) & set(cfg["photo_required_roles"]))
    need_photo = body.action == "in" and field_role
    if need_photo and not photo:
        raise HTTPException(422, "Take a photo to clock in. Your role clocks in with a photo and your location.")
    if field_role and body.action == "in" and cfg.get("location_required") and (body.lat is None or body.lng is None) \
            and (body.approx_lat is None or body.approx_lng is None):
        raise HTTPException(422, "Turn on location to clock in. Your role clocks in with your location.")
    company_id = emp.get("company_id")
    collects = bool(photo) or body.lat is not None or body.approx_lat is not None
    if collects and not await privacy.accepted(user["_id"]):  # RA 10173: notice before the first photo or location
        n = await privacy.notice()
        if body.privacy_ack != n["version"]:
            raise HTTPException(428, {"code": "privacy_notice", "message": "Read and accept the clock-in privacy notice first.",
                                      "version": n["version"], "text": n["text"]})
        await privacy.record(user, n["version"])
    fence = await geofence.check(user, company_id, body.lat, body.lng, body.accuracy_m) if body.action == "in" else {"fenced": False}
    if fence.get("fenced") and fence.get("inside") is False and cfg.get("fence_reason_required") and not (body.reason or "").strip():
        raise HTTPException(422, "You are outside your office or site area. Add a reason to clock in here.")
    at, skew = None, None
    if body.captured_at:  # a clock-in queued offline keeps the time it was taken, within limits
        cap = body.captured_at if body.captured_at.tzinfo else body.captured_at.replace(tzinfo=timezone.utc)
        age = (now() - cap).total_seconds()
        if age > cfg["max_queue_hours"] * 3600:
            raise HTTPException(422, f"This clock-in is more than {cfg['max_queue_hours']} hours old. Ask HR to correct your attendance.")
        if age < -cfg["max_clock_skew_min"] * 60:
            raise HTTPException(422, "Your phone's clock is ahead of the real time. Fix the phone's date and time, then try again.")
        if age > 120:
            at = cap
        skew = round(age)
    att = await tm.clock(emp, body.action, at=at)
    geo = activity.geo_of(body.lat, body.lng, body.accuracy_m)
    sets: dict = {}
    approx = activity.geo_of(body.approx_lat, body.approx_lng, body.approx_accuracy_m)
    if geo or approx:  # Home shows where the clock-in happened, with its accuracy (Squadzip-style)
        geo = {**(geo or approx), "at": (at or now()), "exact": bool(geo), "approx": approx, "permission": body.permission,
               "source": body.source, "low_accuracy": (geo or approx).get("accuracy_m") is not None and (geo or approx)["accuracy_m"] > LOW_ACCURACY_M}
        # where they actually are: office, customer site or street address, never a distance to the office
        places.apply(geo, await places.resolve(user, company_id, geo["lat"], geo["lng"], geo.get("accuracy_m")))
        sets.update({f"clock_{body.action}_geo": geo, "clock_geo": geo})
    flags = [f for f, on in (("low_accuracy", bool(geo and geo.get("low_accuracy"))), ("mocked_location", body.mocked),
                             ("clock_skew", skew is not None and abs(skew) > cfg["max_clock_skew_min"] * 60 and at is None),
                             ("outside_fence", fence.get("inside") is False and bool(fence.get("fenced"))),
                             ("approximate_only", bool(approx and not activity.geo_of(body.lat, body.lng))) ) if on]
    if body.action == "in":
        sets.update({"clock_in_flags": flags, "clock_in_status": "flagged" if flags else "ok", "geofence": fence.get("fence"),
                     "inside_fence": fence.get("inside"), "out_of_fence_reason": (body.reason or "").strip() or None})
    ref, photo_bytes = None, None
    if photo:
        photo_bytes = await photo.read(files.MAX_BYTES + 1)
        ref = await files.save(photo, user=user, module="hr", entity="attendance", entity_id=att["_id"],
                               kind=f"clock_{body.action}_photo", company_id=emp.get("company_id"), allowed=PHOTO_TYPES,
                               data=photo_bytes)
        sets[f"clock_{body.action}_photo"] = ref
    if body.captured_at:
        sets[f"clock_{body.action}_queued"] = {"captured_at": body.captured_at, "received_at": now(), "age_s": skew}
    if sets:
        await db.attendance.update_one({"_id": att["_id"]}, {"$set": sets})
        att = await db.attendance.find_one({"_id": att["_id"]})
    if ref and body.action == "in" and photo_bytes:  # P18C: never blocks; a doubtful result goes to HR
        await face_check.check(att, emp, user, ref, photo_bytes, getattr(photo, "filename", None))
        att = await db.attendance.find_one({"_id": att["_id"]})
    posted = await activity.post("clock", user=user, module="hr", company_id=emp.get("company_id"),
                                 title="Clocked in" if body.action == "in" else "Clocked out", geo=geo,
                                 tags=[activity.activity_tag("Attendance")], via=body.via, attachments=[ref] if ref else [],
                                 key=f"clock:{att['_id']}:{body.action}")
    if geo:  # an address that was too slow to look up is filled in behind the scenes
        places.schedule_fill(geo, [("attendance", att["_id"], ["clock_geo", f"clock_{body.action}_geo"])]
                             + ([("activity", posted["_id"], ["geo"])] if posted else []))
    events.publish("presence", {"user_id": user["_id"], "state": "clocked_in" if body.action == "in" else "clocked_out"}, everyone=True)
    return tm.att_out(att)


@router.get("/leave")
async def my_leave(user: dict = Depends(current_user)):
    emp = await _maybe_employee(user)
    if not emp:
        return {"balances": [], "types": [], "items": [], "has_employee": False}
    return {"balances": await tm.leave_balances(emp),
            "types": [{"type": k, **v} for k, v in (await leave_types(emp.get("country", "PH"))).items()],
            "items": await tm._with_waiting([out(r) async for r in db.leave_requests.find({"employee_id": emp["_id"]}).sort("created_at", -1)])}


@router.post("/leave")
async def file_my_leave(body: tm.LeaveIn, user: dict = Depends(current_user)):
    return await tm.file_leave(await my_employee(user), user, body)


@router.post("/leave/{rid}/cancel")
async def cancel_my_leave(rid: str, user: dict = Depends(current_user)):
    return await tm.cancel_request("leave_requests", rid, (await my_employee(user))["_id"], user)


@router.get("/overtime")
async def my_overtime(user: dict = Depends(current_user)):
    emp = await _maybe_employee(user)
    if not emp:
        return {"items": [], "has_employee": False}
    return {"items": await tm._with_waiting([out(r) async for r in db.overtime_requests.find({"employee_id": emp["_id"]}).sort("created_at", -1)])}


@router.post("/overtime")
async def file_my_overtime(body: tm.OvertimeIn, user: dict = Depends(current_user)):
    return await tm.file_overtime(await my_employee(user), user, body)


@router.post("/overtime/{rid}/cancel")
async def cancel_my_overtime(rid: str, user: dict = Depends(current_user)):
    return await tm.cancel_request("overtime_requests", rid, (await my_employee(user))["_id"], user)


VISIBLE = ["approved", "paid"]


@router.get("/payslips")
async def my_payslips(user: dict = Depends(current_user)):
    emp = await _maybe_employee(user)
    if not emp:
        return {"items": [], "has_employee": False}
    horizon = local_today().replace(day=1) + timedelta(days=400)  # payroll periods are bounded to a year ahead
    return {"items": [out(s) async for s in db.payslips.find({"employee_id": emp["_id"], "status": {"$in": VISIBLE},
                                                                "period": {"$lte": horizon.isoformat()[:7]}},
                                                             {"lines": 0}).sort([("period", -1), ("cycle", -1)])]}


@router.get("/payslips/{slip_id}")
async def my_payslip(slip_id: str, user: dict = Depends(current_user)):
    emp = await my_employee(user)
    s = await db.payslips.find_one({"_id": slip_id, "employee_id": emp["_id"], "status": {"$in": VISIBLE}})
    if not s:
        raise HTTPException(404, "Payslip not found")
    return out(s)


def _day(iso: str) -> str:
    try:
        d = datetime.strptime(iso, "%Y-%m-%d")
        return f"{d.strftime('%b')} {d.day}, {d.year}"
    except (TypeError, ValueError):
        return iso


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
    emp = await _maybe_employee(user)
    if not emp:
        return {"items": [], "types": await adm.request_types(), "has_employee": False}
    items = []
    async for r in db.leave_requests.find({"employee_id": emp["_id"]}):
        items.append({"id": r["_id"], "kind": "leave", "number": r.get("number"), "status": r["status"],
                      "title": f"{r.get('type_label', r['type'])}, {_day(r['start'])}" + (f" to {_day(r['end'])}" if r["end"] != r["start"] else "") + f" ({r['days']:g} d)",
                      "created_at": r["created_at"], "approval": await _approval_state(r.get("approval_id"))})
    async for r in db.overtime_requests.find({"employee_id": emp["_id"]}):
        items.append({"id": r["_id"], "kind": "overtime", "number": r.get("number"), "status": r["status"],
                      "title": f"Overtime {r['hours']:g} h on {_day(r['date'])}", "created_at": r["created_at"],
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
