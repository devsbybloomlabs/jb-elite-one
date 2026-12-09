"""Customer visits: plan, GPS check-in with arrival photo (SAL-07), recording and transcription into minutes
(SAL-08, AI-01 visit summary and next-best actions), and confirmed minutes becoming opportunities, tasks and
forecast signals (SAL-09). The AI only drafts minutes; nothing is created until the rep confirms them."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator

from app.ai import llm, safety, transcribe
from app.core import audit, files, offline, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.activity import service as activity
from app.modules.comms.routing import pick_person
from app.modules.common import AI_USER, actor, ensure_company, out, page, search
from app.modules.geo import place as places
from app.modules.field.common import DEFAULT_RADIUS_M, day_words, distance_m, is_manager, period_start, visit_filter
from app.modules.sales import customers
from app.modules.sales import pricing
from app.modules.sales.pipeline import new_opportunity
from app.rules import get

register(Dataset("visits", "Customer visits", "visits", "field",
                 [("number", "No."), ("customer_name", "Customer"), ("rep.name", "Rep"), ("status", "Status"),
                  ("planned_at", "Planned", "date"), ("checkin.at", "Checked in", "date"),
                  ("checkin.distance_m", "Distance (m)"), ("checkin.in_radius", "At site"),
                  ("minutes.summary", "Summary")],
                 scoped=True, sort=[("planned_at", -1)], user_filter=visit_filter))  # reps export only their own

router = APIRouter(prefix="/field/visits", tags=["field"])
PHOTO_TYPES = {"image/png", "image/jpeg", "image/webp", "image/heic"}
MAX_ACCURACY_SLACK_M = 100  # most a poor GPS fix can add to the check-in radius
MAX_PIN_ACCURACY_M = 150  # a fix vaguer than this never sets a customer's map pin
LIST_FIELDS = {"transcript": 0, "notes": 0}
MINUTES_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["summary", "discussed", "decisions", "action_items", "opportunities", "forecast",
                 "next_best_actions", "confidence"],
    "properties": {
        "summary": {"type": "string"},
        "discussed": {"type": "array", "items": {"type": "string"}},
        "decisions": {"type": "array", "items": {"type": "string"}},
        "action_items": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["text", "kind", "due_days"],
            "properties": {"text": {"type": "string"}, "kind": {"type": "string", "enum": ["task", "logistics"]},
                           "due_days": {"type": "integer"}}}},
        "opportunities": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["title", "items", "note"],
            "properties": {"title": {"type": "string"}, "note": {"type": "string"},
                           "items": {"type": "array", "items": {
                               "type": "object", "additionalProperties": False, "required": ["sku", "qty"],
                               "properties": {"sku": {"type": "string"}, "qty": {"type": "integer"}}}}}}},
        "forecast": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["items", "period", "note"],
            "properties": {"period": {"type": "string",
                                      "enum": ["this_quarter", "next_month", "next_quarter", "next_year"]},
                           "note": {"type": "string"},
                           "items": {"type": "array", "items": {
                               "type": "object", "additionalProperties": False, "required": ["sku", "qty"],
                               "properties": {"sku": {"type": "string"}, "qty": {"type": "integer"}}}}}}},
        "next_best_actions": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "number"},
    },
}
SYSTEM = (
    "You write minutes of meeting for JB Elite field sales visits (semiconductor test equipment, parts and kits). "
    "From the transcript or notes, give a short summary, what was discussed, decisions, action items (kind 'task' "
    "for the rep, 'logistics' for delivery or shipment questions), quotation requests with SKUs and quantities, "
    "forecast signals (planned purchases with a period), and next-best actions for the rep using the account "
    "context. Only use SKUs that appear in the text. " + safety.UNTRUSTED_RULE
)


class VisitIn(BaseModel):
    customer_code: str
    planned_at: datetime | None = None
    purpose: str | None = Field(None, max_length=300)
    rep_id: str | None = None  # managers can plan a visit for a rep
    walk_in: bool = False  # "Start visit now": never planned, so screens say when it started (SALES-24)


class NotesIn(BaseModel):
    notes: str = Field(..., min_length=3, max_length=20000)


class ItemIn(BaseModel):
    sku: str = Field(..., min_length=2, max_length=40)
    qty: int = Field(1, gt=0, le=100_000)


class ActionIn(BaseModel):
    text: str = Field(..., min_length=3)
    kind: str = Field("task", pattern="^(task|logistics)$")
    due_days: int = Field(3, ge=0, le=365)


class OppIn(BaseModel):
    title: str = Field(..., min_length=3)
    items: list[ItemIn] = []
    note: str | None = None


class ForecastIn(BaseModel):
    items: list[ItemIn] = Field(..., min_length=1)
    period: str = Field("next_quarter", pattern="^(this_quarter|next_month|next_quarter|next_year)$")
    note: str | None = None


class MinutesIn(BaseModel):
    summary: str = Field(..., min_length=3)
    discussed: list[str] = []
    decisions: list[str] = []
    action_items: list[ActionIn] = []
    opportunities: list[OppIn] = []
    forecast: list[ForecastIn] = []
    next_best_actions: list[str] = []


class ConfirmIn(BaseModel):
    minutes: MinutesIn | None = None


class CancelIn(BaseModel):
    reason: str = Field(..., min_length=3)

    @field_validator("reason", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


async def _visit(vid: str, user: dict) -> dict:
    v = await db.visits.find_one({"_id": vid, **await visit_filter(user)})
    if not v:
        raise HTTPException(404, "Visit not found")
    return v


def _own(v: dict, user: dict):
    """Field actions (check-in, recording, minutes) belong to the visiting rep."""
    if v["rep"]["id"] != user["_id"]:
        raise HTTPException(403, f"Only {v['rep']['name']} can update this visit")


def is_overdue(v: dict, at=None) -> bool:
    """P21 (SALES-19): a visit still planned whose planned time has passed and that nobody checked in to."""
    when = v.get("planned_at")
    if v.get("status") != "planned" or not when:
        return False
    when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    return when < (at or now())


async def _detail(v: dict) -> dict:
    cust = await db.customers.find_one({"code": v["customer_code"]},
                                       {"code": 1, "name": 1, "address": 1, "lat": 1, "lng": 1, "country": 1,
                                        "account_owner_email": 1})
    made = v.get("created_items") or {}
    opps = [out(o) async for o in db.opportunities.find({"_id": {"$in": made.get("opportunity_ids", [])}},
                                                         {"number": 1, "title": 1, "stage": 1, "value_minor": 1,
                                                          "currency": 1})]
    tasks = [out(t) async for t in db.tasks.find({"_id": {"$in": made.get("task_ids", [])}},
                                                  {"title": 1, "status": 1, "assigned_to": 1, "due_at": 1,
                                                   "department": 1})]
    signals = [out(s) async for s in db.forecast_signals.find({"visit_id": v["_id"]})]
    d = out(v)
    if cust:
        cust.pop("_id", None)
    d.update(customer=cust, opportunities=opps, tasks=tasks, forecast_signals=signals, overdue=is_overdue(v))
    return d


@router.get("")
async def list_visits(user: dict = Depends(require("field")), q: str | None = None, status: str | None = None,
                      customer_code: str | None = None, rep_id: str | None = None, mine: bool = False,
                      limit: int = Query(100, ge=1, le=500), skip: int = Query(0, ge=0)):
    f = {**await visit_filter(user), **search(q, "number", "customer_name", "purpose", "rep.name")}
    if status:
        f["status"] = status
    if customer_code:
        f["customer_code"] = customer_code
    if rep_id:
        f["rep.id"] = rep_id
    if mine:
        f["rep.id"] = user["_id"]
    res = await page("visits", f, [("planned_at", -1)], limit, skip)
    t = now()
    for it in res["items"]:
        for k in LIST_FIELDS:
            it.pop(k, None)
        it["overdue"] = is_overdue(it, t)
    return res


@router.get("/reps")
async def reps(user: dict = Depends(require("field"))):
    """People a manager can plan visits for (sales reps covering the manager's companies)."""
    companies = user.get("company_ids") or []
    q = {"role_ids": {"$in": ["sales_rep", "sales_manager"]}, "active": True}
    if "*" not in companies:
        q["company_ids"] = {"$in": companies + ["*"]}
    if not await is_manager(user):
        q["_id"] = user["_id"]
    return {"items": [{"id": u["_id"], "name": u["name"], "company_ids": u.get("company_ids")}
                      async for u in db.users.find(q, {"name": 1, "company_ids": 1}).sort("name", 1)]}


@router.post("")
async def plan_visit(body: VisitIn, user: dict = Depends(require("field", "create"))):
    cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    ensure_company(user, cust["company_id"])
    rep = actor(user)
    if body.rep_id and body.rep_id != user["_id"]:
        if not await is_manager(user):
            raise HTTPException(403, "Only a sales manager can plan visits for someone else")
        u = await db.users.find_one({"_id": body.rep_id, "active": True,
                                     "company_ids": {"$in": [cust["company_id"], "*"]}})
        if not u:
            raise HTTPException(400, "That person doesn't cover this customer's company")
        rep = actor(u)
    t = now()
    if body.planned_at:
        at = body.planned_at if body.planned_at.tzinfo else body.planned_at.replace(tzinfo=timezone.utc)
        if not (t - timedelta(days=366) <= at <= t + timedelta(days=366)):
            raise HTTPException(400, "A visit must be planned within a year of today")
    doc = {"_id": new_id("vis"), "number": await seq.next_number("VIS", cust["company_id"]),
           "company_id": cust["company_id"], "customer_code": cust["code"], "customer_name": cust["name"],
           "country": cust.get("country"), "rep": rep, "purpose": body.purpose, "planned_at": body.planned_at or t, "walk_in": body.walk_in,
           "status": "planned", "checkin": None, "checkout_at": None, "recording": None, "transcript": None,
           "notes": None, "minutes": None, "minutes_status": "none", "created_items": {},
           "created_by": actor(user), "created_at": t, "updated_at": t}
    await db.visits.insert_one(doc)
    await audit.log(user, "visit.planned", "visit", doc["_id"], after={"customer": cust["code"], "rep": rep["name"]},
                    company_id=doc["company_id"])
    return out(doc)


@router.get("/{vid}")
async def get_visit(vid: str, user: dict = Depends(require("field"))):
    return await _detail(await _visit(vid, user))


async def _keep_visit_conflict(v: dict, user: dict, occ, action: str, why: str, extra: dict | None = None) -> dict:
    """P20: an offline visit action that no longer fits (already checked in or out, cancelled): keep it as a note on
    the visit and for the sales manager, and answer 200 with `conflict` so the sender's outbox can say why."""
    note = {"action": action, "by": {"id": user["_id"], "name": user.get("name")}, "at": occ.at,
            "offline": occ.stamp("conflict"), "reason": why, "kept_at": now(), **(extra or {})}
    await db.visits.update_one({"_id": v["_id"]}, {"$push": {"offline_notes": note}})
    await audit.log(user, f"visit.{action}_conflict", "visit", v["_id"], company_id=v["company_id"], reason=why)
    await offline.review(occ, user, module="field", entity="visit", entity_id=v["_id"],
                         summary=f"{user.get('name')}'s offline {action.replace('_', ' ')} on {v['number']} needs a look",
                         link=f"/field/visits/{v['_id']}", company_id=v["company_id"], conflict=why)
    return {**await _detail(await db.visits.find_one({"_id": v["_id"]})), "conflict": why[:1].upper() + why[1:] + ". It was kept as a note on the visit.",
            "offline": note["offline"]}


async def do_check_in(v: dict, user: dict, photo, lat: float, lng: float, accuracy_m: float | None, occ) -> dict:
    """SAL-07 check-in at `occ.at`. `photo` is an UploadFile, or None for a queued check-in sent in a sync batch
    (kept, flagged `no_photo`)."""
    vid = v["_id"]
    if v["status"] != "planned":
        why = "This visit is already checked in" if v["checkin"] else f"Visit is {v['status']}"
        if occ.offline:
            return await _keep_visit_conflict(v, user, occ, "check_in", "the visit was already checked in" if v["checkin"]
                                              else f"the visit was {v['status']}", {"lat": lat, "lng": lng, "accuracy_m": accuracy_m})
        raise HTTPException(409, why)
    cust = await db.customers.find_one({"code": v["customer_code"]}, {"lat": 1, "lng": 1})
    radius = int(await get("visit_checkin_radius_m", DEFAULT_RADIUS_M) or DEFAULT_RADIUS_M)
    # GPS accuracy widens the radius only a little, so a vague (or spoofed) fix can't count as on site
    slack = min(accuracy_m or 0, MAX_ACCURACY_SLACK_M)
    low_accuracy = accuracy_m is not None and accuracy_m > MAX_PIN_ACCURACY_M
    has_pin = bool(cust and cust.get("lat") is not None and cust.get("lng") is not None)
    if has_pin:
        dist = round(distance_m(lat, lng, cust["lat"], cust["lng"]))
        in_radius = dist <= radius + slack
    else:
        dist, in_radius = None, None
    # photo first: a rejected upload must not change the visit or the customer's pin
    ref = None
    if photo is not None:
        ref = await files.save(photo, user=user, module="field", entity="visit", entity_id=vid, kind="arrival_photo",
                               company_id=v["company_id"], allowed=PHOTO_TYPES)
    t = occ.at
    pin_set = not has_pin and not low_accuracy
    checkin = {"at": t, "lat": lat, "lng": lng, "accuracy_m": accuracy_m, "distance_m": dist, "in_radius": in_radius,
               "radius_m": radius, "photo": ref, "pin_set": pin_set, "low_accuracy": low_accuracy,
               **({"no_photo": True} if ref is None else {})}
    res = await db.visits.update_one({"_id": vid, "status": "planned"},
                                     {"$set": {"checkin": checkin, "status": "checked_in", "updated_at": occ.received_at,
                                               **occ.sets("checkin_")}})
    if not res.modified_count:
        fresh = await db.visits.find_one({"_id": vid}) or v
        if occ.offline:
            return await _keep_visit_conflict(fresh, user, occ, "check_in", "the visit was already checked in",
                                              {"lat": lat, "lng": lng, "accuracy_m": accuracy_m})
        raise HTTPException(409, "This visit is already checked in")
    if pin_set:  # no pin yet: the first accurate on-site check-in places the customer on the map
        await customers.set_pin_if_missing(v["customer_code"], lat, lng, "visit_checkin")
    await audit.log(user, "visit.checked_in", "visit", vid, after={k: checkin[k] for k in
                                                                    ("lat", "lng", "distance_m", "in_radius")},
                    company_id=v["company_id"])
    # on site (or no pin to judge by): "At <customer>"; elsewhere the real street address, not the customer's
    geo = activity.geo_of(lat, lng, accuracy_m)
    fields = (places.customer_place(v["customer_code"], v["customer_name"]) if in_radius or not has_pin
              else await places.resolve(user, v["company_id"], lat, lng, accuracy_m))
    places.apply(geo, fields)
    posted = await activity.post("visit_checkin", user=user, module="field", company_id=v["company_id"],
                                 title=f"Checked in at {v['customer_name']}", body=v.get("purpose"),
                                 customer={"code": v["customer_code"], "name": v["customer_name"]}, geo=geo,
                                 refs=[{"type": "visit", "id": vid, "label": v["number"], "link": f"/field/visits/{vid}"}],
                                 tags=[activity.activity_tag("Face_to_face", auto=True)], at=t, offline=occ.stamp(),
                                 attachments=[{**ref, "via_visit": vid}] if ref else [], key=f"visit_checkin:{vid}")
    places.schedule_fill(geo, [("activity", posted["_id"], ["geo"])] if posted else [])
    await offline.review(occ, user, module="field", entity="visit", entity_id=vid,
                         summary=f"{user.get('name')}'s check-in at {v['customer_name']} was sent offline",
                         link=f"/field/visits/{vid}", company_id=v["company_id"])
    res = await _detail(await db.visits.find_one({"_id": vid}))
    return {**res, "offline": occ.stamp()} if occ.stamp() else res


@router.post("/{vid}/check-in")
async def check_in(vid: str, photo: UploadFile = File(...), lat: float = Form(..., ge=-90, le=90),
                   lng: float = Form(..., ge=-180, le=180), accuracy_m: float | None = Form(None, ge=0),
                   captured_at: str | None = Form(None), user: dict = Depends(require("field", "edit"))):
    """SAL-07: arrival photo with the device's GPS position. Outside the radius is allowed but flagged. P20:
    `captured_at` is when the rep arrived, if the check-in waited offline."""
    v = await _visit(vid, user)
    _own(v, user)
    return await do_check_in(v, user, photo, lat, lng, accuracy_m, await offline.when(captured_at, "visit_check_in"))


async def _context(v: dict) -> str:
    due_by = (local_today() + timedelta(days=365)).isoformat()
    due = [f"{e['serial_no']} ({e.get('model')}, replace by {day_words(e['replacement_date'])})" async for e in
           db.installed_equipment.find({"customer_code": v["customer_code"], "replacement_date": {"$lte": due_by}},
                                       {"serial_no": 1, "model": 1, "replacement_date": 1}).limit(5)]
    open_q = await db.quotations.count_documents({"customer_code": v["customer_code"], "status": {"$in": ["sent", "draft"]}})
    last = await db.sales_orders.find_one({"customer_code": v["customer_code"]}, {"po_date": 1}, sort=[("po_date", -1)])
    return (f"Customer: {v['customer_name']} ({v['customer_code']}), {v.get('country') or ''}\n"
            f"Equipment due: {'; '.join(due) or 'none'}\n"
            f"Open quotations: {open_q}\n"
            f"Last order: {day_words((last or {}).get('po_date')) or 'none'}\n")


async def draft_minutes(v: dict) -> dict:
    """AI-01: summary, action items and next-best actions from the transcript and notes. Stored as a draft."""
    text = "\n\n".join(x for x in (v.get("transcript"), v.get("notes")) if x)
    prompt = await _context(v) + "\n" + safety.untrusted(text, "visit transcript")
    data = await llm.structured("visit_minutes", SYSTEM, prompt, MINUTES_SCHEMA, company_id=v["company_id"], ref=v["_id"])
    t = now()
    if data is None:
        await db.visits.update_one({"_id": v["_id"]}, {"$set": {"minutes_status": "failed", "updated_at": t}})
        return {"ok": False}
    minutes = MinutesIn.model_validate({**data, "action_items": [a for a in data.get("action_items", [])
                                                                 if a.get("kind") in ("task", "logistics")],
                                        "forecast": [f for f in data.get("forecast", []) if f.get("items")]}
                                       ).model_dump()
    minutes["confidence"] = data.get("confidence")
    minutes["drafted_at"] = t
    minutes["injection_signals"] = safety.injection_signals(text)
    await db.visits.update_one({"_id": v["_id"]}, {"$set": {"minutes": minutes, "minutes_status": "draft",
                                                             "updated_at": t}})
    await audit.log(AI_USER, "visit.minutes_drafted", "visit", v["_id"], after={"summary": minutes["summary"]},
                    company_id=v["company_id"])
    return {"ok": True}


def _editable(v: dict):
    if v["status"] not in ("checked_in", "completed"):
        raise HTTPException(409, "Check in before adding a recording or notes")
    if v["minutes_status"] == "confirmed":
        raise HTTPException(409, "Minutes are already confirmed")


@router.post("/{vid}/recording")
async def upload_recording(vid: str, audio: UploadFile = File(...), consent: bool = Form(...),
                           hint: str | None = Form(None, max_length=2000),
                           user: dict = Depends(require("field", "edit"))):
    """SAL-08: optional meeting recording (customer consent required), transcribed and drafted into minutes."""
    v = await _visit(vid, user)
    _own(v, user)
    _editable(v)
    if not consent:
        raise HTTPException(400, "Record only with the customer's consent")
    data = await audio.read()
    ref = await files.save(audio, user=user, module="field", entity="visit", entity_id=vid, kind="recording",
                           company_id=v["company_id"], allowed=files.AUDIO, max_bytes=files.MAX_AUDIO_BYTES, data=data)
    try:
        tr = await transcribe.transcribe(data, ref["content_type"], customer_name=v["customer_name"], hint=hint)
    except transcribe.TranscriptionError as e:
        await llm.record_failure("transcription", str(e), {"visit": vid})
        await db.visits.update_one({"_id": vid}, {"$set": {"recording": {**ref, "consent": True}, "updated_at": now()}})
        raise HTTPException(502, f"Recording saved but transcription failed: {e}. Type notes instead.")
    await db.visits.update_one({"_id": vid}, {"$set": {
        "recording": {**ref, "consent": True, "provider": tr["provider"]}, "transcript": tr["text"], "updated_at": now()}})
    await audit.log(user, "visit.recorded", "visit", vid, after={"file": ref["id"], "provider": tr["provider"]},
                    company_id=v["company_id"])
    await draft_minutes(await db.visits.find_one({"_id": vid}))
    return await _detail(await db.visits.find_one({"_id": vid}))


@router.post("/{vid}/notes")
async def add_notes(vid: str, body: NotesIn, user: dict = Depends(require("field", "edit"))):
    """Typed notes instead of (or as well as) a recording; minutes are redrafted from both."""
    v = await _visit(vid, user)
    _own(v, user)
    _editable(v)
    await db.visits.update_one({"_id": vid}, {"$set": {"notes": body.notes, "updated_at": now()}})
    await audit.log(user, "visit.notes", "visit", vid, company_id=v["company_id"])
    await draft_minutes(await db.visits.find_one({"_id": vid}))
    return await _detail(await db.visits.find_one({"_id": vid}))


@router.put("/{vid}/minutes")
async def edit_minutes(vid: str, body: MinutesIn, user: dict = Depends(require("field", "edit"))):
    v = await _visit(vid, user)
    _own(v, user)
    _editable(v)
    minutes = {**(v.get("minutes") or {}), **body.model_dump(), "edited_at": now(), "edited_by": actor(user)}
    await db.visits.update_one({"_id": vid}, {"$set": {"minutes": minutes, "minutes_status": "draft",
                                                       "updated_at": now()}})
    await audit.log(user, "visit.minutes_edited", "visit", vid, before=v.get("minutes"), after=minutes,
                    company_id=v["company_id"])
    return await _detail(await db.visits.find_one({"_id": vid}))


async def _value(items: list[dict], company_id: str) -> tuple[int, str]:
    total = 0
    for it in items:
        try:
            p = await pricing.list_price(it["sku"], "PHP", company_id)
        except LookupError:
            p = None
        total += (p["minor"] if p else 0) * it["qty"]
    return total, "PHP"


@router.post("/{vid}/confirm")
async def confirm(vid: str, body: ConfirmIn, user: dict = Depends(require("field", "edit"))):
    """SAL-09: confirmed minutes become pipeline opportunities, tasks (rep and logistics) and forecast signals."""
    v = await _visit(vid, user)
    _own(v, user)
    _editable(v)
    minutes = body.minutes.model_dump() if body.minutes else v.get("minutes")
    if not minutes:
        raise HTTPException(409, "Add a recording or notes first so there are minutes to confirm")
    minutes = MinutesIn.model_validate(minutes).model_dump() | {
        k: (v.get("minutes") or {}).get(k) for k in ("confidence", "drafted_at")}
    t = now()
    # claim first so a double click cannot create everything twice
    claim = await db.visits.update_one({"_id": vid, "minutes_status": {"$nin": ["confirmed", "confirming"]}},
                                       {"$set": {"minutes_status": "confirming", "updated_at": t}})
    if not claim.modified_count:
        raise HTTPException(409, "Minutes are already confirmed")
    try:
        made = await _create_items(v, minutes, user, t)
    except Exception:
        await db.visits.update_one({"_id": vid}, {"$set": {"minutes_status": "draft"}})
        raise
    await db.visits.update_one({"_id": vid}, {"$set": {
        "minutes": {**minutes, "confirmed_at": t, "confirmed_by": actor(user)}, "minutes_status": "confirmed",
        "created_items": made, "status": "completed", "checkout_at": v.get("checkout_at") or t, "updated_at": t}})
    await audit.log(user, "visit.minutes_confirmed", "visit", vid, after=made, company_id=v["company_id"])
    fields = [{"key": "discussed", "label": "Discussed", "value": minutes["discussed"]},
              {"key": "decisions", "label": "Decisions", "value": minutes["decisions"]},
              {"key": "actions", "label": "Action items", "value": [a["text"] for a in minutes["action_items"]]}]
    await activity.post("visit_report", user=user, module="field", company_id=v["company_id"],
                        title=f"Visit report: {v['customer_name']}", body=minutes["summary"],
                        customer={"code": v["customer_code"], "name": v["customer_name"]},
                        refs=[{"type": "visit", "id": vid, "label": v["number"], "link": f"/field/visits/{vid}"}],
                        tags=[activity.activity_tag("Sales_Activity", auto=True)],
                        report={"template_key": "visit_minutes", "label": "Minutes of meeting", "tag": "Sales_Activity",
                                "fields": [f for f in fields if f["value"]]},
                        key=f"visit_report:{vid}")
    return await _detail(await db.visits.find_one({"_id": vid}))


async def _create_items(v: dict, minutes: dict, user: dict, t: datetime) -> dict:
    """All or nothing: if anything fails part-way, the records already made are removed again."""
    made = {"opportunity_ids": [], "task_ids": [], "forecast_signal_ids": []}
    try:
        return await _make_items(v, minutes, user, t, made)
    except Exception:
        await db.opportunities.delete_many({"_id": {"$in": made["opportunity_ids"]}})
        await db.tasks.delete_many({"_id": {"$in": made["task_ids"]}})
        await db.forecast_signals.delete_many({"_id": {"$in": made["forecast_signal_ids"]}})
        raise


async def _make_items(v: dict, minutes: dict, user: dict, t: datetime, made: dict) -> dict:
    vid = v["_id"]
    cust = await db.customers.find_one({"code": v["customer_code"]})
    rep_user = await db.users.find_one({"_id": v["rep"]["id"]}) or user
    for o in minutes["opportunities"]:
        value, cur = await _value(o["items"], v["company_id"])
        rfq = {"reference": v["number"], "received_at": local_today().isoformat(), "notes": o.get("note"),
               "items": [{"sku": i["sku"], "qty": i["qty"], "note": None} for i in o["items"]]} if o["items"] else None
        opp = await new_opportunity(rep_user, cust, title=o["title"], value_minor=value, currency=cur, rfq=rfq,
                                    source="visit", owner=v["rep"], extra={"visit_id": vid})
        made["opportunity_ids"].append(opp["_id"])
    for a in minutes["action_items"]:
        if a["kind"] == "logistics":
            person = await pick_person("logistics_officer", v["company_id"])
            assigned = {"id": person["_id"], "name": person.get("name")} if person else None
            dept, role = "logistics", "logistics_officer"
        else:
            assigned, dept, role = v["rep"], "sales", "sales_rep"
        tid = new_id("tsk")
        await db.tasks.insert_one({"_id": tid, "title": f"{v['customer_name']}: {a['text']}"[:160], "kind": "visit",
                                   "visit_id": vid, "customer_code": v["customer_code"], "department": dept,
                                   "role": role, "assigned_to": assigned, "priority": "normal", "status": "open",
                                   "due_at": t + timedelta(days=a["due_days"]), "company_id": v["company_id"],
                                   "created_by": actor(user), "created_at": t})
        made["task_ids"].append(tid)
    for fc in minutes["forecast"]:
        value, cur = await _value(fc["items"], v["company_id"])
        sid = new_id("fsg")
        await db.forecast_signals.insert_one({
            "_id": sid, "visit_id": vid, "visit_number": v["number"], "customer_code": v["customer_code"],
            "customer_name": v["customer_name"], "company_id": v["company_id"], "rep": v["rep"], "items": fc["items"],
            "period": fc["period"], "period_start": period_start(fc["period"]), "note": fc.get("note"),
            "value_minor": value, "currency": cur, "source": "visit", "status": "open", "created_at": t})
        made["forecast_signal_ids"].append(sid)
    return made


class CheckOutIn(BaseModel):
    captured_at: datetime | None = None  # P20: when the rep left, if the check-out waited offline


async def do_check_out(v: dict, user: dict, occ) -> dict:
    vid = v["_id"]
    if v["status"] != "checked_in":
        if occ.offline:
            why = {"completed": "the visit was already checked out", "planned": "the visit had no check-in",
                   "cancelled": "the visit was cancelled"}.get(v["status"], f"the visit was {v['status']}")
            return await _keep_visit_conflict(v, user, occ, "check_out", why)
        raise HTTPException(409, "Only a checked-in visit can be checked out")
    res = await db.visits.update_one({"_id": vid, "status": "checked_in"}, {"$set": {
        "status": "completed", "checkout_at": occ.at, "updated_at": occ.received_at, **occ.sets("checkout_")}})
    if not res.modified_count:
        if occ.offline:
            return await _keep_visit_conflict(await db.visits.find_one({"_id": vid}) or v, user, occ, "check_out",
                                              "the visit was already checked out")
        raise HTTPException(409, "Only a checked-in visit can be checked out")
    await audit.log(user, "visit.checked_out", "visit", vid, company_id=v["company_id"])
    await offline.review(occ, user, module="field", entity="visit", entity_id=vid,
                         summary=f"{user.get('name')}'s check-out on {v['number']} was sent offline",
                         link=f"/field/visits/{vid}", company_id=v["company_id"])
    res = await _detail(await db.visits.find_one({"_id": vid}))
    return {**res, "offline": occ.stamp()} if occ.stamp() else res


@router.post("/{vid}/check-out")
async def check_out(vid: str, body: CheckOutIn | None = None, user: dict = Depends(require("field", "edit"))):
    v = await _visit(vid, user)
    _own(v, user)
    return await do_check_out(v, user, await offline.when(body.captured_at if body else None, "visit_check_out"))


@router.post("/{vid}/cancel")
async def cancel(vid: str, body: CancelIn, user: dict = Depends(require("field", "edit"))):
    v = await _visit(vid, user)
    if v["rep"]["id"] != user["_id"] and not await is_manager(user):
        raise HTTPException(403, "Only the rep or a sales manager can cancel this visit")
    if v["status"] != "planned":
        raise HTTPException(409, "Only a planned visit can be cancelled")
    await db.visits.update_one({"_id": vid}, {"$set": {"status": "cancelled", "cancel_reason": body.reason,
                                                       "updated_at": now()}})
    await audit.log(user, "visit.cancelled", "visit", vid, reason=body.reason, company_id=v["company_id"])
    return await _detail(await db.visits.find_one({"_id": vid}))
