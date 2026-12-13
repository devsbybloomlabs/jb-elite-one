"""SVC-01 service tickets: create (staff, email, client portal seam), list, detail with machine history, contract
and SLA clocks (SVC-08), edits, status workflow with reopen tracking (first-time fix), notes. New tickets are
triaged by the AI (SVC-02) and checked for false urgency. Service-scoped customer and machine lookups for the
new-ticket form live here too (engineers lack the sales permission).

Tickets are the shared `db.tickets` documents (Teams tickets from P2 included); fields added in P6 are optional
and computed lazily on old documents."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.core import audit, seq
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, out, search
from app.modules.service import ai, common
from app.modules.service.text import stripped
from app.modules.service.rules import DEFAULT_SLA
from app.rules import get

router = APIRouter()
CLOSED = ("resolved", "closed", "cancelled")
ENGINEER_TARGETS = {"in_progress", "on_hold", "resolved"}  # what an assigned engineer may move their ticket to


# ---------- SLA state (SVC-08) ----------

async def sla_of(t: dict) -> dict:
    """Stored SLA clocks, or computed from creation time for tickets that predate P6."""
    if (t.get("sla") or {}).get("resolution_due_at"):
        return t["sla"]
    return await common.sla_due(t["created_at"], t.get("priority") or "normal", None)


def sla_state(t: dict, sla: dict, warn_pct) -> dict:
    """ok | at_risk | breached on the clocks still running, with minutes left on the nearest one.
    `warn_pct` is the warning share, or (share, minutes before) from sla.warn_of."""
    n = now()
    base = {"response_due_at": sla.get("response_due_at"), "resolution_due_at": sla.get("resolution_due_at")}
    created = t.get("created_at")
    if t.get("status") == "cancelled" or not created:
        return {**base, "state": "ok", "minutes_left": None, "clock": None}
    if t.get("status") in ("resolved", "closed"):
        done = t.get("resolved_at") or t.get("closed_at") or n
        late = sla.get("resolution_due_at") and done > sla["resolution_due_at"]
        return {**base, "state": "breached" if late else "ok", "minutes_left": None, "clock": None}
    # SVC-01/05: the one SLA clock (sla.clock) that Command Deck, the SLA list and the metrics also use
    from app.modules.service.sla import clock
    c = clock(t, sla, n, *(warn_pct if isinstance(warn_pct, tuple) else (warn_pct,)))
    running = [(w["minutes_left"], k) for k, w in c["windows"].items() if w["running"]]
    return {**base, "state": c["state"], "minutes_left": c["minutes_left"], "clock": min(running)[1] if running else None}


async def with_sla(t: dict, warn_pct=None) -> dict:
    if warn_pct is None:
        from app.modules.service.sla import warn_of
        warn_pct = warn_of(await get("service_sla", DEFAULT_SLA))
    d = out(t)
    sla = await sla_of(t)
    d["sla"] = sla
    d["sla_state"] = sla_state(t, sla, warn_pct)
    return d


# ---------- list / create ----------

LIST_FIELDS = {"events": 0, "notes": 0, "ai.similar": 0, "ai.steps": 0}


@router.get("/tickets")
async def list_tickets(user: dict = Depends(require("service")), status: str | None = None, priority: str | None = None,
                       q: str | None = None, company_id: str | None = None, assigned_to: str | None = None,
                       serial_no: str | None = None, customer_code: str | None = None, source: str | None = None,
                       open: bool | None = None, sla: str | None = Query(None, pattern="^(ok|at_risk|breached)$"),
                       limit: int = Query(100, ge=1, le=500), skip: int = Query(0, ge=0)):
    f = common.ticket_filter(user)
    conds = [f]
    if status:
        conds.append({"status": {"$in": [s.strip() for s in status.split(",") if s.strip()]}})
    if open is True or sla:
        # SVC-01: one definition of "open" for the list, the sidebar badge, Command Deck and sla.counts: an open
        # status and not imported history (history tickets predate the SLA clocks)
        conds.append({"status": {"$in": list(common.OPEN_STATUSES)}, "source": {"$ne": "history"}})
    elif open is False:
        conds.append({"status": {"$in": list(CLOSED)}})
    for key, val in (("priority", priority), ("company_id", company_id), ("serial_no", serial_no),
                     ("customer_code", customer_code), ("source", source)):
        if val:
            conds.append({key: val})
    if assigned_to:
        conds.append({"assigned_to.id": None if assigned_to == "none" else assigned_to})
    if q:
        conds.append(search(q, "number", "subject", "customer_name", "serial_no"))
    query = {"$and": conds}
    from app.modules.service.sla import warn_of
    warn = warn_of(await get("service_sla", DEFAULT_SLA))
    if open is True or sla:
        # SVC-13: open tickets come most urgent first (SLA minutes left, breached first); `sla` filters by the same
        # clock that Command Deck counts (SVC-02)
        from app.modules.service.sla import open_states
        rows = [(t, st) for t, st in await open_states(query) if not sla or st["state"] == sla]
        rows.sort(key=lambda r: (r[1]["minutes_left"] if r[1]["minutes_left"] is not None else 10 ** 9,
                                 r[0]["created_at"]))
        ids = [t["_id"] for t, _ in rows[skip:skip + limit]]
        docs = {t["_id"]: t async for t in db.tickets.find({"_id": {"$in": ids}}, LIST_FIELDS)}
        return {"items": [await with_sla(docs[i], warn) for i in ids if i in docs], "total": len(rows)}
    total = await db.tickets.count_documents(query)
    items = [await with_sla(t, warn) async for t in db.tickets.find(query, LIST_FIELDS).sort("created_at", -1)
             .skip(skip).limit(limit)]
    return {"items": items, "total": total}


class TicketIn(BaseModel):
    customer_code: str
    serial_no: str | None = None
    subject: str = Field(..., min_length=3, max_length=200)
    description: str = Field("", max_length=4000)
    priority: str = "normal"
    source: Literal["staff", "portal", "email"] = "staff"
    contact_id: str | None = None

    @field_validator("subject", mode="before")
    @classmethod
    def _subject(cls, v):
        return stripped(v, name="Subject", min_len=3)

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, v):
        return stripped(v, name="Description", required=False)


async def _machine(customer_code: str, serial_no: str | None) -> dict | None:
    if not serial_no:
        return None
    eq = await db.installed_equipment.find_one({"serial_no": serial_no.strip()})
    if not eq or eq.get("customer_code") != customer_code:
        raise HTTPException(400, f"Serial {serial_no} is not one of this customer's machines")
    return eq


async def after_create(t: dict, user: dict | None = None) -> None:
    """SLA clocks (if missing), AI triage and the false-urgency check for a new ticket from any channel."""
    if not (t.get("sla") or {}).get("resolution_due_at"):
        sla = await ai.new_sla(t, t.get("priority") or "normal")
        await db.tickets.update_one({"_id": t["_id"]}, {"$set": {"sla": sla}})
        t = {**t, "sla": sla}
    try:
        await ai.troubleshoot(t, user)
        await ai.check_false_urgency(await db.tickets.find_one({"_id": t["_id"]}), user)
    except Exception as e:  # triage is advice only; the ticket stands without it
        from app.ai import llm
        await llm.record_failure("ticket_triage", repr(e), {"ticket_id": t["_id"]})


async def open_from_channel(client: dict, *, subject: str, description: str, priority: str, source: str,
                            conversation_id: str | None, serial_no: str | None, created_by: dict,
                            extra: dict | None = None) -> dict | None:
    """A ticket raised by a customer channel (Teams agent, portal): stored here, then SLA and AI triage.
    Other modules create tickets only through this; the service desk's own form is create_ticket below."""
    tid = new_id("tkt")
    await db.tickets.insert_one({
        "_id": tid, "number": await seq.next_number("TK", client["company_id"]), "customer_code": client["customer_code"],
        "customer_name": client.get("customer_name"), "contact_id": client.get("contact_id"),
        "company_id": client["company_id"], "subject": subject[:200] or "Support request", "description": description[:4000],
        "priority": priority if priority in ("normal", "high") else "normal", "status": "open",
        "source": source if source in ("teams", "portal") else "teams", "conversation_id": conversation_id,
        "serial_no": serial_no, "created_by": created_by, "created_at": now(), **(extra or {})})
    saved = await db.tickets.find_one({"_id": tid})
    if saved:
        await after_create(saved)
    return saved


