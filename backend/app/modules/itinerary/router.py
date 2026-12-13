"""/api/itinerary: the daily itinerary of JB Elite's SOP JBE-ADM-008 step 1 (P23), and the end-of-day check of step 7.

Every staff user plans their own day: customer visits, meetings and other activities with a place, a time and a
description, then reviews and submits it (before clocking in, when rule `sop_day.itinerary_first` is "nudge"). Changes
after submitting are allowed and kept in the entry's `history`, so managers can see what moved. Planned field visits and
tasks due that day show in the same list (they are edited where they live)."""

from datetime import date, datetime, time, timedelta

Day = date  # the models below have a field called date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.core import audit, offline, signals
from app.core.auth import current_user
from app.core.dates import TZ, local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import can, scope_filter
from app.modules.common import actor
from app.modules.itinerary import service as svc
from app.modules.itinerary.rules import sop_rule

router = APIRouter(prefix="/itinerary", tags=["itinerary"])
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
STATUSES = ("planned", "done", "skipped", "cancelled")


class EntryIn(BaseModel):
    date: Day
    kind: str = Field("activity", pattern="^(visit|meeting|activity)$")
    title: str | None = Field(None, max_length=160)
    customer_code: str | None = Field(None, max_length=40)
    location: str | None = Field(None, max_length=200)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    start: str | None = Field(None, pattern=HHMM)
    end: str | None = Field(None, pattern=HHMM)
    description: str | None = Field(None, max_length=2000)
    captured_at: datetime | None = None  # P20: kept when it waited offline

    @field_validator("title", "location", "description", "customer_code", "start", "end", mode="before")
    @classmethod
    def _strip(cls, v):
        return (v.strip() or None) if isinstance(v, str) else v


class EntryPatch(BaseModel):
    date: Day | None = None
    kind: str | None = Field(None, pattern="^(visit|meeting|activity)$")
    title: str | None = Field(None, max_length=160)
    customer_code: str | None = Field(None, max_length=40)
    location: str | None = Field(None, max_length=200)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    start: str | None = Field(None, pattern=f"({HHMM})|^$")
    end: str | None = Field(None, pattern=f"({HHMM})|^$")
    description: str | None = Field(None, max_length=2000)
    captured_at: datetime | None = None


class StatusIn(BaseModel):
    status: str = Field(..., pattern="^(planned|done|skipped|cancelled)$")
    note: str | None = Field(None, max_length=500)
    captured_at: datetime | None = None


class SubmitIn(BaseModel):
    captured_at: datetime | None = None


def _company(user: dict) -> str | None:
    return next((c for c in user.get("company_ids") or [] if c != "*"), None)


async def _check_day(d: date, at: datetime, days_ahead: int):
    today = at.astimezone(TZ).date()
    if d < today:
        raise HTTPException(422, "That day has passed. Plan today or a day ahead.")
    if d > local_today() + timedelta(days=days_ahead):
        raise HTTPException(422, f"Plan at most {days_ahead} days ahead.")


async def _customer(code: str | None, user: dict) -> dict | None:
    if not code:
        return None
    c = await db.customers.find_one({"code": code, **scope_filter(user)}, {"code": 1, "name": 1, "company_id": 1, "country": 1})
    if not c:
        raise HTTPException(404, "Customer not found")
    return c


def _check_times(start: str | None, end: str | None):
    if start and end and end < start:
        raise HTTPException(422, "The end time is before the start time.")


async def _mine(eid: str, user: dict) -> dict:
    e = await db.itinerary.find_one({"_id": eid, "user_id": user["_id"]})
    if not e:
        raise HTTPException(404, "Itinerary item not found")
    return e


async def _after_submit(e: dict, user: dict, what: str, at: datetime) -> dict:
    """A change to a day already submitted is kept on the entry and counted on the day."""
    day = await svc.day_doc(user["_id"], date.fromisoformat(e["date"]))
    if not (day and day.get("submitted_at")):
        return {}
    await db.itinerary_days.update_one({"_id": day["_id"]}, {"$inc": {"updated_after_submit": 1}, "$set": {"updated_at": at}})
    return {"$push": {"history": {"at": at, "by": actor(user), "what": what}}}


