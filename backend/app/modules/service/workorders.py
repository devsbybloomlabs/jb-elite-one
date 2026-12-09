"""SVC-05 work orders and scheduling: repair, PM and install jobs booked for an engineer, the week schedule, and the
engineer's GPS check-in with an arrival photo (same accuracy slack as field visits). Engineers only see their own."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core import audit, files, offline, seq
from app.core.dates import local_today, TZ
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, out, page, search
from app.modules.field.common import distance_m
from app.modules.sales import customers
from app.modules.service.common import OPEN_STATUSES, WO_OPEN, WO_STATUSES, engineers, is_manager
from app.modules.service.rules import DEFAULT_CHECKIN_RADIUS_M
from app.modules.service.text import invalid, stripped
from app.rules import get

router = APIRouter()
TYPES = ("repair", "pm", "install")
PHOTO_TYPES = {"image/png", "image/jpeg", "image/webp", "image/heic"}


def fmt_distance(m: float) -> str:
    """Metres under 1 km ("850 m"), kilometres above ("25 km", "2.4 km"), as the web and mobile apps show them."""
    if round(m) < 1000:
        return f"{round(m)} m"
    return f"{m / 1000:.1f} km" if m < 10_000 else f"{m / 1000:.0f} km"


MAX_ACCURACY_SLACK_M = 100  # most a poor GPS fix can add to the check-in radius
MAX_PIN_ACCURACY_M = 150  # a fix vaguer than this never sets a customer's map pin (as for field visits)
MAX_DAYS = 62
MAX_SPAN_DAYS = 14   # longest a single work order may run
MAX_REACH_DAYS = 365  # how far back or ahead a work order may be scheduled


def utc(v: datetime) -> datetime:
    """Naive datetimes from the browser are local (company timezone)."""
    return (v.replace(tzinfo=TZ) if v.tzinfo is None else v).astimezone(ZoneInfo("UTC"))


def local_day(v: datetime) -> str:
    return v.astimezone(TZ).date().isoformat()


class WorkOrderIn(BaseModel):
    ticket_id: str | None = None
    pm_schedule_id: str | None = None
    customer_code: str | None = None   # install jobs without a ticket
    serial_no: str | None = None
    type: str = Field("repair", pattern="^(repair|pm|install)$")
    engineer_id: str
    scheduled_start: datetime
    scheduled_end: datetime | None = None
    notes: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _check(self):
        if not (self.ticket_id or self.pm_schedule_id or (self.type == "install" and self.customer_code)):
            raise invalid("Give a ticket, a PM schedule or (for an install) a customer")
        if self.type == "pm" and not (self.pm_schedule_id or self.ticket_id):
            raise invalid("A PM work order needs a PM schedule")
        return self


class WorkOrderPatch(BaseModel):
    engineer_id: str | None = None
    scheduled_start: datetime | None = None
    scheduled_end: datetime | None = None
    notes: str | None = Field(None, max_length=2000)


class ReasonIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason", mode="before")
    @classmethod
    def _strip(cls, v):
        return stripped(v, name="Reason", min_len=3)


def wo_filter(user: dict) -> dict:
    q = dict(scope_filter(user))
    if not is_manager(user):
        q["engineer.id"] = user["_id"]
    return q


async def get_wo(wid: str, user: dict) -> dict:
    wo = await db.work_orders.find_one({"_id": wid, **wo_filter(user)})
    if not wo:
        raise HTTPException(404, "Work order not found")
    return wo


async def pick_engineer(engineer_id: str, company_id: str) -> dict:
    eng = next((e for e in await engineers(company_id) if e["_id"] == engineer_id), None)
    if not eng:
        raise HTTPException(400, "That engineer doesn't cover this customer's company")
    return eng


def _window(start: datetime, end: datetime | None, hours: int = 4) -> tuple[datetime, datetime]:
    s = utc(start)
    e = utc(end) if end else s + timedelta(hours=hours)
    if e <= s:
        raise HTTPException(400, "The end must be after the start")
    if e - s > timedelta(days=MAX_SPAN_DAYS):
        raise HTTPException(400, f"A work order can span at most {MAX_SPAN_DAYS} days")
    n = now()
    if s < n - timedelta(days=MAX_REACH_DAYS) or s > n + timedelta(days=MAX_REACH_DAYS):
        raise HTTPException(400, "Schedule the work order within a year of today")
    return s, e


async def create_work_order(by: dict, *, type: str, engineer: dict, start: datetime, end: datetime,
                            ticket: dict | None = None, pm: dict | None = None, customer: dict | None = None,
                            serial_no: str | None = None, notes: str | None = None, seed: str | None = None,
                            status: str = "scheduled", quiet: bool = False) -> dict:
    src = ticket or pm or {}
    company_id = src.get("company_id") or (customer or {}).get("company_id")
    serial = serial_no or src.get("serial_no")
    model = (src.get("machine") or {}).get("model") or src.get("model")
    if serial and not model:
        eq = await db.installed_equipment.find_one({"serial_no": serial}, {"model": 1})
        model = (eq or {}).get("model")
    t = now()
    doc = {"_id": new_id("wo"), "number": await seq.next_number("WO", company_id), "type": type, "status": status,
           "company_id": company_id, "ticket_id": (ticket or {}).get("_id"), "ticket_number": (ticket or {}).get("number"),
           "pm_schedule_id": (pm or {}).get("_id"),
           "customer_code": src.get("customer_code") or (customer or {}).get("code"),
           "customer_name": src.get("customer_name") or (customer or {}).get("name"),
           "serial_no": serial, "model": model, "subject": (ticket or {}).get("subject") or
           (f"Preventive maintenance {serial}" if type == "pm" else f"Installation {serial or ''}".strip()),
           "engineer": actor(engineer), "scheduled_start": start, "scheduled_end": end, "notes": notes,
           "checkin": None, "repair_start": None, "repair_end": None, "report_id": None, "completed_at": None,
           "cancelled": None, "created_by": {"id": by["_id"], "name": by.get("name")}, "created_at": t, "updated_at": t}
    if seed:
        doc["seed"] = seed
    await db.work_orders.insert_one(doc)
    if ticket:
        await link_ticket(ticket, doc, by)
    await audit.log(by, "work_order.created", "work_order", doc["_id"],
                    after={"number": doc["number"], "type": type, "engineer": engineer.get("name"),
                           "ticket": doc["ticket_number"], "start": start.isoformat()}, company_id=company_id)
    if status == "scheduled" and not quiet:
        await notify(title=f"New job {doc['number']}: {doc['customer_name']}", user_ids=[engineer["_id"]],
                     body=f"{doc['subject']} on {start.astimezone(TZ):%a %d %b %H:%M}",
                     link=f"/service/work-orders/{doc['_id']}", entity="work_order", entity_id=doc["_id"])
    return doc


async def link_ticket(ticket: dict, wo: dict, by: dict):
    """Attach the WO to its ticket; an unassigned ticket goes to the WO engineer (conditional, never steals one)."""
    t = now()
    await db.tickets.update_one({"_id": ticket["_id"]},
                                {"$addToSet": {"work_order_ids": wo["_id"]}, "$unset": {"needs_follow_up": ""},
                                 "$push": {"events": {"at": t, "by": actor(by), "type": "work_order",
                                                      "work_order_id": wo["_id"], "number": wo["number"]}}})
    res = await db.tickets.update_one({"_id": ticket["_id"], "assigned_to": None},
                                      {"$set": {"assigned_to": wo["engineer"], "assigned_at": t}})
    if res.modified_count:
        await db.tickets.update_one({"_id": ticket["_id"], "status": {"$in": ["open", "triaged"]}},
                                    {"$set": {"status": "assigned"}})
        await db.tickets.update_one({"_id": ticket["_id"], "first_response_at": None}, {"$set": {"first_response_at": t}})
        await audit.log(by, "ticket.assigned", "ticket", ticket["_id"], after={"assigned_to": wo["engineer"],
                                                                               "via": wo["number"]},
                        company_id=ticket.get("company_id"))


@router.get("/work-orders")
async def list_work_orders(user: dict = Depends(require("service")), status: str | None = None,
                           engineer_id: str | None = None, type: str | None = None, ticket_id: str | None = None,
                           from_: date | None = Query(None, alias="from"), to: date | None = None,
                           q: str | None = None, open: bool = False,
                           limit: int = Query(200, ge=1, le=1000), skip: int = Query(0, ge=0)):
    f = wo_filter(user)
    if status and status not in WO_STATUSES:
        raise HTTPException(400, f"status must be one of {', '.join(WO_STATUSES)}")
    if status:
        f["status"] = status
    elif open:
        f["status"] = {"$in": list(WO_OPEN)}
    if engineer_id and "engineer.id" not in f:
        f["engineer.id"] = engineer_id
    if type:
        f["type"] = type
    if ticket_id:
        f["ticket_id"] = ticket_id
    if from_ or to:
        rng = {}
        if from_:
            rng["$gte"] = utc(datetime.combine(from_, datetime.min.time()))
        if to:
            rng["$lt"] = utc(datetime.combine(to + timedelta(days=1), datetime.min.time()))
        f["scheduled_start"] = rng
    if q:
        f.update(search(q, "number", "customer_name", "serial_no", "ticket_number", "engineer.name"))
    return await page("work_orders", f, [("scheduled_start", -1)], limit, skip)


@router.post("/work-orders")
async def new_work_order(body: WorkOrderIn, user: dict = Depends(require("service", "create"))):
    manager = is_manager(user)
    if not manager and body.engineer_id != user["_id"]:
        raise HTTPException(403, "Engineers can only book work orders for themselves")
    ticket = pm = customer = None
    if body.ticket_id:
        ticket = await db.tickets.find_one({"_id": body.ticket_id, **scope_filter(user)})
        if not ticket or (not manager and (ticket.get("assigned_to") or {}).get("id") != user["_id"]):
            raise HTTPException(404, "Ticket not found")
        if ticket.get("status") not in OPEN_STATUSES:
            raise HTTPException(409, f"Ticket is {ticket.get('status')}")
    if body.pm_schedule_id:
        pm = await db.pm_schedules.find_one({"_id": body.pm_schedule_id, **scope_filter(user)})
        if not pm:
            raise HTTPException(404, "PM schedule not found")
        if not manager:
            raise HTTPException(403, "Only a service manager can book PM work orders")
    if not ticket and not pm:
        customer = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
        if not customer:
            raise HTTPException(404, "Customer not found")
    if body.serial_no:
        code = (ticket or pm or {}).get("customer_code") or customer["code"]
        if not await db.installed_equipment.find_one({"serial_no": body.serial_no, "customer_code": code}):
            raise HTTPException(400, "That serial number isn't one of this customer's machines")
    company_id = (ticket or pm or customer)["company_id"]
    ensure_company(user, company_id)
    eng = await pick_engineer(body.engineer_id, company_id)
    start, end = _window(body.scheduled_start, body.scheduled_end)
    wo = await create_work_order(user, type=body.type, engineer=eng, start=start, end=end, ticket=ticket, pm=pm,
                                 customer=customer, serial_no=body.serial_no, notes=body.notes)
    if pm:
        await db.pm_schedules.update_one({"_id": pm["_id"], "work_order_id": None},
                                         {"$set": {"work_order_id": wo["_id"], "updated_at": now()}})
    return out(wo)


async def detail(wo: dict) -> dict:
    d = out(wo)
    cust = await db.customers.find_one({"code": wo.get("customer_code")},
                                       {"code": 1, "name": 1, "address": 1, "lat": 1, "lng": 1, "country": 1})
    if cust:
        cust.pop("_id", None)
    d["customer"] = cust
    d["ticket"] = out(await db.tickets.find_one({"_id": wo["ticket_id"]},
                                                {"number": 1, "subject": 1, "status": 1, "priority": 1,
                                                 "assigned_to": 1})) if wo.get("ticket_id") else None
    d["report"] = out(await db.service_reports.find_one({"_id": wo["report_id"]})) if wo.get("report_id") else None
    d["machine"] = out(await db.installed_equipment.find_one({"serial_no": wo["serial_no"]},
                                                             {"serial_no": 1, "model": 1, "site": 1, "install_date": 1,
                                                              "warranty_end": 1})) if wo.get("serial_no") else None
    return d


@router.get("/work-orders/{wid}")
async def get_work_order(wid: str, user: dict = Depends(require("service"))):
    return await detail(await get_wo(wid, user))


@router.patch("/work-orders/{wid}")
async def update_work_order(wid: str, body: WorkOrderPatch, user: dict = Depends(require("service", "edit"))):
    """Reschedule or hand to another engineer (managers, while still scheduled)."""
    if not is_manager(user):
        raise HTTPException(403, "Only a service manager can reschedule work orders")
    wo = await get_wo(wid, user)
    if wo["status"] != "scheduled":
        raise HTTPException(409, f"Work order is {wo['status'].replace('_', ' ')}")
    upd = {}
    if body.scheduled_start or body.scheduled_end:
        s, e = _window(body.scheduled_start or wo["scheduled_start"],
                       body.scheduled_end or (None if body.scheduled_start else wo["scheduled_end"]))
        upd.update(scheduled_start=s, scheduled_end=e)
    if body.engineer_id and body.engineer_id != wo["engineer"]["id"]:
        upd["engineer"] = actor(await pick_engineer(body.engineer_id, wo["company_id"]))
    if body.notes is not None:
        upd["notes"] = body.notes
    if not upd:
        return await detail(wo)
    upd["updated_at"] = now()
    res = await db.work_orders.update_one({"_id": wid, "status": "scheduled"}, {"$set": upd})
    if not res.modified_count:
        raise HTTPException(409, "Work order changed meanwhile; reload it")
    before = {k: wo.get(k) for k in upd if k != "updated_at"}
    await audit.log(user, "work_order.updated", "work_order", wid, before=before,
                    after={k: v for k, v in upd.items() if k != "updated_at"}, company_id=wo["company_id"])
    if "engineer" in upd and wo.get("ticket_id"):
        # the ticket follows its job to the new engineer, unless someone else already owns the ticket
        tr = await db.tickets.update_one(
            {"_id": wo["ticket_id"], "assigned_to.id": wo["engineer"]["id"], "status": {"$in": list(OPEN_STATUSES)}},
            {"$set": {"assigned_to": upd["engineer"], "assigned_at": upd["updated_at"], "updated_at": upd["updated_at"]},
             "$push": {"events": {"at": upd["updated_at"], "by": actor(user), "type": "assigned",
                                  "engineer": upd["engineer"], "previous": wo["engineer"]["id"],
                                  "via": wo["number"]}}})
        if tr.modified_count:
            await audit.log(user, "ticket.assigned", "ticket", wo["ticket_id"], before={"assigned_to": wo["engineer"]},
                            after={"assigned_to": upd["engineer"], "via": wo["number"]}, company_id=wo["company_id"])
    if "engineer" in upd:
        await notify(title=f"Job {wo['number']} moved to {upd['engineer']['name']}", user_ids=[wo["engineer"]["id"]],
                     body=f"{wo['customer_name']}: {wo.get('subject') or ''}"[:300],
                     link=f"/service/work-orders/{wid}", entity="work_order", entity_id=wid)
    if "engineer" in upd or "scheduled_start" in upd:
        eng = upd.get("engineer") or wo["engineer"]
        start = upd.get("scheduled_start") or wo["scheduled_start"]
        await notify(title=f"Job {wo['number']} {'assigned to you' if 'engineer' in upd else 'rescheduled'}",
                     user_ids=[eng["id"]], body=f"{wo['customer_name']} on {start.astimezone(TZ):%a %d %b %H:%M}",
                     link=f"/service/work-orders/{wid}", entity="work_order", entity_id=wid)
    return await detail(await db.work_orders.find_one({"_id": wid}))


@router.post("/work-orders/{wid}/en-route")
async def en_route(wid: str, user: dict = Depends(require("service", "edit"))):
    wo = await get_wo(wid, user)
    if wo["engineer"]["id"] != user["_id"]:
        raise HTTPException(403, f"Only {wo['engineer']['name']} can update this job")
    res = await db.work_orders.update_one({"_id": wid, "status": "scheduled"},
                                          {"$set": {"status": "en_route", "en_route_at": now(), "updated_at": now()}})
    if not res.modified_count:
        raise HTTPException(409, f"Work order is {wo['status'].replace('_', ' ')}")
    await audit.log(user, "work_order.en_route", "work_order", wid, company_id=wo["company_id"])
    return await detail(await db.work_orders.find_one({"_id": wid}))


@router.post("/work-orders/{wid}/cancel")
async def cancel_work_order(wid: str, body: ReasonIn, user: dict = Depends(require("service", "edit"))):
    if not is_manager(user):
        raise HTTPException(403, "Only a service manager can cancel work orders")
    wo = await get_wo(wid, user)
    t = now()
    res = await db.work_orders.update_one({"_id": wid, "status": {"$in": ["scheduled", "en_route"]}},
                                          {"$set": {"status": "cancelled", "updated_at": t,
                                                    "cancelled": {"at": t, "by": actor(user), "reason": body.reason}}})
    if not res.modified_count:
        raise HTTPException(409, f"A {wo['status'].replace('_', ' ')} work order can't be cancelled")
    if wo.get("pm_schedule_id"):
        await db.pm_schedules.update_one({"_id": wo["pm_schedule_id"], "work_order_id": wid},
                                         {"$set": {"work_order_id": None, "updated_at": t}})
    await audit.log(user, "work_order.cancelled", "work_order", wid, reason=body.reason, company_id=wo["company_id"])
    await notify(title=f"Job {wo['number']} cancelled", user_ids=[wo["engineer"]["id"]], body=body.reason,
                 link=f"/service/work-orders/{wid}", entity="work_order", entity_id=wid)
    return await detail(await db.work_orders.find_one({"_id": wid}))


async def cancel_for_ticket(ticket: dict, by: dict, reason: str, keep: str | None = None) -> list[str]:
    """Cancel a ticket's open work orders (each one conditional on still being open) and tell their engineers."""
    t = now()
    done = []
    async for wo in db.work_orders.find({"ticket_id": ticket["_id"], "status": {"$in": list(WO_OPEN)},
                                         **({"_id": {"$ne": keep}} if keep else {})}):
        res = await db.work_orders.update_one(
            {"_id": wo["_id"], "status": {"$in": list(WO_OPEN)}, "report_id": None},
            {"$set": {"status": "cancelled", "updated_at": t,
                      "cancelled": {"at": t, "by": actor(by), "reason": reason}}})
        if not res.modified_count:
            continue
        done.append(wo["number"])
        if wo.get("pm_schedule_id"):
            await db.pm_schedules.update_one({"_id": wo["pm_schedule_id"], "work_order_id": wo["_id"]},
                                             {"$set": {"work_order_id": None, "updated_at": t}})
        await audit.log(by, "work_order.cancelled", "work_order", wo["_id"], reason=reason, company_id=wo["company_id"])
        if wo["engineer"]["id"] != by.get("_id"):
            await notify(title=f"Job {wo['number']} cancelled", user_ids=[wo["engineer"]["id"]], body=reason,
                         link=f"/service/work-orders/{wo['_id']}", entity="work_order", entity_id=wo["_id"])
    return done