@router.post("/tickets")
async def create_ticket(body: TicketIn, user: dict = Depends(require("service", "create"))):
    common.check_priority(body.priority)
    cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    eq = await _machine(cust["code"], body.serial_no)
    if body.contact_id and not await db.contacts.find_one({"_id": body.contact_id, "customer_code": cust["code"]}):
        raise HTTPException(400, "That contact does not belong to this customer")
    contract = await common.active_contract(cust["code"], eq and eq["serial_no"])
    t = now()
    tid = new_id("tkt")
    doc = {"_id": tid, "number": await seq.next_number("TK", cust["company_id"]), "customer_code": cust["code"],
           "customer_name": cust.get("name"), "contact_id": body.contact_id, "company_id": cust["company_id"],
           "subject": body.subject.strip(), "description": body.description.strip(), "priority": body.priority,
           "status": "open" if common.is_manager(user) else "assigned", "source": body.source, "serial_no": eq and eq["serial_no"],
           "machine": {"serial_no": eq["serial_no"], "model": eq.get("model")} if eq else None,
           "contract_id": contract and contract["_id"],
           "sla": await common.sla_due(t, body.priority, contract and contract.get("tier")),
           # an engineer logging a job they found on site owns it; managers dispatch theirs
           "assigned_to": None if common.is_manager(user) else actor(user), "reopen_count": 0, "notes": [], "work_order_ids": [], "report_ids": [],
           "first_time_fix": None, "created_by": actor(user), "created_at": t,
           **({} if common.is_manager(user) else {"assigned_at": t, "first_response_at": t}),
           "events": [ai.event(user, "created", source=body.source, priority=body.priority)]}
    await db.tickets.insert_one(doc)
    await audit.log(user, "ticket.created", "ticket", tid, after={k: doc[k] for k in (
        "number", "customer_code", "serial_no", "subject", "priority", "source")}, company_id=doc["company_id"])
    await notify(title=f"New service ticket {doc['number']}: {cust.get('name')}", body=doc["subject"],
                 tier="urgent" if body.priority in ai.URGENT else "standard", roles=["service_manager"],
                 link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid)
    await after_create(doc, user)
    return await detail(await db.tickets.find_one({"_id": tid}))


