"""SVC-09 preventive maintenance and SVC-11 parts quotation before PM.

One `pm_schedules` row per machine serial under an active contract (and for any machine after a fixed repair). The
daily job sends reminders `pm_policy.reminder_days_before`, opens the PM work order `open_work_order_days_before`
ahead and prepares the parts quotation `quote_days_before` ahead from `pm_parts_kits`; by `pm_parts_quote_mode` the
quotation waits for a person (`approvals`, doc type `pm_parts_quote`) or goes straight to the client. Each step runs
once per PM cycle (cycle = the `next_due` date) through conditional updates."""

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from app.core import approvals, audit, jobs
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.integrations.messaging import send_email
from app.modules.common import out, page, search
from app.modules.sales.quotations import LineIn, create_draft, send_quote
from app.modules.service.common import WO_OPEN, engineers, is_manager
from app.modules.service.rules import DEFAULT_PM, DEFAULT_PM_KITS, DEFAULT_PM_QUOTE_MODE
from app.modules.service.workorders import create_work_order, utc
from app.rules import get

router = APIRouter()
# Acts for the PM scheduler: requester of PM quote approvals and sender of PM quotations (sees every company).
PM_BOT = {"_id": "service-pm", "name": "PM scheduler", "kind": "system", "role_ids": [], "company_ids": ["*"]}
QUOTE_DONE = ("sent", "rejected", "failed", "needs_review")


def _d(s: str) -> date:
    return date.fromisoformat(s)


async def interval_for(model: str | None, contract: dict | None = None) -> int:
    policy = await get("pm_policy", DEFAULT_PM)
    if contract and contract.get("pm_interval_days"):
        return int(contract["pm_interval_days"])
    return int((policy.get("by_model") or {}).get(model or "", policy.get("interval_days") or 90))


async def ensure_schedule(eq: dict, customer: dict, contract: dict | None = None, last_done: str | None = None,
                          seed: str | None = None) -> dict:
    """Create the machine's PM schedule if it has none; a contract with its own interval updates an existing one."""
    interval = await interval_for(eq.get("model"), contract)
    base = _d(last_done) if last_done else _d(contract["start"]) if contract else local_today()
    nxt = base + timedelta(days=interval)
    while not last_done and nxt < local_today():  # a contract that started a while ago: the next visit still ahead
        nxt += timedelta(days=interval)
    t = now()
    doc = {"_id": new_id("pm"), "serial_no": eq["serial_no"], "customer_code": customer["code"],
           "customer_name": customer["name"], "company_id": customer["company_id"], "model": eq.get("model"),
           "contract_id": (contract or {}).get("_id"), "interval_days": interval, "last_done": last_done,
           "next_due": nxt.isoformat(), "status": "active", "reminders_sent": [],
           "work_order_id": None, "quote": None, "last_engineer": None, "created_at": t, "updated_at": t}
    if seed:
        doc["seed"] = seed
    try:
        await db.pm_schedules.update_one({"serial_no": eq["serial_no"]}, {"$setOnInsert": doc}, upsert=True)
    except DuplicateKeyError:
        pass
    if contract:
        upd = {"contract_id": contract["_id"], "status": "active", "updated_at": t}
        if contract.get("pm_interval_days"):
            upd["interval_days"] = int(contract["pm_interval_days"])
        await db.pm_schedules.update_one({"serial_no": eq["serial_no"]}, {"$set": upd, "$unset": {"paused": ""}})
    return await db.pm_schedules.find_one({"serial_no": eq["serial_no"]})


async def contract_ended(contract: dict, by: dict | None, reason: str) -> int:
    """A cancelled or expired contract: its PM schedules move to another active contract covering the machine, or
    pause (so the PM job opens no work orders or quotations for them). Returns how many paused."""
    from app.modules.service.common import active_contract
    paused = 0
    async for p in db.pm_schedules.find({"contract_id": contract["_id"], "status": "active"}):
        other = await active_contract(p["customer_code"], p["serial_no"])
        t = now()
        if other and other["_id"] != contract["_id"]:
            await db.pm_schedules.update_one({"_id": p["_id"], "contract_id": contract["_id"]},
                                             {"$set": {"contract_id": other["_id"], "updated_at": t}})
            continue
        res = await db.pm_schedules.update_one(
            {"_id": p["_id"], "contract_id": contract["_id"], "status": "active"},
            {"$set": {"status": "paused", "updated_at": t,
                      "paused": {"at": t, "reason": reason, "contract_id": contract["_id"]}}})
        if res.modified_count:
            paused += 1
            await audit.log(by or PM_BOT, "pm.paused", "pm_schedule", p["_id"], reason=reason,
                            after={"contract": contract.get("number")}, company_id=p["company_id"])
    return paused


