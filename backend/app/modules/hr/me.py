"""HR-08 employee self-service (/api/hr/me/*). Every route needs only a signed-in user and is always scoped to that
user's own employee record: profile, attendance clock, leave, overtime, payslips, requests and their approvals."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError

from app.core import audit, events, files, offline, stepup
from app.core.ids import now

from app.core.db import db
from app.core.auth import current_user
from app.modules.activity import service as activity
from app.modules.common import out
from app.modules.hr import admin as adm
from app.modules.hr import time as tm
from app.core.dates import TZ, local_today
from app.modules.hr.common import employee_out, leave_types, month_bounds, my_employee
from app.modules.hr.rules import capture_rule, clock_reauth_rule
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
    from app.modules.itinerary import service as plan  # late import: itinerary reads hr's neighbours
    from app.modules.itinerary.rules import sop_rule
    sop = await sop_rule()  # P23: the SOP day (plan before clocking in, selfie to clock out, end-of-day check)
    day = await plan.day_doc(user["_id"], local_today())
    d.update(photo_required_out=bool(set(user.get("role_ids") or []) & set(sop["clock_out_photo_roles"])),
             itinerary_first=sop["itinerary_first"], eod_check=bool(sop["eod_check"]),
             itinerary={"submitted_at": (day or {}).get("submitted_at"),
                        "items": len([i for i in await plan.day_items(user["_id"], local_today()) if i["status"] != "cancelled"])})
    ra = await clock_reauth_rule()  # P22: what the clock asks for first, and whether this person has a passkey to use
    d["reauth"] = {"required": bool(ra["enabled"]), "methods": ra["methods"],
                   "passkeys": await db.passkeys.count_documents({"user_id": user["_id"]})}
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
    step_up: str | None = None  # P22: the step-up token kept with a clock queued in the offline outbox
    photo_source: str | None = Field(None, pattern="^(live|file|app)$")  # P23: the live in-app camera, or a picked file
    eod_seen: bool = False  # P23: the end-of-day check was shown before this clock-out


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
            raise HTTPException(422, _plain(e))
        return body, photo if getattr(photo, "filename", None) is not None else None
    try:
        return ClockIn.model_validate(await request.json()), None
    except ValidationError as e:
        raise HTTPException(422, _plain(e))
    except ValueError:
        raise HTTPException(422, "The clock request could not be read. Try again.")


def _plain(e: ValidationError) -> str:
    """One readable sentence instead of pydantic's report (it can reach the phone's outbox)."""
    fields = sorted({str(x["loc"][-1]).replace("_", " ") for x in e.errors() if x.get("loc")})
    return f"Some clock details were missing or not valid: {', '.join(fields)}." if fields else "The clock details were not valid."


def _hhmm(t) -> str:
    """"1:09 AM", plus the day ("1:09 AM, 9 Dec") when it is not today."""
    if not isinstance(t, datetime):
        return str(t)
    lt = t.astimezone(TZ)
    s = lt.strftime("%-I:%M %p")
    return s if lt.date() == local_today() else f"{s}, {lt.strftime('%-d %b')}"


def _aware(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


async def _clock_conflict(emp: dict, action: str, t: datetime) -> dict | None:
    """P20: would this clock event, applied in the order it happened, no longer fit the day? Online writes keep the
    plain 409s in `tm.clock`; only a queued (offline) one is kept as a flagged record instead."""
    day = t.astimezone(TZ).date()
    cur = await db.attendance.find_one({"employee_id": emp["_id"], "date": day.isoformat()}) or {}
    t_in = _aware(cur["time_in"]) if cur.get("time_in") else None
    if action == "in":
        if cur.get("status") == "leave" and not t_in:
            return {"kind": "leave", "reason": "You were on approved leave that day, so HR will check this clock-in.",
                    "hr": f"A clock-in at {_hhmm(t)} on a day of approved leave. It was not added."}
        if t_in:
            # never overwrite a recorded time in from self-service: an earlier one is kept for HR to apply (pay depends on it)
            if t < t_in:
                return {"kind": "earlier_in", "reason": f"An earlier clock-in ({_hhmm(t)}) arrived after your clock-in at "
                                                        f"{_hhmm(t_in)}. Your record keeps {_hhmm(t_in)} until HR changes it.",
                        "hr": f"An earlier clock-in ({_hhmm(t)}) arrived after the recorded one ({_hhmm(t_in)}). The record "
                              f"keeps {_hhmm(t_in)}; change it by hand if {_hhmm(t)} is right."}
            return {"kind": "dup_in", "reason": f"You were already clocked in at {_hhmm(t_in)}, so this one was kept for HR to check.",
                    "hr": f"A second clock-in at {_hhmm(t)}; the day already has {_hhmm(t_in)}. Nothing was changed."}
        if day < local_today():  # a past day (maybe already closed as absent) is never filled in without HR
            return {"kind": "past_day", "reason": f"This clock-in is for {day.strftime('%-d %b')}, an earlier day. "
                                                  "It was kept for HR to add to your attendance.",
                    "hr": f"A clock-in at {_hhmm(t)} for an earlier day. It was not added; add it by hand if it is right."}
        return None
    if not t_in:
        return {"kind": "no_in", "reason": "There was no clock-in to close that day. HR will check your attendance.",
                "hr": f"A clock-out at {_hhmm(t)} for a day with no clock-in. It was not added."}
    if t < t_in:
        return {"kind": "before_in", "reason": f"This clock-out ({_hhmm(t)}) is earlier than your clock-in ({_hhmm(t_in)}). HR will check it.",
                "hr": f"A clock-out ({_hhmm(t)}) earlier than the clock-in ({_hhmm(t_in)}). It was not added."}
    if cur.get("time_out"):
        closed = _hhmm(_aware(cur["time_out"]))
        return {"kind": "closed", "reason": f"The day was already closed at {closed}. Your clock-out was kept for HR to check.",
                "hr": f"A clock-out at {_hhmm(t)} after the day was already closed at {closed}. Nothing was changed."}
    return None


BACKDATE_REVIEW_S = 600


async def _keep_conflict(emp: dict, user: dict, body: ClockIn, occ, reason: str, photo, hr: str | None = None) -> dict:
    """The clock event does not fit the day: keep it flagged on the row (when there is one) and for HR, answer 200."""
    t = occ.at
    row = await db.attendance.find_one({"employee_id": emp["_id"], "date": t.astimezone(TZ).date().isoformat()})
    ev = {"action": body.action, "at": t, "reason": reason, "lat": body.lat, "lng": body.lng, "accuracy_m": body.accuracy_m,
          "via": body.via, "offline": occ.stamp("conflict"), "kept_at": now()}
    if row:
        if photo:
            ev["photo"] = await files.save(photo, user=user, module="hr", entity="attendance", entity_id=row["_id"],
                                           kind=f"clock_{body.action}_photo", company_id=emp.get("company_id"), allowed=PHOTO_TYPES)
        await db.attendance.update_one({"_id": row["_id"]}, {"$push": {"offline_events": ev}})
    ref_id = row["_id"] if row else emp["_id"]
    await audit.log(user, f"attendance.clock_{body.action}_conflict", "attendance", ref_id,
                    company_id=emp.get("company_id"), reason=reason)
    await offline.review(occ, user, module="hr", entity="attendance", entity_id=ref_id,
                         summary=f"{emp.get('name')}'s offline clock-{body.action} at {_hhmm(t)} needs a look",
                         link="/hr/attendance", company_id=emp.get("company_id"), conflict=hr or reason)
    res = tm.att_out(row) or {}
    return {**res, "id": res.get("id"), "conflict": reason, "offline": ev["offline"]}


async def _clock_reauth(request: Request, user: dict, occ, body: ClockIn) -> tuple[dict | None, str | None]:
    """P22 rule `clock_reauth`: (step-up proof to consume, how it was verified). A clock with no fresh passkey or
    password check is refused with 428, except one sent offline (kept, `not_verified`, HR checks it) and, while the
    rule says so, one from a session the Expo app signed in (it gets its own device check later)."""
    ra = await clock_reauth_rule()
    proof = await stepup.check(request, user, "clock") or await stepup.check(request, user, "clock", token=body.step_up or "", soft=True)
    if proof:
        return proof, proof.get("method") or "password"
    if not ra["enabled"]:
        return None, None
    if ra.get("app_sessions_exempt") and getattr(request.state, "sid", None):
        sess = await db.auth_sessions.find_one({"_id": request.state.sid}, {"device": 1})
        if (sess or {}).get("device") == "JB Elite One app":
            return None, "app_session"
    # P25 (SEC-B2-2): only a clock truly sent offline (older than offline.OFFLINE_AFTER_S) skips the check. A clock a
    # minute or two old is a live tap or a quick outbox replay, and the outbox carries the step-up it was taken with.
    if occ.offline:
        return None, "not_verified"
    raise HTTPException(428, {"code": "reauth_required", "message": "Confirm it's you with your passkey or password to clock in or out.",
                              "methods": ra["methods"]})


@router.post("/clock")
async def my_clock(request: Request, user: dict = Depends(current_user)):
    request.state.clock_stepup = None  # the sync batch shares one state across its items
    try:
        return await _my_clock(request, user)
    except Exception:
        await stepup.release(getattr(request.state, "clock_stepup", None))  # refused: the check stays usable for the retry
        raise


async def _my_clock(request: Request, user: dict):
    body, photo = await _clock_body(request)
    if body.action not in ("in", "out"):
        raise HTTPException(400, "action must be in or out")
    emp = await my_employee(user)
    occ = await offline.when(body.captured_at, f"clock_{body.action}")  # P20: a queued clock keeps the time it happened
    proof, verified = await _clock_reauth(request, user, occ, body)
    await stepup.claim(proof)
    request.state.clock_stepup = proof
    cfg = await capture_rule()
    field_role = bool(set(user.get("role_ids") or []) & set(cfg["photo_required_roles"]))
    from app.modules.itinerary.rules import sop_rule
    sop = await sop_rule()
    out_photo = bool(set(user.get("role_ids") or []) & set(sop["clock_out_photo_roles"]))
    need_photo = (body.action == "in" and field_role) or (body.action == "out" and out_photo)
    # P23: SOP JBE-ADM-008 asks for a selfie at clock-out too; one queued offline without it is kept and flagged
    if need_photo and not photo and not (body.action == "out" and occ.offline):
        raise HTTPException(422, "Take a photo to clock in. Your role clocks in with a photo and your location." if body.action == "in"
                            else "Take a photo to clock out. Your role clocks out with a photo, like the clock-in.")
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
    at = occ.at if occ.offline else None
    t = at or now()
    conflict = await _clock_conflict(emp, body.action, t) if occ.offline else None
    if conflict:
        return await _keep_conflict(emp, user, body, occ, conflict["reason"], photo, conflict.get("hr"))
    # an accepted offline time that changes pay is kept but always goes to HR: a clock-in that is on time only
    # because of its offline time, or a clock-out that closes an earlier day
    check = None
    if occ.offline and body.action == "in":
        pol = await tm.attendance_policy()
        d = t.astimezone(TZ).date()
        if tm._late(pol, d, occ.received_at) and not tm._late(pol, d, t):
            check = ("offline_on_time", f"Sent offline at {_hhmm(t)}, before the shift start, and counted as on time. HR will check it.",
                     f"Sent offline at {_hhmm(t)}, before the shift start, but it reached the server at {_hhmm(occ.received_at)}, "
                     "after it. It counts as on time; change it by hand if that is wrong.")
    elif occ.offline and t.astimezone(TZ).date() < local_today():
        day_txt = t.astimezone(TZ).strftime("%-d %b")
        check = ("past_day", f"This clock-out closes {day_txt}, an earlier day. HR will check it.",
                 f"A clock-out at {_hhmm(t)} sent offline that closes {day_txt}, an earlier day.")
    if occ.offline and not check and occ.age_s > BACKDATE_REVIEW_S:
        # P28 (SEC4-13): the phone's own clock is trusted for an offline time, so any clock older than a few minutes
        # goes to HR with the server's receive time next to it, even when it changes nothing about pay
        mins = occ.age_s // 60
        check = ("offline_backdated", f"Sent {mins} minutes after it happened, so the phone's time was used. HR will check it.",
                 f"Clock-{body.action} stamped {_hhmm(t)} by the phone but received at {_hhmm(occ.received_at)} ({mins} minutes later).")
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
                             *[(f, True) for f in occ.flags], *([(check[0], True)] if check else []),
                             ("outside_fence", fence.get("inside") is False and bool(fence.get("fenced"))),
                             ("approximate_only", bool(approx and not activity.geo_of(body.lat, body.lng))) ) if on]
    if verified == "not_verified":
        flags.append("not_verified")
    out_flags = [*occ.flags, *([check[0]] if check else []), *(["not_verified"] if verified == "not_verified" else [])]
    if body.action == "out" and out_flags:
        sets.update({"clock_out_flags": out_flags, "clock_out_status": "flagged"})
    if body.action == "in":
        sets.update({"clock_in_flags": flags, "clock_in_status": "flagged" if flags else "ok", "geofence": fence.get("fence"),
                     "inside_fence": fence.get("inside"), "out_of_fence_reason": (body.reason or "").strip() or None})
    ref, photo_bytes = None, None
    if photo:
        photo_bytes = await photo.read(files.MAX_BYTES + 1)
        if body.photo_source == "app" and len(photo_bytes) <= files.MAX_BYTES:  # P23: the Expo app's photo is stamped here
            from app.modules.hr import stamp as stamping
            stamped = stamping.stamp(photo_bytes, stamping.lines_for(emp.get("name") or user.get("name"), t, geo))
            if stamped:
                photo_bytes = stamped
                photo.headers = {**dict(photo.headers or {}), "content-type": "image/jpeg"}
        ref = await files.save(photo, user=user, module="hr", entity="attendance", entity_id=att["_id"],
                               kind=f"clock_{body.action}_photo", company_id=emp.get("company_id"), allowed=PHOTO_TYPES,
                               data=photo_bytes)
        sets[f"clock_{body.action}_photo"] = ref
    stamp = occ.stamp(check[0] if check else "")
    if stamp:  # kept on the row; clock_*_queued is the older name for the same facts
        sets[f"clock_{body.action}_offline"] = stamp
        sets[f"clock_{body.action}_queued"] = {k: stamp[k] for k in ("captured_at", "received_at", "age_s")}
    if body.photo_source and photo:
        sets[f"clock_{body.action}_photo_source"] = body.photo_source
    if need_photo and not photo and body.action == "out":  # sent offline with no selfie: kept, flagged for HR
        sets["clock_out_flags"] = [*sets.get("clock_out_flags", []), "no_photo"]
        sets["clock_out_status"] = "flagged"
    from app.modules.itinerary import service as plan  # P23: what the SOP asked for, kept for the Day check
    if body.action == "in":
        day = await plan.day_doc(user["_id"], t.astimezone(TZ).date())
        sets["itinerary_submitted_at"] = (day or {}).get("submitted_at")
    else:
        f = await plan.facts(user["_id"], t.astimezone(TZ).date())
        rows = plan.eod_items(f, await plan.eod_wanted(user, sop["eod_items"]))
        sets["clock_out_eod"] = {"seen": body.eod_seen, "at": t, "open": [r["key"] for r in rows if not r["ok"]],
                                 "items": {r["key"]: {"ok": r["ok"], "count": r["count"]} for r in rows}}
    if verified:  # P22: how the person proved it was them (passkey, password, the Expo app's session) or not_verified
        sets[f"clock_{body.action}_verified"] = verified
    if sets:
        await db.attendance.update_one({"_id": att["_id"]}, {"$set": sets})
        att = await db.attendance.find_one({"_id": att["_id"]})
    await stepup.consume(proof)
    if ref and body.action == "in" and photo_bytes:  # P18C: never blocks; a doubtful result goes to HR
        await face_check.check(att, emp, user, ref, photo_bytes, getattr(photo, "filename", None))
        att = await db.attendance.find_one({"_id": att["_id"]})
    posted = await activity.post("clock", user=user, module="hr", company_id=emp.get("company_id"),
                                 title="Clocked in" if body.action == "in" else "Clocked out", geo=geo,
                                 tags=[activity.activity_tag("Attendance", auto=True)], via=body.via, attachments=[ref] if ref else [], at=at, offline=stamp,
                                 key=f"clock:{att['_id']}:{body.action}")
    if geo:  # an address that was too slow to look up is filled in behind the scenes
        places.schedule_fill(geo, [("attendance", att["_id"], ["clock_geo", f"clock_{body.action}_geo"])]
                             + ([("activity", posted["_id"], ["geo"])] if posted else []))
    events.publish("presence", {"user_id": user["_id"], "state": "clocked_in" if body.action == "in" else "clocked_out"},
                   check=events.company_check(user.get("company_ids")))
    unverified_note = (f"Sent offline, so the passkey or password could not be checked. Make sure it was "
                       f"{emp.get('name')} who clocked {body.action}.") if verified == "not_verified" else None
    if stamp or unverified_note:  # an unchecked clock goes to HR even when it was only queued for a few seconds
        await offline.review(occ, user, module="hr", entity="attendance", entity_id=att["_id"],
                             summary=f"{emp.get('name')}'s clock-{body.action} at {_hhmm(t)} was sent offline",
                             link="/hr/attendance", company_id=emp.get("company_id"),
                             note=" ".join(x for x in (check[2] if check else None, unverified_note) if x) or None)
    res = tm.att_out(att)
    if stamp:
        res["offline"] = stamp
    if check:  # kept and counted, but HR will look: not a conflict, so the phone shows it as delivered
        res["review"] = check[1]
    return res


@router.get("/leave")
async def my_leave(user: dict = Depends(current_user), year: int | None = Query(None, ge=2000, le=2100)):
    """`year`: balances for another year (FIN-17: leave filed for next January is checked against next year's)."""
    emp = await _maybe_employee(user)
    if not emp:
        return {"balances": [], "types": [], "items": [], "has_employee": False}
    year = year or local_today().year
    return {"year": year, "balances": await tm.leave_balances(emp, year),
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