# ---------- detail ----------

async def detail(t: dict) -> dict:
    d = await with_sla(t)
    serial = t.get("serial_no")
    eq = await db.installed_equipment.find_one({"serial_no": serial}) if serial else None
    d["machine"] = out(eq) if eq else t.get("machine")
    d["history"] = [{"id": h["_id"], "number": h.get("number"), "subject": h.get("subject"), "status": h.get("status"),
                     "priority": h.get("priority"), "created_at": h.get("created_at"), "resolved_at": h.get("resolved_at")}
                    async for h in db.tickets.find({"serial_no": serial, "_id": {"$ne": t["_id"]}})
                    .sort("created_at", -1).limit(20)] if serial else []
    contract = await db.service_contracts.find_one({"_id": t["contract_id"]}) if t.get("contract_id") else \
        await common.active_contract(t.get("customer_code"), serial)
    d["contract"] = out(contract) if contract else None
    d["work_orders"] = [{"id": w["_id"], "number": w.get("number"), "type": w.get("type"), "status": w.get("status"),
                         "engineer": w.get("engineer"), "scheduled_start": w.get("scheduled_start"),
                         "scheduled_end": w.get("scheduled_end")}
                        async for w in db.work_orders.find({"ticket_id": t["_id"]}).sort("scheduled_start", -1)]
    d["reports"] = [{"id": r["_id"], "number": r.get("number"), "severity": r.get("severity"), "fixed": r.get("fixed"),
                     "engineer": r.get("engineer"), "created_at": r.get("created_at"),
                     "summary": (r.get("findings") or "")[:200]}
                    async for r in db.service_reports.find({"ticket_id": t["_id"]}).sort("created_at", -1)]
    return d


@router.get("/tickets/{tid}")
async def get_ticket(tid: str, user: dict = Depends(require("service"))):
    return await detail(await common.get_ticket(tid, user))


# ---------- edit ----------