async def after_service(wo: dict, user: dict, done_on: str):
    """A fixed repair or a completed PM visit restarts the machine's PM clock (SVC-09)."""
    eq = await db.installed_equipment.find_one({"serial_no": wo["serial_no"]})
    customer = await db.customers.find_one({"code": wo["customer_code"]})
    if not eq or not customer:
        return
    p = await db.pm_schedules.find_one({"serial_no": wo["serial_no"]})
    contract = await db.service_contracts.find_one({"_id": p["contract_id"]}) if p and p.get("contract_id") else None
    if not p:
        p = await ensure_schedule(eq, customer, contract, last_done=done_on)
    interval = p.get("interval_days") or await interval_for(eq.get("model"), contract)
    nxt = (_d(done_on) + timedelta(days=interval)).isoformat()
    upd = {"last_done": done_on, "next_due": nxt, "reminders_sent": [], "last_engineer": wo["engineer"],
           "updated_at": now()}
    if wo["type"] == "pm" or p.get("work_order_id") == wo["_id"]:
        upd["work_order_id"] = None
    if (p.get("quote") or {}).get("status") in QUOTE_DONE or wo["type"] == "pm":
        upd["quote"] = None
    await db.pm_schedules.update_one({"_id": p["_id"]}, {"$set": upd})
    await audit.log(user, "pm.rescheduled", "pm_schedule", p["_id"], before={"next_due": p.get("next_due")},
                    after={"last_done": done_on, "next_due": nxt, "via": wo["number"]}, company_id=p["company_id"])


async def _engineer_for(p: dict) -> dict | None:
    """The machine's last engineer if still active for the company, else the least busy engineer there."""
    team = await engineers(p["company_id"])
    if not team:
        return None
    last = (p.get("last_engineer") or {}).get("id")
    if not last:
        wo = await db.work_orders.find_one({"serial_no": p["serial_no"], "status": "completed"},
                                           sort=[("completed_at", -1)])
        last = (wo or {}).get("engineer", {}).get("id")
    pick = next((e for e in team if e["_id"] == last), None)
    if pick:
        return pick
    loads = {e["_id"]: await db.work_orders.count_documents({"engineer.id": e["_id"], "status": {"$in": list(WO_OPEN)}})
             for e in team}
    return min(team, key=lambda e: (loads[e["_id"]], e.get("name") or ""))


async def open_work_order(p: dict, by: dict, engineer_id: str | None = None, start: datetime | None = None) -> dict:
    """Open the PM visit's work order (once per cycle: claims `work_order_id` first)."""
    if engineer_id:
        eng = next((e for e in await engineers(p["company_id"]) if e["_id"] == engineer_id), None)
        if not eng:
            raise HTTPException(400, "That engineer doesn't cover this customer's company")
    else:
        eng = await _engineer_for(p)
        if not eng:
            raise HTTPException(409, f"No service engineer covers {p['company_id']}")
    claim = f"claim:{new_id('x')}"
    res = await db.pm_schedules.update_one({"_id": p["_id"], "work_order_id": None}, {"$set": {"work_order_id": claim}})
    if not res.modified_count:
        raise HTTPException(409, "This PM visit already has a work order")
    try:
        day = max(_d(p["next_due"]), local_today() + timedelta(days=1))
        s = utc(start) if start else utc(datetime.combine(day, time(9, 0)))
        wo = await create_work_order(by, type="pm", engineer=eng, start=s, end=s + timedelta(hours=4), pm=p,
                                     notes=f"Preventive maintenance due {p['next_due']}")
    except Exception:
        await db.pm_schedules.update_one({"_id": p["_id"], "work_order_id": claim}, {"$set": {"work_order_id": None}})
        raise
    await db.pm_schedules.update_one({"_id": p["_id"], "work_order_id": claim},
                                     {"$set": {"work_order_id": wo["_id"], "updated_at": now()}})
    return wo


