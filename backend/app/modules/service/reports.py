"""SVC-06 after-work reports: filed once per work order by its engineer (or a manager). A fixed repair resolves the
ticket (first-time fix when it is the ticket's only completed job and it was never reopened) and moves the machine's
PM schedule; not fixed leaves the ticket in progress and flags it for a follow-up. `digest_items(day)` feeds the
daily digest and the CEO dashboard."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo.errors import DuplicateKeyError

from app.core import audit, files, offline, seq
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, out, page
from app.modules.service import parts as parts_flow
from app.modules.service import pm
from app.modules.service.common import OPEN_STATUSES, WO_OPEN, is_manager
from app.modules.service.text import invalid, stripped
from app.modules.service.workorders import PHOTO_TYPES, cancel_for_ticket, get_wo, local_day, ticket_still_open, utc

router = APIRouter()
SEVERITIES = ("minor", "major", "critical")
MAX_PHOTOS = 10

register(Dataset("service_reports", "After-work reports", "service_reports", "service",
                 [("number", "No."), ("digest_date", "Date"), ("engineer.name", "Engineer"),
                  ("customer_name", "Customer"), ("serial_no", "Serial"), ("ticket_number", "Ticket"),
                  ("work_order_number", "Work order"), ("severity", "Severity"), ("fixed", "Fixed"),
                  ("duration_minutes", "Repair minutes"), ("findings", "Findings"), ("actions", "Actions"),
                  ("root_cause", "Root cause"), ("customer_signoff_name", "Signed off by")],
                 scoped=True, sort=[("created_at", -1)],
                 user_filter=lambda u: {} if is_manager(u) else {"engineer.id": u["_id"]}))


class PartIn(BaseModel):
    sku: str = Field(..., min_length=2, max_length=40)

    @field_validator("sku", mode="before")
    @classmethod
    def _sku(cls, v):
        return stripped(v, name="Part", min_len=2)
    qty: int = Field(..., gt=0, le=10_000)


class ReportIn(BaseModel):
    findings: str = Field(..., min_length=3, max_length=5000)
    actions: str = Field(..., min_length=3, max_length=5000)
    root_cause: str | None = Field(None, max_length=2000)
    severity: str = Field("minor", pattern="^(minor|major|critical)$")
    parts_used: list[PartIn] = Field([], max_length=50)
    fixed: bool
    follow_up: str | None = Field(None, max_length=2000)
    customer_signoff_name: str = Field(..., min_length=2, max_length=120)
    repair_end: datetime | None = None
    captured_at: datetime | None = None  # P20: when the engineer finished the report, if it waited offline

    @field_validator("findings", "actions", mode="before")
    @classmethod
    def _text(cls, v, info):
        return stripped(v, name=info.field_name.capitalize(), min_len=3)

    @field_validator("customer_signoff_name", mode="before")
    @classmethod
    def _signoff(cls, v):
        return stripped(v, name="Customer sign-off name", min_len=2)

    @field_validator("root_cause", "follow_up", mode="before")
    @classmethod
    def _optional(cls, v):
        return v.strip() if isinstance(v, str) else v

    @model_validator(mode="after")
    def _follow(self):
        if not self.fixed and not (self.follow_up or "").strip():
            raise invalid("Say what follow-up is needed when the machine isn't fixed")
        return self


def report_filter(user: dict) -> dict:
    q = dict(scope_filter(user))
    if not is_manager(user):
        q["engineer.id"] = user["_id"]
    return q


def _summary(r: dict) -> str:
    found, done = r["findings"].strip().rstrip("."), r["actions"].strip().rstrip(".")
    text = f"{found}. {done}."
    return text if len(text) <= 220 else text[:217].rstrip() + "..."


async def _parts(lines: list[PartIn]) -> list[dict]:
    out_lines, seen = [], set()
    for ln in lines:
        sku = ln.sku.strip()
        if sku in seen:
            raise HTTPException(400, f"{sku} is listed twice; combine the quantities")
        seen.add(sku)
        item = await db.inventory_items.find_one({"sku": sku}, {"description": 1})
        if not item:
            raise HTTPException(400, f"Unknown part {sku}")
        out_lines.append({"sku": sku, "qty": ln.qty, "description": item.get("description") or sku})
    return out_lines


async def _resolve_ticket(wo: dict, rpt: dict, user: dict):
    tid, t = wo["ticket_id"], rpt.get("created_at") or now()
    event = {"at": t, "by": actor(user), "type": "report", "report_id": rpt["_id"], "number": rpt["number"],
             "fixed": rpt["fixed"]}
    await db.tickets.update_one({"_id": tid}, {"$addToSet": {"report_ids": rpt["_id"]}, "$push": {"events": event}})
    ticket = await db.tickets.find_one({"_id": tid}, {"reopen_count": 1, "number": 1, "status": 1})
    if not ticket:
        return
    if rpt["fixed"]:
        jobs = await db.work_orders.count_documents({"ticket_id": tid, "status": "completed"})
        ftf = not ticket.get("reopen_count") and jobs == 1
        res = await db.tickets.update_one({"_id": tid, "status": {"$in": list(OPEN_STATUSES)}},
                                          {"$set": {"status": "resolved", "resolved_at": rpt["repair_end"],
                                                    "first_time_fix": ftf, "resolution": rpt["summary"]},
                                           "$unset": {"needs_follow_up": ""}})
        if res.modified_count:
            await cancel_for_ticket({"_id": tid}, user, f"resolved by {wo['number']}", keep=wo["_id"])
            await db.tickets.update_one({"_id": tid, "first_response_at": None}, {"$set": {"first_response_at": t}})
            await audit.log(user, "ticket.resolved", "ticket", tid, before={"status": ticket["status"]},
                            after={"status": "resolved", "first_time_fix": ftf, "report": rpt["number"]},
                            company_id=wo["company_id"])
    else:
        await db.tickets.update_one({"_id": tid, "status": {"$in": list(OPEN_STATUSES)}},
                                    {"$set": {"status": "in_progress", "first_time_fix": False,
                                              "needs_follow_up": {"at": t, "note": rpt["follow_up"],
                                                                  "report_id": rpt["_id"]}}})
        await notify(title=f"Follow-up needed: {ticket.get('number')} {wo['customer_name']}", roles=["service_manager"],
                     body=rpt["follow_up"] or "", link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid)


@router.post("/work-orders/{wid}/report")
async def file_report(wid: str, body: ReportIn, user: dict = Depends(require("service", "edit"))):
    """SVC-06: one report per work order (conditional status claim + unique index), then ticket and PM updates."""
    wo = await get_wo(wid, user)
    if wo["engineer"]["id"] != user["_id"] and not is_manager(user):
        raise HTTPException(403, f"Only {wo['engineer']['name']} or a service manager can file this report")
    occ = await offline.when(body.captured_at, "wo_report")
    if wo.get("report_id") or wo["status"] == "completed":
        if occ.offline:
            return await _keep_report_conflict(wo, user, occ, body, "a report was already filed for this work order")
        raise HTTPException(409, "A report is already filed for this work order")
    if wo["status"] not in WO_OPEN:
        if occ.offline:
            return await _keep_report_conflict(wo, user, occ, body, f"the work order was {wo['status'].replace('_', ' ')}")
        raise HTTPException(409, f"Work order is {wo['status']}")
    try:
        await ticket_still_open(wo)
    except HTTPException as e:
        if not occ.offline:
            raise
        return await _keep_report_conflict(wo, user, occ, body, str(e.detail)[:1].lower() + str(e.detail)[1:])
    parts = await _parts(body.parts_used)
    t = occ.at
    start = wo.get("repair_start") or wo["scheduled_start"]
    end = utc(body.repair_end) if body.repair_end else t
    if end < start:
        if not occ.offline:
            raise HTTPException(400, "The repair can't end before it started")
        end = start  # a queued report is never refused for its times; the reviewer sees it
    if end > occ.received_at:
        raise HTTPException(400, "The repair end can't be in the future")
    rid = new_id("rpt")
    claim = await db.work_orders.update_one(
        {"_id": wid, "status": {"$in": list(WO_OPEN)}, "report_id": None},
        {"$set": {"status": "completed", "report_id": rid, "repair_start": start, "repair_end": end,
                  "completed_at": t, "updated_at": occ.received_at}})
    if not claim.modified_count:
        raise HTTPException(409, "A report is already filed for this work order")
    rpt = {"_id": rid, "number": None, "work_order_id": wid, "work_order_number": wo["number"], "type": wo["type"],
           "ticket_id": wo.get("ticket_id"), "ticket_number": wo.get("ticket_number"),
           "pm_schedule_id": wo.get("pm_schedule_id"), "engineer": wo["engineer"], "filed_by": actor(user),
           "customer_code": wo["customer_code"], "customer_name": wo["customer_name"], "company_id": wo["company_id"],
           "serial_no": wo.get("serial_no"), "model": wo.get("model"), "repair_start": start, "repair_end": end,
           "duration_minutes": int((end - start).total_seconds() // 60), "findings": body.findings,
           "actions": body.actions, "root_cause": body.root_cause, "severity": body.severity, "parts_used": parts,
           "fixed": body.fixed, "follow_up": body.follow_up, "customer_signoff_name": body.customer_signoff_name,
           "photos": [], "digest_date": local_day(t), "created_at": t, **occ.sets(),
           **({"received_at": occ.received_at} if occ.stamp() else {})}
    rpt["summary"] = _summary(rpt)
    try:
        rpt["number"] = await seq.next_number("SR", wo["company_id"])
        await db.service_reports.insert_one(rpt)
    except DuplicateKeyError:
        raise HTTPException(409, "A report is already filed for this work order")
    except Exception:
        await db.work_orders.update_one({"_id": wid, "report_id": rid},
                                        {"$set": {"status": wo["status"], "report_id": None, "completed_at": None}})
        raise
    await audit.log(user, "service_report.filed", "service_report", rid,
                    after={"number": rpt["number"], "work_order": wo["number"], "fixed": body.fixed,
                           "severity": body.severity, "parts": len(parts)}, company_id=wo["company_id"])
    await parts_flow.settle(rpt, user)  # P28 (FLOW4-2): stock, cost and a draft invoice
    if wo.get("ticket_id"):
        await _resolve_ticket(wo, rpt, user)
    if body.fixed and wo.get("serial_no") and wo["type"] in ("repair", "pm"):
        await pm.after_service(wo, user, done_on=local_day(end))
    await offline.review(occ, user, module="service", entity="service_report", entity_id=rid,
                         summary=f"{user.get('name')}'s report {rpt['number']} on {wo['number']} was sent offline",
                         link=f"/service/work-orders/{wo['_id']}", company_id=wo["company_id"])
    return out(await db.service_reports.find_one({"_id": rid}))


async def _keep_report_conflict(wo: dict, user: dict, occ, body: ReportIn, why: str) -> dict:
    """P20: an offline report that no longer fits (a report is already filed, the job or its ticket was closed): keep
    the whole report as a note on the work order and for the service manager, answer 200 with `conflict`."""
    note = {"action": "report", "by": actor(user), "at": occ.at, "offline": occ.stamp("conflict"), "reason": why,
            "kept_at": now(), "report": body.model_dump(mode="json", exclude={"captured_at"})}
    await db.work_orders.update_one({"_id": wo["_id"]}, {"$push": {"offline_notes": note}})
    await audit.log(user, "service_report.conflict", "work_order", wo["_id"], company_id=wo["company_id"], reason=why)
    await offline.review(occ, user, module="service", entity="work_order", entity_id=wo["_id"],
                         summary=f"{user.get('name')}'s offline report on {wo['number']} needs a look",
                         link="/service/work-orders", company_id=wo["company_id"], conflict=why)
    return {"id": None, "work_order_id": wo["_id"], "work_order_number": wo["number"],
            "conflict": why[:1].upper() + why[1:] + ". Your report was kept as a note on the work order.",
            "offline": note["offline"]}


@router.post("/work-orders/{wid}/report/photos")
async def add_photo(wid: str, photo: UploadFile = File(...), captured_at: str | None = Form(None),
                    user: dict = Depends(require("service", "edit"))):
    wo = await get_wo(wid, user)
    if wo["engineer"]["id"] != user["_id"] and not is_manager(user):
        raise HTTPException(403, f"Only {wo['engineer']['name']} or a service manager can add photos")
    if not wo.get("report_id"):
        raise HTTPException(409, "File the report first")
    rpt = await db.service_reports.find_one({"_id": wo["report_id"]}, {"photos": 1})
    if len(rpt.get("photos") or []) >= MAX_PHOTOS:
        raise HTTPException(409, f"A report holds at most {MAX_PHOTOS} photos")
    ref = await files.save(photo, user=user, module="service", entity="service_report", entity_id=rpt["_id"],
                           kind="report_photo", company_id=wo["company_id"], allowed=PHOTO_TYPES)
    occ = await offline.when(captured_at, "wo_report_photo")
    ref = {**ref, "at": occ.at, **({"offline": occ.stamp()} if occ.stamp() else {})}
    res = await db.service_reports.update_one({"_id": rpt["_id"], f"photos.{MAX_PHOTOS - 1}": {"$exists": False}},
                                              {"$push": {"photos": ref}})
    if not res.modified_count:
        raise HTTPException(409, f"A report holds at most {MAX_PHOTOS} photos")
    return out(await db.service_reports.find_one({"_id": rpt["_id"]}))


@router.get("/reports")
async def list_reports(user: dict = Depends(require("service")), date_: date | None = Query(None, alias="date"),
                       from_: date | None = Query(None, alias="from"), to: date | None = None,
                       engineer_id: str | None = None, ticket_id: str | None = None, serial_no: str | None = None,
                       limit: int = Query(200, ge=1, le=1000), skip: int = Query(0, ge=0)):
    f = report_filter(user)
    if date_:
        f["digest_date"] = date_.isoformat()
    elif from_ or to:
        f["digest_date"] = {k: v for k, v in (("$gte", from_ and from_.isoformat()), ("$lte", to and to.isoformat())) if v}
    if engineer_id and "engineer.id" not in f:
        f["engineer.id"] = engineer_id
    if ticket_id:
        f["ticket_id"] = ticket_id
    if serial_no:
        f["serial_no"] = serial_no
    return await page("service_reports", f, [("created_at", -1)], limit, skip)


@router.get("/reports/{rid}")
async def get_report(rid: str, user: dict = Depends(require("service"))):
    r = await db.service_reports.find_one({"_id": rid, **report_filter(user)})
    if not r:
        raise HTTPException(404, "Report not found")
    return out(r)


async def digest_items(day: str, scope: dict | None = None, limit: int | None = None) -> list[dict]:
    """After-work reports filed on `day` (YYYY-MM-DD) for the daily digest and the dashboard."""
    cur = db.service_reports.find({**(scope or {}), "digest_date": day}).sort("created_at", -1)
    if limit:
        cur = cur.limit(limit)
    return [{"id": r["_id"], "number": r["number"], "engineer": r["engineer"], "customer_name": r["customer_name"],
             "serial_no": r.get("serial_no"), "summary": r.get("summary") or _summary(r), "fixed": r["fixed"],
             "severity": r["severity"], "ticket_id": r.get("ticket_id"), "ticket_number": r.get("ticket_number"),
             "work_order_id": r.get("work_order_id"), "work_order_number": r.get("work_order_number"),
             "created_at": r["created_at"]} async for r in cur]
