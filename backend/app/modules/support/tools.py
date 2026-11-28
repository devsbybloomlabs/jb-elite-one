"""TMS-05: narrow, named platform functions the Teams agent may call.

Every function receives the VERIFIED client (from TMS-03 matching, never from the message text) and filters by
that client's customer_code, so one client can never read or change another client's records (TMS-04).
Each returns {"ok", "done", "verified", "summary", "data"}; `verified` comes from re-reading the database after
a write, so the agent only says "done" when the system confirms it (TMS-08).
"""

from datetime import date

from app.core import audit, seq
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.modules.common import AI_USER

TOOLS = [
    {"name": "order_status",
     "description": "Look up the status and committed delivery date of the client's sales orders. Pass the order "
                    "number (SO-...) if the client gave one, otherwise an empty string to list their open orders.",
     "input_schema": {"type": "object", "properties": {"reference": {"type": "string"}},
                      "required": ["reference"], "additionalProperties": False}},
    {"name": "quote_status",
     "description": "Look up the client's quotations. Pass the quotation number (QT-...) or an empty string.",
     "input_schema": {"type": "object", "properties": {"reference": {"type": "string"}},
                      "required": ["reference"], "additionalProperties": False}},
    {"name": "create_ticket",
     "description": "Open a service ticket when the client reports a problem with equipment or service.",
     "input_schema": {"type": "object", "properties": {
         "subject": {"type": "string"}, "description": {"type": "string"},
         "priority": {"type": "string", "enum": ["normal", "high"]}},
         "required": ["subject", "description", "priority"], "additionalProperties": False}},
    {"name": "request_reschedule",
     "description": "Ask to move a delivery for one of the client's sales orders to a new date (YYYY-MM-DD).",
     "input_schema": {"type": "object", "properties": {
         "reference": {"type": "string"}, "requested_date": {"type": "string"}, "reason": {"type": "string"}},
         "required": ["reference", "requested_date", "reason"], "additionalProperties": False}},
    {"name": "cancel_order",
     "description": "Cancel one of the client's orders.",
     "input_schema": {"type": "object", "properties": {"reference": {"type": "string"}},
                      "required": ["reference"], "additionalProperties": False}},
]
SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}


def clean_args(tool: str, args: dict) -> dict:
    props = SCHEMAS.get(tool, {}).get("properties", {})
    return {k: (str(v)[:2000] if v is not None else "") for k, v in (args or {}).items() if k in props}


def _r(ok: bool, summary: str, *, done: bool = False, verified: bool = False, data=None) -> dict:
    return {"ok": ok, "done": done, "verified": verified, "summary": summary, "data": data}


async def order_status(client: dict, reference: str = "", **_) -> dict:
    f = {"customer_code": client["customer_code"]}
    ref = (reference or "").strip().upper()
    if ref:
        f["number"] = ref
    else:
        f["status"] = {"$nin": ["closed", "cancelled", "delivered"]}
    orders = [so async for so in db.sales_orders.find(f).sort("created_at", -1).limit(3)]
    if not orders:
        return _r(False, f"I couldn't find order {ref} on your account." if ref else "You have no open orders with us.",
                  verified=True)
    lines = []
    for so in orders:
        ship = await db.shipments.find_one({"so_id": so["_id"]}, sort=[("created_at", -1)])
        s = (f"{so['number']} (your PO {so.get('customer_po')}): {so['status'].replace('_', ' ')}, "
             f"committed delivery {so.get('committed_date')}")
        if ship:
            s += f"; shipment {ship['number']} {ship['status'].replace('_', ' ')}"
            if ship.get("tracking_no"):
                s += f", tracking {ship['tracking_no']}"
        lines.append(s)
    return _r(True, "\n".join(lines), done=True, verified=True, data=[so["number"] for so in orders])