def _planned_at(d: date, start: str | None) -> datetime:
    hh, mm = (start or "09:00").split(":")
    return datetime.combine(d, time(int(hh), int(mm)), TZ)


@router.get("")
async def my_day(user: dict = Depends(current_user), day: date | None = Query(None, alias="date")):
    d = day or local_today()
    rule = await sop_rule()
    doc = await svc.day_doc(user["_id"], d)
    items = await svc.day_items(user["_id"], d)
    return {"date": d.isoformat(), "today": local_today().isoformat(), "editable": d >= local_today(),
            "days_ahead": rule["days_ahead"], "submitted_at": (doc or {}).get("submitted_at"),
            "updated_after_submit": (doc or {}).get("updated_after_submit", 0),
            "can_plan_visits": await can(user, "field", "create"), "items": items,
            "done": sum(1 for i in items if i["done"]), "total": sum(1 for i in items if i["status"] != "cancelled")}


@router.post("")
async def add_entry(body: EntryIn, user: dict = Depends(current_user)):
    occ = await offline.when(body.captured_at, "itinerary")
    rule = await sop_rule()
    await _check_day(body.date, occ.at, rule["days_ahead"])
    _check_times(body.start, body.end)
    cust = await _customer(body.customer_code, user)
    if body.kind == "visit" and not cust:
        raise HTTPException(422, "Pick the customer you are visiting.")
    title = body.title or (f"Visit {cust['name']}" if body.kind == "visit" and cust else None)
    if not title:
        raise HTTPException(422, "Say what you will do.")
    t = now()
    doc = {"_id": new_id("itn"), "user_id": user["_id"], "user": actor(user), "date": body.date.isoformat(), "kind": body.kind,
           "title": title, "customer_code": (cust or {}).get("code"), "customer_name": (cust or {}).get("name"),
           "location": body.location or ((cust or {}).get("name") if body.kind == "visit" else None),
           "lat": body.lat, "lng": body.lng, "start": body.start, "end": body.end, "description": body.description,
           "status": "planned", "visit_id": None, "history": [], "company_id": (cust or {}).get("company_id") or _company(user),
           "department": user.get("department"), "created_at": occ.at, "updated_at": t, **occ.sets()}
    if body.kind == "visit" and cust and await can(user, "field", "create"):  # the visit itself, so check-in ticks it
        from app.modules.field.common import insert_visit
        v = await insert_visit(user, cust, actor(user), _planned_at(body.date, body.start), body.description,
                               source={"type": "itinerary", "id": doc["_id"]})
        doc["visit_id"] = v["_id"]
    hist = await _after_submit(doc, user, f"Added {title}", occ.at)
    if hist:
        doc["history"] = [hist["$push"]["history"]]
    await db.itinerary.insert_one(doc)
    await audit.log(user, "itinerary.added", "itinerary", doc["_id"], company_id=doc["company_id"])
    await signals.emit("itinerary.changed", user_id=user["_id"])  # P26D Outlook calendar
    return svc.entry_out(doc)