class TicketPatch(BaseModel):
    priority: str | None = None
    subject: str | None = Field(None, min_length=3, max_length=200)
    description: str | None = Field(None, max_length=4000)
    serial_no: str | None = None

    @field_validator("subject", mode="before")
    @classmethod
    def _subject(cls, v):
        return stripped(v, name="Subject", min_len=3)

    @field_validator("description", mode="before")
    @classmethod
    def _description(cls, v):
        return stripped(v, name="Description", required=False)

    @field_validator("serial_no", mode="before")
    @classmethod
    def _serial(cls, v):
        return v.strip() if isinstance(v, str) else v


@router.patch("/tickets/{tid}")
async def update_ticket(tid: str, body: TicketPatch, user: dict = Depends(require("service", "edit"))):
    if not common.is_manager(user):
        raise HTTPException(403, "Only a service manager can edit a ticket")
    t = await common.get_ticket(tid, user)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if not changes:
        raise HTTPException(400, "Nothing to change")
    if t["status"] in ("closed", "cancelled"):
        raise HTTPException(409, f"Ticket is {t['status']}")
    upd: dict = {}
    if "subject" in changes:
        upd["subject"] = changes["subject"].strip()
    if "description" in changes:
        upd["description"] = changes["description"].strip()
    if "serial_no" in changes and (changes["serial_no"] or None) != t.get("serial_no"):
        eq = await _machine(t["customer_code"], changes["serial_no"])  # "" clears the machine
        contract = await common.active_contract(t["customer_code"], eq and eq["serial_no"])
        upd.update({"serial_no": eq and eq["serial_no"],
                    "machine": {"serial_no": eq["serial_no"], "model": eq.get("model")} if eq else None,
                    "contract_id": contract and contract["_id"]})
        t_tier = {**t, "contract_id": upd["contract_id"], "sla": {"tier": contract and contract.get("tier")}}
        upd["sla"] = await ai.new_sla(t_tier, changes.get("priority") or t.get("priority") or "normal")
    raised = False
    if "priority" in changes and changes["priority"] != t.get("priority"):
        common.check_priority(changes["priority"])
        upd["priority"] = changes["priority"]
        if "sla" not in upd:
            upd["sla"] = await ai.new_sla(t, changes["priority"])
        order = {p: i for i, p in enumerate(("low", "normal", "high", "critical"))}
        raised = changes["priority"] in ai.URGENT and order[changes["priority"]] > order.get(t.get("priority"), 1)
    if not upd:
        return await detail(t)
    upd["updated_at"] = now()
    before = {k: t.get(k) for k in upd if k not in ("updated_at", "sla", "machine")}
    res = await db.tickets.update_one({"_id": tid, "status": t["status"]},
                                      {"$set": upd, "$push": {"events": ai.event(user, "edited", fields=sorted(before))}})
    if not res.modified_count:
        raise HTTPException(409, "The ticket changed meanwhile; reload and try again")
    await audit.log(user, "ticket.updated", "ticket", tid, before=before,
                    after={k: upd[k] for k in before}, company_id=t["company_id"])
    t = await db.tickets.find_one({"_id": tid})
    if raised:
        await ai.check_false_urgency(t, user)
    if "subject" in upd or "description" in upd or "serial_no" in upd:
        await ai.troubleshoot(t, user)
    return await detail(await db.tickets.find_one({"_id": tid}))


# ---------- status workflow ----------

class StatusIn(BaseModel):
    status: str
    note: str | None = Field(None, max_length=2000)


