"""TMS-05: narrow, named platform functions the Teams agent may call.

Every function receives the VERIFIED client (from TMS-03 matching, never from the message text) and filters by
that client's customer_code, so one client can never read or change another client's records (TMS-04).
Each returns {"ok", "done", "verified", "summary", "data"}; `verified` comes from re-reading the database after
a write, so the agent only says "done" when the system confirms it (TMS-08).
"""

from datetime import date

from app.core import audit, seq
from app.core.dates import local_today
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
    {"name": "technical_query",
     "description": "Answer a technical question about the client's own equipment (how to fix or check something, "
                    "what an alarm means). Pass the question and the machine serial number if the client gave one, "
                    "otherwise an empty string. Use create_ticket instead when they want an engineer or a ticket.",
     "input_schema": {"type": "object", "properties": {
         "question": {"type": "string"}, "serial_no": {"type": "string"}},
         "required": ["question", "serial_no"], "additionalProperties": False}},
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


def _actor(user: dict | None) -> dict:
    if not user:
        return {"id": AI_USER["_id"], "name": AI_USER.get("name"), "kind": "ai"}
    return {"id": user["_id"], "name": user.get("name"), "kind": user.get("kind", "user")}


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
                        conversation_id: str | None = None, source: str = "teams", serial_no: str | None = None,
                        actor_user: dict | None = None, **_) -> dict:
    """Also used by the customer portal (CSX-05): `source="portal"`, `actor_user` = the portal user."""
    t = now()
    tid = new_id("tkt")
    number = await seq.next_number("TK", client["company_id"])
    await db.tickets.insert_one({
        "_id": tid, "number": number, "customer_code": client["customer_code"], "customer_name": client.get("customer_name"),
        "contact_id": client.get("contact_id"), "company_id": client["company_id"], "subject": subject[:200] or "Support request",
        "description": description[:4000], "priority": priority if priority in ("normal", "high") else "normal",
        "status": "open", "source": source if source in ("teams", "portal") else "teams", "conversation_id": conversation_id,
        "serial_no": serial_no, "created_by": _actor(actor_user), "created_at": t})
    saved = await db.tickets.find_one({"_id": tid})
    if saved:  # P6: SLA clocks, AI troubleshooting suggestions and the false-urgency check
        from app.modules.service.tickets import after_create
        await after_create(saved)
    await notify(title=f"New service ticket {number} from {client.get('customer_name')}", body=subject[:200],
                 tier="urgent" if priority == "high" else "standard", roles=["service_manager"],
                 link=f"/service/tickets/{tid}", entity="ticket", entity_id=tid)
    await audit.log(actor_user or AI_USER, "ticket.created", "ticket", tid, after={"number": number, "subject": subject[:200]},
                    company_id=client["company_id"])
    return _r(bool(saved), f"Ticket {number} is open and our service team has been notified.", done=bool(saved),
              verified=bool(saved), data={"ticket_id": tid, "number": number})


async def technical_query(client: dict, question: str = "", serial_no: str = "", conversation_id: str | None = None,
                          **_) -> dict:
    """CSX-05: answer from the service troubleshooting helper, using only this client's machines and tickets."""
    from app.ai import gateway
    from app.modules.service import ai as service_ai
    question = (question or "").strip()
    if not question:
        return _r(False, "What would you like to know about your equipment?", verified=True)
    machines = [e async for e in db.installed_equipment.find({"customer_code": client["customer_code"]},
                                                             {"serial_no": 1, "model": 1})]
    serial = (serial_no or "").strip().upper()
    machine = None
    if serial:
        machine = next((m for m in machines if m["serial_no"].upper() == serial), None)
        if not machine:
            return _r(False, f"I couldn't find machine {serial} on your account. Could you check the serial number "
                             "on the handler's nameplate?", verified=True)
    elif len(machines) == 1:
        machine = machines[0]
    res = await service_ai.assist(question, serial_no=machine and machine["serial_no"],
                                  model=machine and machine.get("model"), customer_code=client["customer_code"],
                                  company_q={"company_id": client["company_id"]}, company_id=client["company_id"],
                                  task="technical_query", ref=conversation_id)
    dec = await gateway.decide("technical_query", confidence=res["confidence"],
                               proposed={"question": question[:500], "answer": res["answer"][:1000]},
                               context={"conversation_id": conversation_id, "serial_no": machine and machine["serial_no"]},
                               company_id=client["company_id"],
                               summary=f"{client.get('customer_name')}: {question[:150]}")
    if dec["outcome"] != "auto":
        return _r(False, "That's a good question for our service engineers. I've passed it to them and they will "
                         "reply here shortly. If the machine is down, reply \"open a ticket\" and I'll open a service "
                         "ticket now.", verified=True, data={"review_id": dec.get("review_id")})
    steps = [s["step"] for s in res["steps"][:3]]
    text = res["answer"]
    if steps:
        text += "\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    text += "\nIf this doesn't solve it, reply \"open a ticket\" and I'll open a service ticket for an engineer."
    await audit.log(AI_USER, "support.technical_answer", "support_conversation", conversation_id,
                    after={"question": question[:300], "serial_no": machine and machine["serial_no"],
                           "sources": [s.get("number") or s.get("title") for s in res["sources"]]},
                    company_id=client["company_id"])
    return _r(True, text, done=True, verified=True,
              data={"serial_no": machine and machine["serial_no"], "sources": res["sources"]})