async def prepare_quote(p: dict, by: dict) -> dict:
    """SVC-11: parts quotation for the PM visit, then approval or straight to the client (once per cycle)."""
    cycle = p["next_due"]
    res = await db.pm_schedules.update_one(
        {"_id": p["_id"], "$or": [{"quote": None}, {"quote.cycle": {"$ne": cycle}, "quote.status": {"$in": list(QUOTE_DONE)}}]},
        {"$set": {"quote": {"status": "preparing", "cycle": cycle, "at": now()}}})
    if not res.modified_count:
        raise HTTPException(409, "The parts quotation for this PM visit is already prepared")
    try:
        cust = await db.customers.find_one({"code": p["customer_code"]})
        kits = await get("pm_parts_kits", DEFAULT_PM_KITS)
        kit = kits.get(p.get("model") or "") or kits.get("*") or []
        if not cust or not kit:
            raise HTTPException(409, "No parts kit for this machine model" if cust else "Customer not found")
        qt = await create_draft(PM_BOT, cust, [LineIn(sku=k["sku"], qty=k["qty"]) for k in kit],
                                notes=f"Parts for the preventive maintenance of {p['serial_no']} due {cycle}",
                                source={"type": "pm", "id": p["_id"], "serial_no": p["serial_no"]})
    except Exception:
        await db.pm_schedules.update_one({"_id": p["_id"], "quote.status": "preparing"}, {"$set": {"quote": None}})
        raise
    mode = await get("pm_parts_quote_mode", DEFAULT_PM_QUOTE_MODE)
    quote = {"id": qt["_id"], "number": qt["number"], "cycle": cycle, "mode": mode, "total_minor": qt["total_minor"],
             "currency": qt["currency"], "approval_id": None, "status": "draft", "at": now()}
    if mode == "direct_to_client":
        quote["status"] = await _send(qt["_id"], p)
    else:
        apr = await approvals.request(doc_type="pm_parts_quote", doc_id=qt["_id"], requester=PM_BOT,
                                      title=f"PM parts {qt['number']} {p['customer_name']} ({p['serial_no']})",
                                      amount_minor=qt["total_minor"], currency=qt["currency"], company_id=p["company_id"],
                                      reason=f"Parts kit for the PM visit due {cycle} on {p['serial_no']}: " + ", ".join(
                                          f"{ln['qty']} x {ln['sku']}" for ln in qt.get("lines", []))[:400],
                                      link=f"/service/pm?q={p['serial_no']}")
        quote["approval_id"] = apr["_id"]
        if apr["status"] == "pending":
            quote["status"] = "pending_approval"
            await db.quotations.update_one({"_id": qt["_id"], "status": "draft"},
                                           {"$set": {"status": "pending_approval", "approval_id": apr["_id"],
                                                     "updated_at": now()}})
        else:
            quote["status"] = await _send(qt["_id"], p)
    await db.pm_schedules.update_one({"_id": p["_id"], "quote.status": "preparing"},
                                     {"$set": {"quote": quote, "updated_at": now()}})
    await audit.log(by, "pm.quote_prepared", "pm_schedule", p["_id"],
                    after={"quotation": qt["number"], "mode": mode, "status": quote["status"]}, company_id=p["company_id"])
    return quote


async def _send(qid: str, p: dict) -> str:
    try:
        await send_quote(qid, user=PM_BOT)
        return "sent"
    except HTTPException as e:  # e.g. a pricing exception that needs a person first
        # P25 (FLOW2-6): sales can open and fix the quotation; service follows it from the PM schedule
        await notify(title=f"PM parts quotation needs review: {p['customer_name']}", roles=["sales_manager"],
                     body=str(e.detail), link=f"/sales/quotations/{qid}", entity="quotation", entity_id=qid)
        await notify(title=f"PM parts quotation needs review: {p['customer_name']}", roles=["service_manager"],
                     body=f"{e.detail} Sales has been asked to review it.", link=f"/service/pm?q={p['serial_no']}",
                     entity="pm_schedule", entity_id=p["_id"])
        return "needs_review"