async def ticket_still_open(wo: dict):
    """A job on a cancelled or closed ticket can't go on (check-in, report)."""
    if not wo.get("ticket_id"):
        return
    tk = await db.tickets.find_one({"_id": wo["ticket_id"]}, {"status": 1})
    if tk and tk.get("status") in ("cancelled", "closed"):
        raise HTTPException(409, f"Ticket {wo.get('ticket_number') or ''} is {tk['status']}".replace("  ", " "))


async def _keep_wo_conflict(wo: dict, user: dict, occ, why: str, extra: dict | None = None) -> dict:
    """P20: an offline check-in that no longer fits (already on site, cancelled, ticket closed): keep it as a note on
    the work order and for the service manager, answer 200 with `conflict` so the sender's outbox can say why."""
    note = {"action": "check_in", "by": actor(user), "at": occ.at, "offline": occ.stamp("conflict"), "reason": why,
            "kept_at": now(), **(extra or {})}
    await db.work_orders.update_one({"_id": wo["_id"]}, {"$push": {"offline_notes": note}})
    await audit.log(user, "work_order.check_in_conflict", "work_order", wo["_id"], company_id=wo["company_id"], reason=why)
    await offline.review(occ, user, module="service", entity="work_order", entity_id=wo["_id"],
                         summary=f"{user.get('name')}'s offline check-in on {wo.get('number')} needs a look",
                         link="/service/work-orders", company_id=wo["company_id"], conflict=why)
    return {**await detail(await db.work_orders.find_one({"_id": wo["_id"]})),
            "conflict": why[:1].upper() + why[1:] + ". The check-in was kept as a note on the work order.",
            "offline": note["offline"]}


