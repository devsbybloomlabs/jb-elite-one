"""CSX-03..05 what a signed-in customer sees: orders with delivery tracking, quotations and RFQs, machines and
service tickets. Every query is filtered by the user's `customer_code` (another customer's ID answers 404, so IDs are
never confirmed) and every route checks the user's portal section first. Responses are allowlists: no cost, margin,
supplier, internal notes, AI triage or staff details beyond a first name."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.core.auth import portal_user
from app.modules.common import actor, search
from app.modules.logistics.orders import DONE_SO, FULFILLED_SO, STATUS_TEXT
from app.modules.logistics.tracking import view as tracking_view
from app.modules.portal import common as pc
from app.modules.sales.pipeline import new_opportunity
from app.modules.service import machine_ai
from app.modules.service.tickets import with_sla
from app.modules.support import tools as support_tools

router = APIRouter()

QUOTE_VISIBLE = ("sent", "accepted", "lost", "expired")  # never drafts or internal approval states
RFQ_STAGE = {"lead": "Received", "rfq": "Received", "quoted": "Quoted", "won": "Ordered", "lost": "Closed"}
from app.modules.service.common import OPEN_STATUSES as TICKET_OPEN  # noqa: E402  one definition of an open ticket


async def _can(user: dict, name: str) -> bool:
    return user.get("portal_role") in (await pc.visibility())[name]


def _page(limit: int, skip: int) -> tuple[int, int]:
    return max(1, min(limit, 100)), max(0, skip)


# ---------- CSX-04 orders and deliveries ----------

def _ship(s: dict) -> dict:
    v = tracking_view(s)
    return {**pc.pick(v, "number", "carrier", "tracking_no", "status", "tracking_status", "eta", "committed_date",
                      "delivered_date", "delayed", "refreshed_at"),
            "id": s["_id"], "dispatched_date": s.get("dispatched_date"), "mode": s.get("mode"),
            "lines": [pc.pick(ln, "sku", "description", "qty") for ln in s.get("lines") or []],
            "events": [pc.pick(e, "at", "status", "location", "description") for e in v["events"]]}


def _order(so: dict, prices: bool) -> dict:
    expected = so.get("predicted_date") if so.get("at_risk") and so.get("predicted_date") else so.get("committed_date")
    d = {**pc.pick(so, "number", "customer_po", "po_date", "status", "committed_date", "delivered_date", "created_at"),
         "id": so["_id"], "status_text": STATUS_TEXT.get(so.get("status"), (so.get("status") or "").replace("_", " ")),
         "expected_date": expected, "delayed": bool(so.get("delayed") or so.get("at_risk"))}
    line_fields = ("sku", "description", "qty", "shipped_qty") + (("unit_price_minor", "line_total_minor") if prices else ())
    d["lines"] = [pc.pick(ln, *line_fields) for ln in so.get("lines") or []]
    if prices:
        d.update(pc.pick(so, "currency", "total_minor"))
    return d


@router.get("/orders")
async def orders(user: dict = Depends(portal_user), q: str | None = None, status: str | None = None,
                 limit: int = Query(25), skip: int = Query(0)):
    await pc.section(user, "orders")
    limit, skip = _page(limit, skip)
    f = {"customer_code": user["customer_code"], **search(q, "number", "customer_po")}
    if status == "open":
        f["status"] = {"$nin": list(DONE_SO)}
    elif status == "delivered":
        f["status"] = {"$in": list(FULFILLED_SO)}
    prices = await _can(user, "pricing")
    total = await db.sales_orders.count_documents(f)
    rows = await db.sales_orders.find(f, {"events": 0}).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    latest: dict[str, dict] = {}
    async for s in db.shipments.find({"so_id": {"$in": [r["_id"] for r in rows]}}).sort("created_at", 1):
        latest[s["so_id"]] = s
    items = []
    for so in rows:
        d = _order(so, prices)
        s = latest.get(so["_id"])
        d["latest_shipment"] = pc.pick(s, "number", "carrier", "tracking_no", "status", "eta", "delivered_date") if s else None
        items.append(d)
    return {"items": items, "total": total, "prices": prices}


@router.get("/orders/{oid}")
async def order(oid: str, user: dict = Depends(portal_user)):
    await pc.section(user, "orders")
    so = await db.sales_orders.find_one({"_id": oid, "customer_code": user["customer_code"]}, {"events": 0})
    if not so:
        raise HTTPException(404, "Order not found")
    prices = await _can(user, "pricing")
    ships = [_ship(s) async for s in db.shipments.find({"so_id": oid}).sort("created_at", 1)]
    shipped_all = bool(so.get("lines")) and all(ln.get("shipped_qty", 0) >= ln["qty"] for ln in so["lines"])
    d = _order(so, prices)
    d["shipments"] = ships
    shipped = shipped_all or so.get("status") in ("shipped", "delivered", "closed")
    sent = [s for s in ships if s.get("dispatched_date")]
    # a step carries a date only when it happened; a part shipment reads "Partly shipped" with a half mark (PLAT-32)
    partly = not shipped and (so.get("status") == "partially_shipped" or bool(sent))
    d["milestones"] = [
        {"key": "po", "label": "Order received", "done": True, "date": so.get("po_date")},
        {"key": "ready", "label": "Packed", "done": so.get("status") in ("ready", "partially_shipped", "shipped", "delivered", "closed"),
         "date": None},
        {"key": "shipped", "label": "Partly shipped" if partly else "Shipped", "done": shipped, "partial": partly,
         "date": (sent[-1]["dispatched_date"] if sent else None) if (shipped or partly) else None},
        {"key": "delivered", "label": "Delivered", "done": so.get("status") in ("delivered", "closed"),
         "date": so.get("delivered_date")},
    ]
    d["prices"] = prices
    return d


# ---------- CSX-03 pricing: quotations and RFQs ----------

def _quote(qt: dict, lines: bool = False) -> dict:
    d = {**pc.pick(qt, "number", "status", "currency", "total_minor", "valid_until", "sent_at", "accepted_at",
                   "lead_time_days", "customer_po", "created_at"), "id": qt["_id"],
         "po_sent": pc.pick(qt["portal_po"], "number", "at") if qt.get("portal_po") else None}
    if lines:
        d["lines"] = [pc.pick(ln, "sku", "description", "qty", "unit_price_minor", "discount_pct", "line_total_minor",
                              "lead_time_days", "eta") for ln in qt.get("lines") or []]
    else:
        d["line_count"] = len(qt.get("lines") or [])
    return d


@router.get("/quotes")
async def quotes(user: dict = Depends(portal_user), q: str | None = None, status: str | None = None,
                 limit: int = Query(25), skip: int = Query(0)):
    await pc.section(user, "pricing")
    limit, skip = _page(limit, skip)
    st = [s for s in (status or "").split(",") if s in QUOTE_VISIBLE] or list(QUOTE_VISIBLE)
    f = {"customer_code": user["customer_code"], "status": {"$in": st}, **search(q, "number", "customer_po")}
    total = await db.quotations.count_documents(f)
    items = [_quote(x) async for x in db.quotations.find(f, {"lines.reserved": 0}).sort("created_at", -1).skip(skip).limit(limit)]
    return {"items": items, "total": total}


@router.get("/quotes/{qid}")
async def quote(qid: str, user: dict = Depends(portal_user)):
    await pc.section(user, "pricing")
    qt = await db.quotations.find_one({"_id": qid, "customer_code": user["customer_code"], "status": {"$in": list(QUOTE_VISIBLE)}})
    if not qt:
        raise HTTPException(404, "Quotation not found")
    return _quote(qt, lines=True)


class PortalPoIn(BaseModel):
    number: str = Field(..., min_length=2, max_length=60)
    note: str | None = Field(None, max_length=1000)


@router.post("/quotes/{qid}/po")
async def send_po(qid: str, body: PortalPoIn, user: dict = Depends(portal_user)):
    """P24 (FLOW-7): the customer accepts a sent quotation by giving its PO number here. The sales rep is told and
    records it (which raises the sales order) with the number already filled in; nothing is ordered until they do."""
    await pc.section(user, "pricing")
    t = now()
    who = {"id": user["_id"], "name": user.get("name"), "email": user["email"]}
    qt = await db.quotations.find_one_and_update(
        {"_id": qid, "customer_code": user["customer_code"], "status": "sent"},
        {"$set": {"portal_po": {"number": body.number.strip(), "note": (body.note or "").strip() or None, "by": who, "at": t}}},
        return_document=True)
    if not qt:
        raise HTTPException(409, "This quotation can't take a purchase order now. Contact your JB Elite account manager.")
    owner = (qt.get("created_by") or {}).get("id")
    await notify(title=f"Customer PO {body.number.strip()} for {qt['number']}", body=f"{user.get('name')} ({qt.get('customer_name')}) sent it from the portal",
                 user_ids=[owner] if owner else None, roles=None if owner else ["sales_manager"],
                 link=f"/sales/quotations/{qid}", entity="quotation", entity_id=qid)
    return _quote(qt, lines=True)


class RfqLine(BaseModel):
    sku: str | None = Field(None, max_length=60)
    description: str = Field(..., min_length=2, max_length=300)
    qty: int = Field(..., gt=0, le=1_000_000)


class RfqIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=150)
    reference: str | None = Field(None, max_length=60)
    needed_by: date | None = None
    notes: str | None = Field(None, max_length=2000)
    items: list[RfqLine] = Field(..., min_length=1, max_length=50)


def _rfq_out(o: dict, quotes: dict[str, dict]) -> dict:
    rfq = o.get("rfq") or {}
    return {"id": o["_id"], "number": o.get("number"), "title": o.get("title"), "status": RFQ_STAGE.get(o.get("stage"), "Received"),
            "reference": rfq.get("reference"), "needed_by": rfq.get("needed_by"), "notes": rfq.get("notes"),
            "items": [{"sku": i.get("sku"), "description": i.get("note"), "qty": i.get("qty")} for i in rfq.get("items") or []],
            "requested_by": pc.first_name(o.get("portal_user")), "created_at": o.get("created_at"),
            "quotes": [quotes[q] for q in o.get("quotation_ids") or [] if q in quotes]}


@router.get("/rfqs")
async def rfqs(user: dict = Depends(portal_user), limit: int = Query(25), skip: int = Query(0)):
    await pc.section(user, "pricing")
    limit, skip = _page(limit, skip)
    f = {"customer_code": user["customer_code"], "source": "portal"}
    total = await db.opportunities.count_documents(f)
    rows = await db.opportunities.find(f).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    qids = [q for o in rows for q in o.get("quotation_ids") or []]
    quotes_by = {x["_id"]: {"id": x["_id"], "number": x["number"], "status": x["status"]}
                 async for x in db.quotations.find({"_id": {"$in": qids}, "status": {"$in": list(QUOTE_VISIBLE)}},
                                                   {"number": 1, "status": 1})}
    return {"items": [_rfq_out(o, quotes_by) for o in rows], "total": total}


@router.post("/rfq")
async def create_rfq(body: RfqIn, user: dict = Depends(portal_user)):
    """RFQ from the portal: a pipeline opportunity at the RFQ stage with source "portal", owned by the account owner."""
    await pc.section(user, "pricing")
    cust = await db.customers.find_one({"code": user["customer_code"]})
    owner = await db.users.find_one({"email": cust.get("account_owner_email"), "kind": {"$ne": "customer"}, "active": True}) \
        if cust.get("account_owner_email") else None
    owner = owner or await db.users.find_one({"role_ids": "sales_manager", "active": True}, sort=[("created_at", 1)])
    rfq = {"reference": (body.reference or "").strip() or None, "received_at": local_today().isoformat(),
           "needed_by": body.needed_by.isoformat() if body.needed_by else None, "notes": (body.notes or "").strip() or None,
           "items": [{"sku": (i.sku or "").strip().upper() or None, "qty": i.qty, "note": i.description.strip()} for i in body.items],
           "channel": "portal"}
    opp = await new_opportunity(user, cust, title=body.title.strip(), currency=cust.get("currency") or "PHP", rfq=rfq,
                                source="portal", owner=actor(owner) if owner else None,
                                extra={"portal_user": {"id": user["_id"], "name": user.get("name"), "email": user["email"]}})
    if owner:
        await notify(title=f"Portal RFQ {opp['number']} from {cust.get('name')}", body=body.title.strip(),
                     user_ids=[owner["_id"]], link=f"/intel/deals?opp={opp['_id']}", entity="opportunity", entity_id=opp["_id"])
    return _rfq_out(opp, {})


# ---------- CSX-05 machines ----------

def _machine(eq: dict) -> dict:
    return {**pc.pick(eq, "serial_no", "model", "manufacturer", "install_date", "site"), "id": eq["serial_no"]}


@router.get("/machines")
async def machines(user: dict = Depends(portal_user), q: str | None = None):
    await pc.section(user, "machines")
    f = {"customer_code": user["customer_code"], **search(q, "serial_no", "model", "site")}
    items = [_machine(e) async for e in db.installed_equipment.find(f).sort("serial_no", 1).limit(500)]
    serials = [m["serial_no"] for m in items]
    open_t: dict[str, int] = {}
    async for t in db.tickets.find({"customer_code": user["customer_code"], "serial_no": {"$in": serials},
                                    "status": {"$in": list(TICKET_OPEN)}}, {"serial_no": 1}):
        open_t[t["serial_no"]] = open_t.get(t["serial_no"], 0) + 1
    for m in items:
        m["open_tickets"] = open_t.get(m["serial_no"], 0)
    return {"items": items, "total": len(items)}


@router.get("/machines/{serial}")
async def machine(serial: str, user: dict = Depends(portal_user)):
    await pc.section(user, "machines")
    eq = await db.installed_equipment.find_one({"serial_no": serial, "customer_code": user["customer_code"]})
    if not eq:
        raise HTTPException(404, "Machine not found")
    d = _machine(eq)
    try:
        pred = await machine_ai.prediction(eq)
        d["parts"] = [pc.pick(p, "sku", "description", "last_replaced", "predicted_due", "days_left", "risk")
                      for p in pred["parts"][:20]]
    except Exception:  # prediction is advice; the machine page stands without it
        d["parts"] = []
    if await _can(user, "tickets"):
        d["tickets"] = [_ticket_row(await with_sla(t)) async for t in db.tickets.find(
            {"customer_code": user["customer_code"], "serial_no": serial}, {"events": 0, "notes": 0, "ai": 0})
            .sort("created_at", -1).limit(20)]
    return d


# ---------- CSX-05 tickets ----------

def _ticket_row(t: dict) -> dict:
    s = t.get("sla_state") or {}
    return {**pc.pick(t, "number", "subject", "status", "priority", "serial_no", "source", "created_at", "resolved_at"),
            "id": t["id"], "engineer": pc.first_name(t.get("assigned_to")),
            "sla": {"state": s.get("state"), "response_due_at": s.get("response_due_at"),
                    "resolution_due_at": s.get("resolution_due_at")}}


def _public_events(t: dict) -> list[dict]:
    out = [{"at": t.get("created_at"), "text": "Ticket raised" + (" in the portal" if t.get("source") == "portal" else "")}]
    for e in t.get("events") or []:
        if e.get("type") == "status" and e.get("to"):
            out.append({"at": e["at"], "text": f"Status changed to {e['to'].replace('_', ' ')}"})
        elif e.get("type") == "assigned":
            name = pc.first_name(e.get("engineer") or e.get("to"))
            out.append({"at": e["at"], "text": f"Engineer assigned{': ' + name if name else ''}"})
    return sorted(out, key=lambda e: e["at"] or now(), reverse=True)


async def _ticket_detail(t: dict) -> dict:
    d = _ticket_row(await with_sla(t))
    d["description"] = t.get("description")
    d["raised_by"] = pc.first_name(t.get("created_by"))
    d["events"] = _public_events(t)
    # P25 (FLOW2-11): the conversation the customer sees: their replies and notes staff shared with them
    d["messages"] = [{"at": n["at"], "text": n["text"], "from_customer": bool(n.get("from_customer")),
                      "by": pc.first_name(n.get("by")) if not n.get("from_customer") else (n.get("by") or {}).get("name")}
                     for n in t.get("notes") or [] if n.get("public") or n.get("from_customer")]
    d["can_reply"] = t.get("status") in TICKET_OPEN
    ra = t.get("resolved_at")  # P28 (FLOW4-14): "This did not fix it" while it is resolved, not closed
    d["can_reopen"] = bool(t.get("status") == "resolved" and ra and (now() - (ra if ra.tzinfo else ra.replace(tzinfo=now().tzinfo))).days <= PORTAL_REOPEN_DAYS)
    d["visits"] = [{"scheduled_start": w.get("scheduled_start"), "status": w.get("status"),
                    "engineer": pc.first_name(w.get("engineer"))}
                   async for w in db.work_orders.find({"ticket_id": t["_id"]}).sort("scheduled_start", -1).limit(10)]
    return d


@router.get("/tickets")
async def tickets(user: dict = Depends(portal_user), status: str | None = None, q: str | None = None,
                  limit: int = Query(25), skip: int = Query(0)):
    await pc.section(user, "tickets")
    limit, skip = _page(limit, skip)
    f = {"customer_code": user["customer_code"], **search(q, "number", "subject", "serial_no")}
    if status == "open":
        f["status"] = {"$in": list(TICKET_OPEN)}
    elif status == "closed":
        f["status"] = {"$nin": list(TICKET_OPEN)}
    total = await db.tickets.count_documents(f)
    items = [_ticket_row(await with_sla(t)) async for t in db.tickets.find(f, {"events": 0, "notes": 0, "ai": 0})
             .sort("created_at", -1).skip(skip).limit(limit)]
    return {"items": items, "total": total}


@router.get("/tickets/{tid}")
async def ticket(tid: str, user: dict = Depends(portal_user)):
    await pc.section(user, "tickets")
    t = await db.tickets.find_one({"_id": tid, "customer_code": user["customer_code"]})
    if not t:
        raise HTTPException(404, "Ticket not found")
    return await _ticket_detail(t)


class ReplyIn(BaseModel):
    text: str = Field(..., min_length=2, max_length=4000)


@router.post("/tickets/{tid}/replies")
async def reply_ticket(tid: str, body: ReplyIn, user: dict = Depends(portal_user)):
    """P25 (FLOW2-11): the customer adds to an open ticket; the engineer (or the service managers) are told."""
    await pc.section(user, "tickets")
    t = await db.tickets.find_one({"_id": tid, "customer_code": user["customer_code"]})
    if not t:
        raise HTTPException(404, "Ticket not found")
    if t.get("status") not in TICKET_OPEN:
        raise HTTPException(409, "This ticket is closed. Open a new one if you need more help.")
    text = body.text.strip()
    if len(text) < 2:
        raise HTTPException(400, "Write a message first")
    n = now()
    note = {"at": n, "by": {"id": user["_id"], "name": user.get("name")}, "text": text, "from_customer": True}
    await db.tickets.update_one({"_id": tid}, {"$push": {"notes": note, "events": {"at": n, "by": note["by"], "type": "customer_reply"}},
                                               "$set": {"updated_at": n}})
    eng = (t.get("assigned_to") or {}).get("id")
    await notify(title=f"Customer replied on {t.get('number')}", body=text[:200], user_ids=[eng] if eng else None,
                 roles=None if eng else ["service_manager"], link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid)
    from app.core import audit
    await audit.log(user, "ticket.customer_reply", "ticket", tid, company_id=t.get("company_id"))
    return await _ticket_detail(await db.tickets.find_one({"_id": tid}))


PORTAL_REOPEN_DAYS = 14  # PLACEHOLDER: how long after "resolved" a customer can say it did not fix it


class ReopenTicketIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=4000)


@router.post("/tickets/{tid}/reopen")
async def reopen_ticket(tid: str, body: ReopenTicketIn, user: dict = Depends(portal_user)):
    """P28 (FLOW4-14): "This did not fix it". A resolved ticket (not yet closed, within PORTAL_REOPEN_DAYS) goes back to in
    progress through the same transition staff use: the reopen counts against first-time fix and the SLA story stays on
    one ticket instead of a new one."""
    await pc.section(user, "tickets")
    t = await db.tickets.find_one({"_id": tid, "customer_code": user["customer_code"]})
    if not t:
        raise HTTPException(404, "Ticket not found")
    n = now()
    resolved_at = t.get("resolved_at")
    if t.get("status") != "resolved" or not resolved_at or (n - (resolved_at if resolved_at.tzinfo else resolved_at.replace(tzinfo=n.tzinfo))).days > PORTAL_REOPEN_DAYS:
        raise HTTPException(409, "This ticket can't be reopened now. Open a new ticket and mention the old one.")
    text = body.text.strip()
    who = {"id": user["_id"], "name": user.get("name")}
    res = await db.tickets.update_one({"_id": tid, "status": "resolved"}, {
        "$set": {"status": "in_progress", "first_time_fix": False, "updated_at": n},
        "$unset": {"resolved_at": "", "closed_at": ""}, "$inc": {"reopen_count": 1},
        "$push": {"notes": {"at": n, "by": who, "text": text, "from_customer": True},
                  "events": {"at": n, "by": who, "type": "status", "from": "resolved", "to": "in_progress", "note": text}}})
    if not res.modified_count:
        raise HTTPException(409, "The ticket changed meanwhile; reload it")
    eng = (t.get("assigned_to") or {}).get("id")
    await notify(title=f"Customer says {t.get('number')} is not fixed", body=text[:200], tier="urgent",
                 user_ids=[eng] if eng else None, roles=None if eng else ["service_manager"],
                 link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid, company_id=t.get("company_id"))
    from app.core import audit
    await audit.log(user, "ticket.reopened", "ticket", tid, before={"status": "resolved"}, after={"status": "in_progress"},
                    reason=text[:200], company_id=t.get("company_id"))
    return await _ticket_detail(await db.tickets.find_one({"_id": tid}))


class TicketIn(BaseModel):
    subject: str = Field(..., min_length=3, max_length=200)
    description: str = Field("", max_length=4000)
    priority: str = Field("normal", pattern="^(normal|high)$")
    serial_no: str | None = Field(None, max_length=80)


@router.post("/tickets")
async def create_ticket(body: TicketIn, user: dict = Depends(portal_user)):
    """Technical query or service ticket. Same path as Teams tickets: SLA clocks and AI triage via `after_create`,
    the service managers are notified, nobody is assigned until a manager dispatches it."""
    await pc.section(user, "tickets")
    if not body.subject.strip():
        raise HTTPException(400, "Subject is required")
    eq = None
    if body.serial_no and body.serial_no.strip():
        eq = await db.installed_equipment.find_one({"serial_no": body.serial_no.strip(), "customer_code": user["customer_code"]})
        if not eq:
            raise HTTPException(404, "Machine not found")
    cust = await db.customers.find_one({"code": user["customer_code"]}, {"code": 1, "name": 1, "company_id": 1})
    contact = await db.contacts.find_one({"customer_code": cust["code"], "email": user["email"]}, {"_id": 1})
    client = {"customer_code": cust["code"], "customer_name": cust.get("name"), "company_id": cust["company_id"],
              "contact_id": contact and contact["_id"]}
    extra = {"machine": {"serial_no": eq["serial_no"], "model": eq.get("model")} if eq else None, "assigned_to": None,
             "portal_user": {"id": user["_id"], "name": user.get("name"), "email": user["email"]},
             "events": [{"at": now(), "by": {"id": user["_id"], "name": user.get("name")}, "type": "created",
                         "source": "portal", "priority": body.priority}]}
    r = await support_tools.create_ticket(client, subject=body.subject.strip(), description=body.description.strip(),
                                          priority=body.priority, source="portal", serial_no=eq and eq["serial_no"],
                                          actor_user=user, extra=extra)
    if not r["ok"]:
        raise HTTPException(500, "The ticket could not be saved. Try again.")
    tid = r["data"]["ticket_id"]
    return await _ticket_detail(await db.tickets.find_one({"_id": tid}))