@router.patch("/{eid}")
async def edit_entry(eid: str, body: EntryPatch, user: dict = Depends(current_user)):
    e = await _mine(eid, user)
    occ = await offline.when(body.captured_at, "itinerary")
    sets: dict = {}
    data = body.model_dump(exclude_unset=True, exclude={"captured_at"})
    if "date" in data and data["date"]:
        rule = await sop_rule()
        await _check_day(data["date"], occ.at, rule["days_ahead"])
        sets["date"] = data["date"].isoformat()
    elif date.fromisoformat(e["date"]) < occ.at.astimezone(TZ).date():
        raise HTTPException(422, "That day has passed. You can still tick or skip its items.")
    for k in ("title", "location", "description", "lat", "lng", "kind"):
        if k in data:
            sets[k] = (data[k].strip() or None) if isinstance(data[k], str) else data[k]
    for k in ("start", "end"):
        if k in data:
            sets[k] = data[k] or None
    _check_times(sets.get("start", e.get("start")), sets.get("end", e.get("end")))
    if "customer_code" in data:
        cust = await _customer(data["customer_code"], user)
        sets.update(customer_code=(cust or {}).get("code"), customer_name=(cust or {}).get("name"))
    if sets.get("kind", e["kind"]) == "visit" and not sets.get("customer_code", e.get("customer_code")):
        raise HTTPException(422, "Pick the customer you are visiting.")
    if "title" in sets and not sets["title"]:
        raise HTTPException(422, "Say what you will do.")
    if not sets:
        return svc.entry_out(e)
    sets["updated_at"] = now()
    changed = ", ".join(k.replace("_", " ") for k in sets if k not in ("updated_at", "customer_name"))
    upd = {"$set": sets, **await _after_submit({**e, **sets}, user, f"Changed {changed}", occ.at)}
    await db.itinerary.update_one({"_id": eid}, upd)
    if e.get("visit_id"):  # P25 (FLOW2-8): the planned visit follows the plan row
        vset: dict = {}
        vupd: dict = {}
        if {"date", "start"} & set(sets):
            new_day = date.fromisoformat(sets.get("date", e["date"]))
            vset["planned_at"] = _planned_at(new_day, sets.get("start", e.get("start")))
            vupd["$unset"] = {"reminded_at": ""}  # remind again at the new time
        if "customer_code" in sets:
            vset.update(customer_code=sets["customer_code"], customer_name=sets.get("customer_name"))
        if sets.get("kind") and sets["kind"] != "visit":
            vset.update(status="cancelled", cancel_reason="No longer a visit on the itinerary", cancelled_at=now(),
                        cancelled_by=actor(user))
        if vset:
            await db.visits.update_one({"_id": e["visit_id"], "status": "planned"}, {"$set": {**vset, "updated_at": now()}, **vupd})
    await audit.log(user, "itinerary.changed", "itinerary", eid, company_id=e.get("company_id"), after={"fields": changed})
    await signals.emit("itinerary.changed", user_id=user["_id"])
    return svc.entry_out(await db.itinerary.find_one({"_id": eid}))


@router.post("/{eid}/status")
async def set_status(eid: str, body: StatusIn, user: dict = Depends(current_user)):
    """Tick (done), skip, cancel or put back. Ticking works on past days too; it keeps the time it was done."""
    e = await _mine(eid, user)
    occ = await offline.when(body.captured_at, "itinerary_status")
    sets = {"status": body.status, "updated_at": now(), "status_note": (body.note or "").strip() or None,
            "done_at": occ.at if body.status == "done" else None}
    words = {"done": "Ticked", "skipped": "Skipped", "cancelled": "Cancelled", "planned": "Put back"}[body.status]
    upd = {"$set": {**sets, **occ.sets("status_")}, **await _after_submit(e, user, f"{words} {e['title']}", occ.at)}
    await db.itinerary.update_one({"_id": eid}, upd)
    if body.status in ("cancelled", "skipped") and e.get("visit_id"):  # a dropped plan cancels the visit nobody checked in to
        await db.visits.update_one({"_id": e["visit_id"], "status": "planned"},
                                   {"$set": {"status": "cancelled", "cancel_reason": body.note or "Taken off the itinerary",
                                             "cancelled_at": now(), "cancelled_by": actor(user), "updated_at": now()}})
    if body.status == "planned" and e.get("visit_id"):  # put back: the visit we cancelled for it comes back too
        await db.visits.update_one({"_id": e["visit_id"], "status": "cancelled", "cancel_reason": {"$in": [
            "Taken off the itinerary", e.get("status_note")]}}, {"$set": {"status": "planned", "updated_at": now()},
                                                                   "$unset": {"cancelled_at": "", "cancelled_by": ""}})
    await audit.log(user, f"itinerary.{body.status}", "itinerary", eid, company_id=e.get("company_id"))
    await signals.emit("itinerary.changed", user_id=user["_id"])
    return svc.entry_out(await db.itinerary.find_one({"_id": eid}))