@router.post("/work-orders/{wid}/check-in")
async def check_in(wid: str, photo: UploadFile = File(...), lat: float = Form(..., ge=-90, le=90),
                   lng: float = Form(..., ge=-180, le=180), accuracy_m: float | None = Form(None, ge=0),
                   captured_at: str | None = Form(None), user: dict = Depends(require("service", "edit"))):
    """SVC-05: arrival photo and GPS position. Outside the radius is allowed but flagged (as for field visits).
    P20: `captured_at` is when the engineer arrived, if the check-in waited offline."""
    wo = await get_wo(wid, user)
    if wo["engineer"]["id"] != user["_id"]:
        raise HTTPException(403, f"Only {wo['engineer']['name']} can check in on this job")
    return await do_check_in(wo, user, photo, lat, lng, accuracy_m, await offline.when(captured_at, "wo_check_in"))


async def do_check_in(wo: dict, user: dict, photo, lat: float, lng: float, accuracy_m: float | None, occ) -> dict:
    """Check in at `occ.at`. `photo` is an UploadFile, or None for a queued check-in sent in a sync batch (kept,
    flagged `no_photo`)."""
    wid = wo["_id"]
    geo_extra = {"lat": lat, "lng": lng, "accuracy_m": accuracy_m}
    if wo["status"] not in ("scheduled", "en_route"):
        if occ.offline:
            return await _keep_wo_conflict(wo, user, occ, "the job was already checked in" if wo.get("checkin")
                                           else f"the work order was {wo['status'].replace('_', ' ')}", geo_extra)
        raise HTTPException(409, "Already checked in" if wo.get("checkin") else f"Work order is {wo['status']}")
    try:
        await ticket_still_open(wo)
    except HTTPException as e:
        if not occ.offline:
            raise
        return await _keep_wo_conflict(wo, user, occ, str(e.detail)[:1].lower() + str(e.detail)[1:], geo_extra)
    cust = await db.customers.find_one({"code": wo["customer_code"]}, {"lat": 1, "lng": 1})
    radius = int(await get("service_checkin_radius_m", DEFAULT_CHECKIN_RADIUS_M) or DEFAULT_CHECKIN_RADIUS_M)
    # GPS accuracy widens the radius only a little, so a vague (or spoofed) fix can't count as on site
    slack = min(accuracy_m or 0, MAX_ACCURACY_SLACK_M)
    low_accuracy = accuracy_m is not None and accuracy_m > MAX_PIN_ACCURACY_M
    has_pin = bool(cust and cust.get("lat") is not None and cust.get("lng") is not None)
    if has_pin:
        dist = round(distance_m(lat, lng, cust["lat"], cust["lng"]))
        in_radius = dist <= radius + slack
    else:
        dist, in_radius = None, None
    ref = None
    if photo is not None:
        ref = await files.save(photo, user=user, module="service", entity="work_order", entity_id=wid,
                               kind="arrival_photo", company_id=wo["company_id"], allowed=PHOTO_TYPES)
    t = occ.at
    pin_set = bool(cust) and not has_pin and not low_accuracy
    # SVC-05: outside the radius is allowed but flagged; the warning goes back to the web and mobile apps
    warning = (f"You checked in {fmt_distance(dist)} from the customer's location, outside the {fmt_distance(radius)} "
               "check-in radius. "
               "The check-in is flagged for your manager.") if in_radius is False else None
    checkin = {"at": t, "lat": lat, "lng": lng, "accuracy_m": accuracy_m, "distance_m": dist, "in_radius": in_radius,
               "radius_m": radius, "photo": ref, "pin_set": pin_set, "low_accuracy": low_accuracy, "warning": warning,
               **({"no_photo": True} if ref is None else {})}
    res = await db.work_orders.update_one({"_id": wid, "status": {"$in": ["scheduled", "en_route"]}},
                                          {"$set": {"checkin": checkin, "status": "on_site", "repair_start": t,
                                                    "updated_at": occ.received_at, **occ.sets("checkin_")}})
    if not res.modified_count:
        if occ.offline:
            return await _keep_wo_conflict(await db.work_orders.find_one({"_id": wid}) or wo, user, occ,
                                           "the job was already checked in", geo_extra)
        raise HTTPException(409, "Already checked in")
    if pin_set:  # no pin yet: the first accurate on-site check-in places the customer on the map
        await customers.set_pin_if_missing(wo["customer_code"], lat, lng, "service_checkin")
    await db.engineer_positions.insert_one({"_id": new_id("pos"), "user_id": user["_id"], "name": user.get("name"),
                                            "company_id": wo["company_id"], "lat": lat, "lng": lng,
                                            "accuracy_m": accuracy_m, "at": t, "source": "checkin",
                                            "work_order_id": wid})
    if wo.get("ticket_id"):
        tid = wo["ticket_id"]
        res = await db.tickets.update_one({"_id": tid, "status": {"$in": ["open", "triaged", "assigned", "on_hold"]}},
                                          {"$set": {"status": "in_progress"},
                                           "$push": {"events": {"at": t, "by": actor(user), "type": "checked_in",
                                                                "work_order_id": wid, "in_radius": in_radius}}})
        await db.tickets.update_one({"_id": tid, "started_at": None}, {"$set": {"started_at": t}})
        await db.tickets.update_one({"_id": tid, "first_response_at": None}, {"$set": {"first_response_at": t}})
    await audit.log(user, "work_order.checked_in", "work_order", wid,
                    after={k: checkin[k] for k in ("lat", "lng", "distance_m", "in_radius")}, company_id=wo["company_id"])
    await offline.review(occ, user, module="service", entity="work_order", entity_id=wid,
                         summary=f"{user.get('name')}'s check-in on {wo.get('number')} was sent offline",
                         link="/service/work-orders", company_id=wo["company_id"])
    res = await detail(await db.work_orders.find_one({"_id": wid}))
    return {**res, "offline": occ.stamp()} if occ.stamp() else res