@approvals.on_decided("pm_parts_quote")
async def _on_decided(apr: dict):
    qid = apr["doc_id"]
    p = await db.pm_schedules.find_one({"quote.id": qid})
    if p and (p.get("status", "active") != "active" or (p.get("quote") or {}).get("cycle") != p.get("next_due")):
        p = None  # paused, or its due date moved since the quote was prepared: the quote is for a visit not happening
    if not p:
        # the PM schedule moved on (new cycle, edited or removed) since this quote was prepared: never send it
        await db.quotations.update_one({"_id": qid, "status": "pending_approval"},
                                       {"$set": {"status": "cancelled", "approval_note": "PM visit no longer scheduled",
                                                 "updated_at": now()}})
        from app.modules.inventory import stock
        await stock.release(qid, by=None, reason="pm_superseded")
        return
    if apr["status"] == "approved":
        res = await db.quotations.update_one({"_id": qid, "status": "pending_approval"},
                                             {"$set": {"status": "approved", "updated_at": now()}})
        status = await _send(qid, p or {"customer_name": ""}) if res.modified_count else None
    else:
        note = next((s.get("comment") for s in reversed(apr["steps"]) if s.get("comment")), None)
        res = await db.quotations.update_one({"_id": qid, "status": "pending_approval"},
                                             {"$set": {"status": "rejected", "approval_note": note, "updated_at": now()}})
        status = "rejected" if res.modified_count else None
        if status:
            from app.modules.inventory import stock
            await stock.release(qid, by=None, reason="pm_quote_rejected")
    if p and status:
        await db.pm_schedules.update_one({"_id": p["_id"], "quote.id": qid},
                                         {"$set": {"quote.status": status, "updated_at": now()}})


class PmPatch(BaseModel):
    next_due: date | None = None
    interval_days: int | None = Field(None, ge=1, le=3650)
    status: str | None = Field(None, pattern="^(active|paused)$")


class PmWorkOrderIn(BaseModel):
    engineer_id: str | None = None
    scheduled_start: datetime | None = None


async def _pm(pid: str, user: dict) -> dict:
    p = await db.pm_schedules.find_one({"_id": pid, **scope_filter(user)})
    if not p:
        raise HTTPException(404, "PM schedule not found")
    return p


def _manager(user: dict):
    if not is_manager(user):
        raise HTTPException(403, "Only a service manager can do this")


@router.get("/pm")
async def list_pm(user: dict = Depends(require("service")), due_within: int | None = Query(None, ge=0, le=3650),
                  status: str | None = Query(None, pattern="^(active|paused)$"), customer_code: str | None = None,
                  overdue: bool = False, q: str | None = None, limit: int = Query(200, ge=1, le=1000),
                  skip: int = Query(0, ge=0)):
    f = {**scope_filter(user), **search(q, "serial_no", "customer_name", "model")}
    if status:
        f["status"] = status
    if customer_code:
        f["customer_code"] = customer_code
    if overdue:
        f["next_due"] = {"$lt": local_today().isoformat()}
    elif due_within is not None:
        f["next_due"] = {"$lte": (local_today() + timedelta(days=due_within)).isoformat()}
    res = await page("pm_schedules", f, [("next_due", 1)], limit, skip)
    today = local_today()
    wo_ids = [it["work_order_id"] for it in res["items"] if (it.get("work_order_id") or "").startswith("wo")]
    numbers = {w["_id"]: w["number"] async for w in db.work_orders.find({"_id": {"$in": wo_ids}}, {"number": 1})}
    for it in res["items"]:
        it["days_left"] = (_d(it["next_due"]) - today).days
        it["work_order_number"] = numbers.get(it.get("work_order_id"))
    return res


@router.get("/pm/{pid}")
async def get_pm(pid: str, user: dict = Depends(require("service"))):
    p = await _pm(pid, user)
    d = out(p)
    d["days_left"] = (_d(p["next_due"]) - local_today()).days
    d["work_order"] = out(await db.work_orders.find_one({"_id": p["work_order_id"]},
                                                        {"number": 1, "status": 1, "scheduled_start": 1, "engineer": 1})) \
        if p.get("work_order_id") and not str(p["work_order_id"]).startswith("claim:") else None
    d["contract"] = out(await db.service_contracts.find_one({"_id": p["contract_id"]},
                                                            {"number": 1, "status": 1, "end": 1, "tier": 1})) \
        if p.get("contract_id") else None
    return d