async def _reschedule_target(client: dict, reference: str, requested_date: str):
    ref = (reference or "").strip().upper()
    if not ref:
        return None, None, "Which order should I reschedule? Please send the order number (SO-...)."
    so = await db.sales_orders.find_one({"customer_code": client["customer_code"], "number": ref})
    if not so:
        return None, None, f"I couldn't find order {ref} on your account."
    if so["status"] in ("delivered", "closed", "cancelled"):
        return None, None, f"Order {ref} is already {so['status']}, so its delivery can't be moved."
    try:
        new_date = date.fromisoformat((requested_date or "").strip())
    except ValueError:
        return None, None, "Which date would you like instead? Please send it as a date, for example 2027-01-15."
    if new_date <= local_today():
        return None, None, "The new delivery date needs to be in the future. Which date would suit you?"
    return so, new_date, None


async def precheck_reschedule(client: dict, reference: str = "", requested_date: str = "", **_) -> str | None:
    """Checked before asking staff, so they only see requests that can actually be done."""
    return (await _reschedule_target(client, reference, requested_date))[2]


async def request_reschedule(client: dict, reference: str = "", requested_date: str = "", reason: str = "",
                             approved_by: dict | None = None, **_) -> dict:
    so, new_date, problem = await _reschedule_target(client, reference, requested_date)
    if problem:
        return _r(False, problem, verified=True)
    by = approved_by or {"id": "ai-gateway", "name": "JB Elite AI"}
    old = so["committed_date"]
    rid = new_id("rsc")
    await db.reschedule_requests.insert_one({
        "_id": rid, "so_id": so["_id"], "so_number": so["number"], "customer_code": client["customer_code"],
        "company_id": so["company_id"], "old_date": old, "requested_date": new_date.isoformat(), "reason": reason[:500],
        "status": "approved", "approved_by": approved_by, "source": "teams", "created_at": now()})
    # same effect as Logistics "change committed date"
    await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"committed_date": new_date.isoformat(), "delayed": False,
                                                                   "delay_alerted": False, "updated_at": now()}})
    from app.modules.logistics.orders import add_event
    await add_event(so["_id"], "reschedule", f"Client asked to move delivery {old} -> {new_date.isoformat()} "
                    f"(approved by {by.get('name')}): {reason[:200]}", by)
    await audit.log(approved_by and {"type": "user", **approved_by} or AI_USER, "sales_order.commit_changed",
                    "sales_order", so["_id"], before={"committed_date": old},
                    after={"committed_date": new_date.isoformat()}, reason="Client reschedule via Teams",
                    company_id=so["company_id"])
    await notify(title=f"Delivery moved for {so['number']}", body=f"{old} -> {new_date.isoformat()} at the client's request",
                 roles=["logistics_manager"], link=f"/logistics/orders/{so['_id']}", entity="sales_order",
                 entity_id=so["_id"])
    saved = await db.sales_orders.find_one({"_id": so["_id"]}, {"committed_date": 1})
    ok = bool(saved) and saved["committed_date"] == new_date.isoformat()
    return _r(ok, f"Done: the committed delivery for {so['number']} is now {new_date.isoformat()} (was {old}).",
              done=ok, verified=ok, data={"request_id": rid})


PRECHECKS = {"request_reschedule": precheck_reschedule}
RUNNERS = {"order_status": order_status, "quote_status": quote_status, "create_ticket": create_ticket,
           "technical_query": technical_query, "request_reschedule": request_reschedule}