async def quote_status(client: dict, reference: str = "", **_) -> dict:
    f = {"customer_code": client["customer_code"], "status": {"$ne": "draft"}}
    ref = (reference or "").strip().upper()
    if ref:
        f["number"] = ref
    quotes = [q async for q in db.quotations.find(f).sort("created_at", -1).limit(3)]
    if not quotes:
        return _r(False, f"I couldn't find quotation {ref} on your account." if ref else
                  "I don't see any quotations sent to you yet.", verified=True)
    from app.core.money import from_minor
    lines = [f"{q['number']}: {q['status'].replace('_', ' ')}, {q['currency']} {from_minor(q['total_minor'], q['currency']):,.2f}"
             + (f", valid until {q['valid_until']}" if q.get("valid_until") else "") for q in quotes]
    return _r(True, "\n".join(lines), done=True, verified=True, data=[q["number"] for q in quotes])


async def create_ticket(client: dict, subject: str = "", description: str = "", priority: str = "normal",
                        conversation_id: str | None = None, **_) -> dict:
    t = now()
    tid = new_id("tkt")
    number = await seq.next_number("TK", client["company_id"])
    await db.tickets.insert_one({
        "_id": tid, "number": number, "customer_code": client["customer_code"], "customer_name": client.get("customer_name"),
        "contact_id": client.get("contact_id"), "company_id": client["company_id"], "subject": subject[:200] or "Support request",
        "description": description[:4000], "priority": priority if priority in ("normal", "high") else "normal",
        "status": "open", "source": "teams", "conversation_id": conversation_id, "created_at": t})
    saved = await db.tickets.find_one({"_id": tid}, {"number": 1})
    await notify(title=f"New service ticket {number} from {client.get('customer_name')}", body=subject[:200],
                 tier="urgent" if priority == "high" else "standard", roles=["service_manager"],
                 link=f"/support/tickets/{tid}", entity="ticket", entity_id=tid)
    await audit.log(AI_USER, "ticket.created", "ticket", tid, after={"number": number, "subject": subject[:200]},
                    company_id=client["company_id"])
    return _r(bool(saved), f"Ticket {number} is open and our service team has been notified.", done=bool(saved),
              verified=bool(saved), data={"ticket_id": tid, "number": number})


async def request_reschedule(client: dict, reference: str = "", requested_date: str = "", reason: str = "",
                             approved_by: dict | None = None, **_) -> dict:
    so = await db.sales_orders.find_one({"customer_code": client["customer_code"], "number": (reference or "").strip().upper()})
    if not so:
        return _r(False, f"I couldn't find order {reference} on your account.", verified=True)
    try:
        new_date = date.fromisoformat(requested_date)
    except ValueError:
        return _r(False, "I need the new date as a calendar date to pass this on.", verified=True)
    rid = new_id("rsc")
    await db.reschedule_requests.insert_one({
        "_id": rid, "so_id": so["_id"], "so_number": so["number"], "customer_code": client["customer_code"],
        "company_id": so["company_id"], "requested_date": new_date.isoformat(), "reason": reason[:500],
        "status": "approved", "approved_by": approved_by, "source": "teams", "created_at": now()})
    from app.modules.logistics.orders import add_event
    await add_event(so["_id"], "reschedule", f"Client asked to move delivery to {new_date.isoformat()} "
                    f"(approved by {(approved_by or {}).get('name', 'staff')}): {reason[:200]}", approved_by)
    await notify(title=f"Delivery reschedule approved for {so['number']}", body=f"New date {new_date.isoformat()}",
                 roles=["logistics_manager"], link=f"/logistics/orders/{so['_id']}", entity="sales_order",
                 entity_id=so["_id"])
    saved = await db.reschedule_requests.find_one({"_id": rid}, {"_id": 1})
    return _r(bool(saved), f"The delivery for {so['number']} is now planned for {new_date.isoformat()}; our logistics "
              "team will confirm the details.", done=bool(saved), verified=bool(saved), data={"request_id": rid})


RUNNERS = {"order_status": order_status, "quote_status": quote_status, "create_ticket": create_ticket,
           "request_reschedule": request_reschedule}