@router.delete("/{eid}")
async def delete_entry(eid: str, user: dict = Depends(current_user)):
    """Only before the day is submitted; afterwards cancel it, so the change stays visible."""
    e = await _mine(eid, user)
    day = await svc.day_doc(user["_id"], date.fromisoformat(e["date"]))
    if day and day.get("submitted_at"):
        raise HTTPException(409, "This day was submitted. Cancel the item instead, so the change shows.")
    await db.itinerary.delete_one({"_id": eid})
    if e.get("visit_id"):
        await db.visits.delete_one({"_id": e["visit_id"], "status": "planned", "checkin": None})
    await audit.log(user, "itinerary.deleted", "itinerary", eid, company_id=e.get("company_id"))
    await signals.emit("itinerary.changed", user_id=user["_id"])
    return {"ok": True}


@router.post("/days/{day}/submit")
async def submit_day(day: date, body: SubmitIn | None = None, user: dict = Depends(current_user)):
    """Review done: the plan is in. Submitting again later keeps the first time."""
    occ = await offline.when((body or SubmitIn()).captured_at, "itinerary_submit")
    if day < occ.at.astimezone(TZ).date():
        raise HTTPException(422, "That day has passed.")
    items = [i for i in await svc.day_items(user["_id"], day) if i["status"] != "cancelled"]
    if not items:
        raise HTTPException(422, "Add at least one item: a visit, a meeting or an activity.")
    _id = f"{user['_id']}:{day.isoformat()}"
    await db.itinerary_days.update_one(
        {"_id": _id}, {"$setOnInsert": {"user_id": user["_id"], "date": day.isoformat(), "submitted_at": occ.at,
                                        "updated_after_submit": 0, "company_id": _company(user),
                                        "department": user.get("department"), **occ.sets()},
                       "$set": {"items_at_submit": len(items), "updated_at": now()}}, upsert=True)
    doc = await db.itinerary_days.find_one({"_id": _id})
    await audit.log(user, "itinerary.submitted", "itinerary_day", _id, company_id=_company(user))
    return {"date": day.isoformat(), "submitted_at": doc["submitted_at"], "items": len(items)}


@router.get("/eod")
async def end_of_day(user: dict = Depends(current_user)):
    """SOP step 7: what is left before clocking out (soft: the clock-out never waits for it)."""
    rule = await sop_rule()
    f = await svc.facts(user["_id"], local_today())
    rows = svc.eod_items(f, await svc.eod_wanted(user, rule["eod_items"]))
    return {"date": f["date"], "enabled": bool(rule["eod_check"]), "items": rows, "open": sum(1 for r in rows if not r["ok"])}


async def ensure_indexes():
    await db.itinerary.create_index([("user_id", 1), ("date", 1)])
    await db.itinerary.create_index([("company_id", 1), ("date", 1)])
    await db.itinerary_days.create_index([("date", 1), ("company_id", 1)])


# ---------- P23 managers' Day check (did each person's day follow the SOP?) ----------

def _company_filter(user: dict) -> dict:
    companies = [c for c in user.get("company_ids") or [] if c != "*"]
    return {"company_ids": {"$in": companies}} if companies and "*" not in (user.get("company_ids") or []) else {}


async def day_check_departments(user: dict) -> list[str] | None:
    """None: HR, every department. Else the departments this person heads: the `department_heads` rule (P25, FLOW2-12:
    purchasing, logistics and finance heads too), plus their own department for a sales, field or service approver."""
    if await can(user, "hr", "view"):
        return None
    from app.modules.today.team import managed_departments
    deps = set(await managed_departments(user))
    if any([await can(user, m, "approve") for m in ("field", "service", "sales")]) and user.get("department"):
        deps.add(user["department"])
    return sorted(deps)


async def _day_check_scope(user: dict) -> dict | None:
    """Filter on users for the Day check: always the caller's companies (P25, SEC-B2-7), and for heads their
    departments. None: no Day check for this person."""
    deps = await day_check_departments(user)
    if deps is not None and not deps:
        return None
    return {**_company_filter(user), **({"department": {"$in": deps}} if deps is not None else {})}