@router.post("/tickets/{tid}/status")
async def set_status(tid: str, body: StatusIn, user: dict = Depends(require("service", "edit"))):
    t = await common.get_ticket(tid, user)
    cur, to = t["status"], body.status
    if to not in common.STATUSES:
        raise HTTPException(400, f"status must be one of {', '.join(common.STATUSES)}")
    if to not in common.TRANSITIONS.get(cur, set()):
        raise HTTPException(409, f"A {cur.replace('_', ' ')} ticket cannot move to {to.replace('_', ' ')}")
    manager = common.is_manager(user)
    if not manager and to not in ENGINEER_TARGETS:
        raise HTTPException(403, "Only a service manager can make that change")
    if to == "assigned" and not (t.get("assigned_to") or {}).get("id"):
        raise HTTPException(400, "Assign an engineer first")
    n = now()
    reopen = cur in ("resolved", "closed") and to == "in_progress"
    st: dict = {"status": to, "updated_at": n}
    unset: dict = {}
    inc: dict = {}
    if to == "in_progress" and not t.get("started_at"):
        st["started_at"] = n
    if reopen:
        inc["reopen_count"] = 1
        st["first_time_fix"] = False
        unset = {"resolved_at": "", "closed_at": ""}
    if to == "resolved":
        st["resolved_at"] = n
        if t.get("first_time_fix") is None:
            st["first_time_fix"] = not (t.get("reopen_count") or 0)
    if to == "closed":
        st["closed_at"] = n
        if not t.get("resolved_at"):
            st["resolved_at"] = n
    if to == "cancelled":
        st["cancelled_at"] = n
    if to == "triaged":
        st["triaged_at"] = n
    push = {"events": ai.event(user, "status", **{"from": cur, "to": to, "note": body.note})}
    if body.note and body.note.strip():
        push["notes"] = {"at": n, "by": actor(user), "text": body.note.strip()}
    update = {"$set": st, "$push": push}
    if unset:
        update["$unset"] = unset
    if inc:
        update["$inc"] = inc
    res = await db.tickets.update_one({"_id": tid, "status": cur}, update)
    if not res.modified_count:
        raise HTTPException(409, "The ticket changed meanwhile; reload and try again")
    if body.note and body.note.strip():
        await db.tickets.update_one({"_id": tid, "first_response_at": None}, {"$set": {"first_response_at": n}})
    await audit.log(user, "ticket.reopened" if reopen else "ticket.status", "ticket", tid, before={"status": cur},
                    after={"status": to}, reason=body.note, company_id=t["company_id"])
    if to in ("cancelled", "closed") or (to == "resolved" and not reopen):
        from app.modules.service.workorders import cancel_for_ticket
        await cancel_for_ticket(t, user, f"Ticket {t.get('number')} {to}" + (f": {body.note.strip()}"
                                                                                  if body.note and body.note.strip() else ""))
    eng = (t.get("assigned_to") or {}).get("id")
    if reopen and eng and eng != user["_id"]:
        await notify(title=f"Ticket {t.get('number')} reopened", body=body.note or t.get("subject", ""),
                     tier="urgent" if t.get("priority") in ai.URGENT else "standard", user_ids=[eng],
                     link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid)
    return await detail(await db.tickets.find_one({"_id": tid}))


# ---------- notes ----------

class NoteIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    public: bool = False  # P25 (FLOW2-11): shared with the customer in the portal

    @field_validator("text", mode="before")
    @classmethod
    def _text(cls, v):
        return stripped(v, name="Note", min_len=1)


@router.post("/tickets/{tid}/notes")
async def add_note(tid: str, body: NoteIn, user: dict = Depends(require("service", "edit"))):
    t = await common.get_ticket(tid, user)
    n = now()
    note = {"at": n, "by": actor(user), "text": body.text.strip(), **({"public": True} if body.public else {})}
    await db.tickets.update_one({"_id": tid}, {"$push": {"notes": note, "events": ai.event(user, "note")},
                                               "$set": {"updated_at": n}})
    await db.tickets.update_one({"_id": tid, "first_response_at": None}, {"$set": {"first_response_at": n}})
    await audit.log(user, "ticket.note", "ticket", tid, after={"text": note["text"][:500]}, company_id=t["company_id"])
    return await detail(await db.tickets.find_one({"_id": tid}))


# ---------- service-scoped lookups for the new-ticket form ----------

@router.get("/customers")
async def customers(user: dict = Depends(require("service")), q: str | None = None,
                    limit: int = Query(20, ge=1, le=100)):
    f = {**scope_filter(user), **search(q, "code", "name")}
    return [{"code": c["code"], "name": c.get("name"), "company_id": c.get("company_id")}
            async for c in db.customers.find(f, {"code": 1, "name": 1, "company_id": 1}).sort("name", 1).limit(limit)]


@router.get("/customers/{code}/machines")
async def customer_machines(code: str, user: dict = Depends(require("service"))):
    if not await db.customers.find_one({"code": code, **scope_filter(user)}, {"_id": 1}):
        raise HTTPException(404, "Customer not found")
    return [{"serial_no": e["serial_no"], "model": e.get("model"), "install_date": e.get("install_date"),
             "warranty_end": e.get("warranty_end"), "site": e.get("site")}
            async for e in db.installed_equipment.find({"customer_code": code}).sort("install_date", -1)]
