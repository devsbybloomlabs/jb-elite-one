"""/api/itinerary: the daily itinerary of JB Elite's SOP JBE-ADM-008 step 1 (P23), and the end-of-day check of step 7.

Every staff user plans their own day: customer visits, meetings and other activities with a place, a time and a
description, then reviews and submits it (before clocking in, when rule `sop_day.itinerary_first` is "nudge"). Changes
after submitting are allowed and kept in the entry's `history`, so managers can see what moved. Planned field visits and
tasks due that day show in the same list (they are edited where they live)."""

from datetime import date, datetime, time, timedelta

Day = date  # the models below have a field called date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.core import audit, offline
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
    if e.get("visit_id") and ({"date", "start"} & set(sets)):  # the planned visit moves with it
        new_day = date.fromisoformat(sets.get("date", e["date"]))
        await db.visits.update_one({"_id": e["visit_id"], "status": "planned"},
                                   {"$set": {"planned_at": _planned_at(new_day, sets.get("start", e.get("start"))), "updated_at": now()}})
    await audit.log(user, "itinerary.changed", "itinerary", eid, company_id=e.get("company_id"), after={"fields": changed})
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
    if body.status == "cancelled" and e.get("visit_id"):  # a cancelled plan cancels the visit nobody checked in to
        await db.visits.update_one({"_id": e["visit_id"], "status": "planned"},
                                   {"$set": {"status": "cancelled", "cancel_reason": body.note or "Taken off the itinerary",
                                             "cancelled_at": now(), "cancelled_by": actor(user), "updated_at": now()}})
    await audit.log(user, f"itinerary.{body.status}", "itinerary", eid, company_id=e.get("company_id"))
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
    rows = svc.eod_items(f, rule["eod_items"])
    return {"date": f["date"], "enabled": bool(rule["eod_check"]), "items": rows, "open": sum(1 for r in rows if not r["ok"])}


async def ensure_indexes():
    await db.itinerary.create_index([("user_id", 1), ("date", 1)])
    await db.itinerary.create_index([("company_id", 1), ("date", 1)])
    await db.itinerary_days.create_index([("date", 1), ("company_id", 1)])