@router.get("/day-check")
async def day_check(user: dict = Depends(current_user), day: date | None = Query(None, alias="date"),
                    department: str | None = None):
    """One row per person for a day: itinerary submitted (and when, against the clock-in), clocked in and out with
    place and photo, stories, reports, task and deal updates, what was open at clock-out, and the gaps against the SOP."""
    scope = await _day_check_scope(user)
    if scope is None:
        raise HTTPException(403, "Only HR and team managers can open the Day check")
    from app.modules.hr.rules import capture_rule  # late imports: hr and activity import this module's neighbours
    d = day or local_today()
    start, end = svc.day_bounds(d)
    q: dict = {"kind": {"$ne": "customer"}, "active": {"$ne": False}, **scope}
    if department and "department" not in scope:
        q["department"] = department
    # the SOP is for people who clock in: start from employee records, so other logins never crowd people out of the cap
    q["_id"] = {"$in": [u for u in await db.employees.distinct("user_id", {"status": {"$ne": "inactive"}}) if u]}
    people = await db.users.find(q, {"name": 1, "department": 1, "role_ids": 1}).sort("name", 1).to_list(2000)
    ids = [p["_id"] for p in people]
    emps = {e["user_id"]: e["_id"] async for e in db.employees.find({"user_id": {"$in": ids}}, {"user_id": 1})}
    people = [p for p in people if p["_id"] in emps]  # the SOP is for people who clock in
    ids = [p["_id"] for p in people]
    atts = {a["employee_id"]: a async for a in db.attendance.find({"employee_id": {"$in": list(emps.values())}, "date": d.isoformat()})}
    days = {x["user_id"]: x async for x in db.itinerary_days.find({"user_id": {"$in": ids}, "date": d.isoformat()})}
    entries: dict[str, list] = {}
    async for e in db.itinerary.find({"user_id": {"$in": ids}, "date": d.isoformat(), "status": {"$ne": "cancelled"}}, {"user_id": 1, "status": 1}):
        entries.setdefault(e["user_id"], []).append(e["status"])
    posts = {(r["_id"]["a"], r["_id"]["r"]): r["n"] async for r in db.activity.aggregate([
        {"$match": {"actor.id": {"$in": ids}, "kind": "story", "at": {"$gte": start, "$lt": end}}},
        {"$group": {"_id": {"a": "$actor.id", "r": {"$cond": [{"$ifNull": ["$report", False]}, 1, 0]}}, "n": {"$sum": 1}}}])}
    tasks = {r["_id"]: r["n"] async for r in db.tasks.aggregate([
        {"$match": {"assigned_to.id": {"$in": ids}, "updated_at": {"$gte": start, "$lt": end}}},
        {"$group": {"_id": "$assigned_to.id", "n": {"$sum": 1}}}])}
    deals = {r["_id"]: r["n"] async for r in db.opportunities.aggregate([
        {"$match": {"owner.id": {"$in": ids}, "updated_at": {"$gte": start, "$lt": end}}},
        {"$group": {"_id": "$owner.id", "n": {"$sum": 1}}}])}
    photo_roles = set((await capture_rule())["photo_required_roles"])
    from app.modules.hr.common import attendance_policy
    work_day = d.weekday() in (await attendance_policy()).get("work_days", [0, 1, 2, 3, 4])
    rows = []
    for p in people:
        a = atts.get(emps[p["_id"]]) or {}
        plan = days.get(p["_id"])
        sub = plan.get("submitted_at") if plan else None
        tin, tout = a.get("time_in"), a.get("time_out")
        st = entries.get(p["_id"], [])
        stories, reports = posts.get((p["_id"], 0), 0), posts.get((p["_id"], 1), 0)
        field_role = bool(set(p.get("role_ids") or []) & photo_roles)
        gaps = []
        day_off = not work_day and not tin and not sub
        if a.get("status") != "leave" and not day_off:
            if not sub:
                gaps.append("No itinerary submitted")
            elif tin and sub.replace(tzinfo=None) > tin.replace(tzinfo=None):
                gaps.append("Itinerary submitted after clocking in")
            if not tin:
                gaps.append("Not clocked in")
            elif field_role and not a.get("clock_in_photo"):
                gaps.append("No clock-in photo")
            if tin and not stories and not reports:
                gaps.append("No story or report")
            if tin and not tout:
                gaps.append("Not clocked out" if d < local_today() else "Still clocked in")
            if tout and (a.get("clock_out_eod") or {}).get("open"):
                gaps.append("Clocked out with open items")
        geo_in, geo_out = a.get("clock_in_geo") or {}, a.get("clock_out_geo") or {}
        rows.append({"user_id": p["_id"], "name": p.get("name"), "department": p.get("department"), "on_leave": a.get("status") == "leave",
                     "day_off": day_off,
                     "attendance_id": a.get("_id"),
                     "itinerary": {"submitted_at": sub, "items": len(st), "open": st.count("planned"),
                                   "changed_after": (plan or {}).get("updated_after_submit", 0)},
                     "clock_in": {"at": tin, "place": geo_in.get("place"), "photo": bool(a.get("clock_in_photo")),
                                  "flags": a.get("clock_in_flags") or []} if tin else None,
                     "clock_out": {"at": tout, "place": geo_out.get("place"), "photo": bool(a.get("clock_out_photo")),
                                   "open": (a.get("clock_out_eod") or {}).get("open") or [], "flags": a.get("clock_out_flags") or []} if tout else None,
                     "stories": stories, "reports": reports, "tasks_updated": tasks.get(p["_id"], 0),
                     "deals_updated": deals.get(p["_id"], 0), "gaps": gaps})
    rows.sort(key=lambda r: (-len(r["gaps"]), (r["name"] or "").lower()))
    return {"date": d.isoformat(), "scope": "department" if "department" in scope else "company", "rows": rows,
            "work_day": work_day,
            "counts": {"people": len(rows), "followed": sum(1 for r in rows if not r["gaps"] and not r["on_leave"] and not r["day_off"]),
                       "with_gaps": sum(1 for r in rows if r["gaps"])}}