@router.patch("/pm/{pid}")
async def update_pm(pid: str, body: PmPatch, user: dict = Depends(require("service", "edit"))):
    _manager(user)
    p = await _pm(pid, user)
    upd = {k: v for k, v in body.model_dump(exclude_none=True).items()}
    if "next_due" in upd:
        upd["next_due"] = upd["next_due"].isoformat()
    elif "interval_days" in upd and p.get("last_done"):
        upd["next_due"] = (_d(p["last_done"]) + timedelta(days=upd["interval_days"])).isoformat()
    if not upd:
        return await get_pm(pid, user)
    change = {"$set": {**upd, "updated_at": now()}}
    if upd.get("status") == "active":
        change["$unset"] = {"paused": ""}
    await db.pm_schedules.update_one({"_id": pid}, change)
    await audit.log(user, "pm.updated", "pm_schedule", pid, before={k: p.get(k) for k in upd}, after=upd,
                    company_id=p["company_id"])
    return await get_pm(pid, user)


@router.post("/pm/{pid}/work-order")
async def pm_work_order(pid: str, body: PmWorkOrderIn | None = None, user: dict = Depends(require("service", "create"))):
    _manager(user)
    p = await _pm(pid, user)
    wo = await open_work_order(p, user, (body or PmWorkOrderIn()).engineer_id, (body or PmWorkOrderIn()).scheduled_start)
    return out(wo)


@router.post("/pm/{pid}/quote")
async def pm_quote(pid: str, user: dict = Depends(require("service", "create"))):
    _manager(user)
    p = await _pm(pid, user)
    if p.get("status") != "active":
        raise HTTPException(409, "This PM schedule is paused")
    quote = await prepare_quote(p, user)
    return {**await get_pm(pid, user), "quote": quote}


async def _remind(p: dict, days_left: int):
    when = "today" if days_left == 0 else f"in {days_left} days" if days_left > 0 else f"{-days_left} days overdue"
    await notify(title=f"PM due {when}: {p['customer_name']} {p['serial_no']}", roles=["service_manager"],
                 user_ids=[p["last_engineer"]["id"]] if p.get("last_engineer") else None,
                 body=f"{p.get('model') or 'Machine'} preventive maintenance due {p['next_due']}",
                 link="/service/pm", entity="pm_schedule", entity_id=p["_id"])
    c = await db.contacts.find_one({"customer_code": p["customer_code"], "is_primary": True}) \
        or await db.contacts.find_one({"customer_code": p["customer_code"]})
    if c and c.get("email") and days_left >= 0:
        await send_email(c["email"], f"JB Elite: preventive maintenance for {p['serial_no']} due {p['next_due']}",
                         f"Dear {c['name']},\n\nThe preventive maintenance of your {p.get('model') or 'machine'} "
                         f"({p['serial_no']}) is due on {p['next_due']}. Our service team will confirm the visit.\n",
                         {"pm_schedule_id": p["_id"]})


async def pm_job() -> dict:
    policy = await get("pm_policy", DEFAULT_PM)
    stages = sorted(policy.get("reminder_days_before") or [])
    wo_days, quote_days = int(policy.get("open_work_order_days_before", 14)), int(policy.get("quote_days_before", 21))
    horizon = max(stages + [wo_days, quote_days, 0])
    today = local_today()
    result = {"reminders": 0, "work_orders": 0, "quotes": 0, "errors": []}
    async for p in db.pm_schedules.find({"status": "active",
                                         "next_due": {"$lte": (today + timedelta(days=horizon)).isoformat()}}):
        days_left = (_d(p["next_due"]) - today).days
        due = [d for d in stages if days_left <= d]
        if due:  # one message for the tightest stage reached; every passed stage is marked so none fires late
            keys = [f"{p['next_due']}:{d}" for d in due]
            res = await db.pm_schedules.update_one({"_id": p["_id"], "reminders_sent": {"$ne": keys[0]}},
                                                   {"$addToSet": {"reminders_sent": {"$each": keys}}})
            if res.modified_count:
                await _remind(p, days_left)
                result["reminders"] += 1
        try:
            if days_left <= wo_days and not p.get("work_order_id"):
                await open_work_order(p, PM_BOT)
                result["work_orders"] += 1
            q = p.get("quote")
            if days_left <= quote_days and (not q or (q.get("cycle") != p["next_due"] and q.get("status") in QUOTE_DONE)):
                await prepare_quote(await db.pm_schedules.find_one({"_id": p["_id"]}), PM_BOT)
                result["quotes"] += 1
        except HTTPException as e:
            result["errors"].append(f"{p['serial_no']}: {e.detail}")
    return result


jobs.register("service_pm_schedule", pm_job, hour=6, minute=30,
              description="PM reminders, PM work orders and parts quotations ahead of each visit (SVC-09/11)")