@router.get("/schedule")
async def schedule(user: dict = Depends(require("service")), from_: date | None = Query(None, alias="from"),
                   to: date | None = None, engineer_id: str | None = None, company_id: str | None = None,
                   include_cancelled: bool = False):
    """SVC-05: one row per engineer per day with that day's work orders and booked hours."""
    start = from_ or (local_today() - timedelta(days=local_today().weekday()))
    end = to or (start + timedelta(days=6))
    if end < start or (end - start).days > MAX_DAYS:
        raise HTTPException(400, f"Pick a range of 1-{MAX_DAYS} days")
    f = wo_filter(user)
    if engineer_id and "engineer.id" not in f:
        f["engineer.id"] = engineer_id
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if not include_cancelled:
        f["status"] = {"$ne": "cancelled"}
    f["scheduled_start"] = {"$gte": utc(datetime.combine(start, datetime.min.time())),
                            "$lt": utc(datetime.combine(end + timedelta(days=1), datetime.min.time()))}
    days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    rows: dict[tuple, dict] = {}
    async for wo in db.work_orders.find(f).sort("scheduled_start", 1):
        key = (wo["engineer"]["id"], local_day(wo["scheduled_start"]))
        row = rows.setdefault(key, {"engineer_id": key[0], "engineer_name": wo["engineer"]["name"], "date": key[1],
                                    "work_orders": [], "booked_hours": 0.0})
        row["work_orders"].append({k: wo.get(k) for k in ("number", "type", "status", "customer_name", "serial_no",
                                                          "ticket_number", "scheduled_start", "scheduled_end")}
                                  | {"id": wo["_id"]})
        row["booked_hours"] = round(row["booked_hours"] + (wo["scheduled_end"] - wo["scheduled_start"]).total_seconds()
                                    / 3600, 2)
    if is_manager(user):
        people = [e for e in await engineers(company_id) if not engineer_id or e["_id"] == engineer_id]
        companies = user.get("company_ids") or []
        if "*" not in companies:
            people = [e for e in people if "*" in e.get("company_ids", []) or set(e.get("company_ids", [])) & set(companies)]
    else:
        people = [user]
    eng = {e["_id"]: e.get("name") for e in people}
    for r in rows.values():
        eng.setdefault(r["engineer_id"], r["engineer_name"])
    return {"from": start.isoformat(), "to": end.isoformat(), "days": days,
            "engineers": [{"id": k, "name": v} for k, v in sorted(eng.items(), key=lambda x: x[1] or "")],
            "rows": sorted(rows.values(), key=lambda r: (r["engineer_name"] or "", r["date"]))}