@router.get("/day-check/{uid}")
async def day_timeline(uid: str, user: dict = Depends(current_user), day: date | None = Query(None, alias="date")):
    """One person's day in order: plan submitted, itinerary changes and ticks, clock in and out, posts."""
    scope = await _day_check_scope(user)
    if scope is None and uid != user["_id"]:
        raise HTTPException(403, "Only HR and team managers can open someone's day")
    person = await db.users.find_one({"_id": uid, **(scope if scope is not None else _company_filter(user))},
                                     {"name": 1, "department": 1})
    if not person:
        raise HTTPException(404, "Person not found")
    d = day or local_today()
    start, end = svc.day_bounds(d)
    ev: list[dict] = []
    plan = await svc.day_doc(uid, d)
    if plan and plan.get("submitted_at"):
        ev.append({"at": plan["submitted_at"], "kind": "plan", "text": f"Submitted the itinerary ({plan.get('items_at_submit', 0)} items)"})
    async for e in db.itinerary.find({"user_id": uid, "date": d.isoformat()}):
        if e.get("done_at"):
            ev.append({"at": e["done_at"], "kind": "plan", "text": f"Ticked {e['title']}"})
        for h in e.get("history") or []:
            ev.append({"at": h["at"], "kind": "plan", "text": h["what"]})
    emp = await db.employees.find_one({"user_id": uid}, {"_id": 1})
    a = await db.attendance.find_one({"employee_id": emp["_id"], "date": d.isoformat()}) if emp else None
    for k, label in (("in", "Clocked in"), ("out", "Clocked out")):
        t = (a or {}).get(f"time_{k}")
        if t:
            place = ((a or {}).get(f"clock_{k}_geo") or {}).get("place")
            ev.append({"at": t, "kind": "clock", "text": f"{label}{f', {place}' if place else ''}",
                       "photo": bool((a or {}).get(f"clock_{k}_photo")), "attendance_id": a["_id"], "which": k})
    async for p in db.activity.find({"actor.id": uid, "at": {"$gte": start, "$lt": end}, "kind": {"$ne": "clock"}}).sort("at", 1).limit(200):
        text = p.get("title") or ((p.get("report") or {}).get("label") and f"Filed {p['report']['label']}") or (p.get("body") or "")[:120] or "Posted"
        ev.append({"at": p["at"], "kind": p["kind"], "text": text, "post_id": p["_id"], "customer": p.get("customer_name"),
                   "place": (p.get("geo") or {}).get("place")})
    ev.sort(key=lambda x: x["at"].replace(tzinfo=None) if hasattr(x["at"], "replace") else x["at"])
    return {"date": d.isoformat(), "person": {"id": uid, "name": person.get("name"), "department": person.get("department")}, "events": ev}
