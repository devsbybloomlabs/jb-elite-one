"""COM-02 / AI-02: read every inbound email (and messaging-channel message), match the sender, categorize,
route to the right person (COM-05), escalate what the AI can't handle (COM-06), then run the category's
automation: RFQ to draft quotation (COM-03), supplier commitments (COM-08), drafted reply (COM-04).
"""

import logging
import re

from pymongo.errors import DuplicateKeyError

from app.ai import gateway, llm, mock_rules
from app.ai.safety import UNTRUSTED_RULE, injection_signals, untrusted
from app.core import audit, jobs
from app.core.db import db
from app.core.ids import new_id, now
from app.integrations.m365 import mail
from app.modules.comms import replies, rfq, suppliers
from app.modules.comms.routing import CATEGORIES, route
from app.modules.common import AI_USER

log = logging.getLogger(__name__)

CAT_SCHEMA = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": CATEGORIES},
        "confidence": {"type": "number", "description": "0-1"},
        "priority": {"type": "string", "enum": ["high", "normal"]},
        "summary": {"type": "string", "description": "One line for the inbox list"},
        "entities": {"type": "object", "properties": {
            "po_numbers": {"type": "array", "items": {"type": "string"}},
            "so_numbers": {"type": "array", "items": {"type": "string"}},
            "qt_numbers": {"type": "array", "items": {"type": "string"}},
            "skus": {"type": "array", "items": {"type": "string"}}},
            "required": ["po_numbers", "so_numbers", "qt_numbers", "skus"], "additionalProperties": False},
    },
    "required": ["category", "confidence", "priority", "summary", "entities"],
    "additionalProperties": False,
}
CAT_SYSTEM = (
    "You sort emails arriving at JB Elite, a semiconductor test-equipment distributor. Categories: rfq (customer "
    "asks for a price or quotation), order_status (customer asks about an existing order or delivery), "
    "supplier_update (a supplier reports ship dates, delays or readiness of JB Elite purchase orders), complaint "
    "(something is wrong with equipment, delivery or service), invoice (invoices, payments, statements), general "
    "(anything else needing a person), spam (marketing or junk). Priority is high for complaints, line-down or "
    "urgent requests. " + UNTRUSTED_RULE)
DEFAULT_COMPANY = "JBE-PH"


EMAIL_RX = re.compile(r"^[^@\s]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")


def _digits(v: str) -> str:
    return re.sub(r"\D", "", v or "")


async def identify(address: str) -> tuple[dict, str]:
    """Match a sender to a contact, supplier or staff member. Only an exact address (or, for messaging
    channels, an exact phone number) counts as a full match. A supplier matched by domain only is marked
    `domain_only` and the AI won't act on its emails without a person."""
    email = (address or "").strip().lower()
    if not EMAIL_RX.match(email):
        digits = _digits(email)
        if len(digits) >= 7:
            async for con in db.contacts.find({"phone": {"$exists": True}, "active": {"$ne": False}}, {"phone": 1, "customer_code": 1, "name": 1,
                                                                             "company_id": 1}):
                if _digits(con.get("phone", "")) == digits:
                    cust = await db.customers.find_one({"code": con["customer_code"]}, {"name": 1})
                    return ({"type": "customer", "customer_code": con["customer_code"],
                             "customer_name": (cust or {}).get("name"), "contact_id": con["_id"], "name": con["name"]},
                            con.get("company_id") or DEFAULT_COMPANY)
        return {"type": "unknown"}, DEFAULT_COMPANY
    con = await db.contacts.find_one({"email": email, "active": {"$ne": False}})  # a deactivated person is no longer known
    if con:
        cust = await db.customers.find_one({"code": con["customer_code"]}, {"name": 1, "company_id": 1})
        return ({"type": "customer", "customer_code": con["customer_code"], "customer_name": (cust or {}).get("name"),
                 "contact_id": con["_id"], "name": con["name"]}, con.get("company_id") or DEFAULT_COMPANY)
    sup = await db.suppliers.find_one({"email": email})
    domain_only = False
    if not sup:
        domain = email.split("@", 1)[1]
        sup = await db.suppliers.find_one({"email": {"$regex": f"@{re.escape(domain)}$", "$options": "i"}})
        domain_only = bool(sup)
    if sup:
        return ({"type": "supplier", "supplier_code": sup["code"], "supplier_name": sup["name"], "name": sup["name"],
                 "domain_only": domain_only}, sup.get("company_id") or DEFAULT_COMPANY)
    user = await db.users.find_one({"email": email}, {"name": 1, "company_ids": 1})
    if user:
        cos = [c for c in user.get("company_ids", []) if c != "*"]
        return {"type": "internal", "user_id": user["_id"], "name": user.get("name")}, cos[0] if cos else DEFAULT_COMPANY
    return {"type": "unknown"}, DEFAULT_COMPANY


async def ingest(raw: dict, channel: str = "email") -> tuple[dict, bool]:
    """Store one inbound message. Returns (message, is_new); the same external id is never stored twice."""
    sender, company = await identify(raw.get("from_email", ""))
    if channel == "email" and raw.get("auth_ok") is False and sender.get("type") != "unknown":
        # P28 (SEC4-4): the mailbox says SPF/DKIM/DMARC did not vouch for this From address: it may be forged, so it is
        # an unknown sender (a person reads it; no automatic quotation, reservation or reminder).
        sender, company = {"type": "unknown", "unverified_from": True, "claimed_type": sender.get("type")}, DEFAULT_COMPANY
    t = now()
    doc = {"_id": new_id("msg"), "external_id": f"{channel}:{raw['message_id']}", "channel": channel, "direction": "in",
           "from_email": (raw.get("from_email") or "").lower(), "from_name": raw.get("from_name"),
           "subject": raw.get("subject") or "", "body": raw.get("body") or "", "received_at": raw.get("received_at") or t,
           "sender": sender, "company_id": company, "status": "new", "category": None, "links": {}, "actions": [],
           "draft_reply": None, "created_at": t, "updated_at": t}
    try:
        await db.messages.insert_one(doc)
    except DuplicateKeyError:
        return await db.messages.find_one({"external_id": doc["external_id"]}), False
    await audit.log(AI_USER, "message.received", "message", doc["_id"],
                    after={"from": doc["from_email"], "subject": doc["subject"], "channel": channel}, company_id=company)
    return doc, True


async def categorize(msg: dict) -> dict:
    prompt = (f"Sender type: {msg['sender']['type']}\nSender: {msg.get('from_name') or ''} <{msg['from_email']}>\n"
              f"Subject: {msg.get('subject', '')}\n\n" + untrusted(msg.get("body", ""), msg["channel"]))
    data = await llm.structured("categorize_message", CAT_SYSTEM, prompt, CAT_SCHEMA, fast=True,
                                company_id=msg.get("company_id"), ref=msg["_id"])
    found = mock_rules.entities(f"{msg.get('subject', '')}\n{msg.get('body', '')}")
    if data is None:
        return {"category": "general", "confidence": 0.0, "priority": "normal", "summary": msg.get("subject") or "",
                "entities": found, "failed": True}
    ents = data.get("entities") or {}
    data["entities"] = {k: sorted(set(ents.get(k) or []) | set(found[k])) for k in found}
    if data.get("category") not in CATEGORIES:
        data["category"], data["confidence"] = "general", 0.0
    return data


async def automate(msg: dict) -> dict:
    """Category automation after routing. Results are also kept on the message's action log."""
    out = {}
    if msg["category"] == "rfq":
        out["quotation"] = await rfq.draft_from_message(msg)
    elif msg["category"] == "supplier_update":
        out["supplier_update"] = await suppliers.track(msg)
    from app.modules.logistics import tracking  # INT-07: carrier notices update the shipment
    carrier = await tracking.from_message(msg)
    if carrier:  # a carrier notice needs no reply
        out["carrier_update"] = carrier
        return out
    msg = await db.messages.find_one({"_id": msg["_id"]})
    out["reply"] = await replies.draft(msg)
    return out


async def process(msg: dict) -> dict:
    flags = injection_signals(f"{msg.get('subject', '')}\n{msg.get('body', '')}")
    cat = await categorize(msg)
    fields = {"category": cat["category"], "confidence": cat.get("confidence"), "priority": cat.get("priority", "normal"),
              "summary": cat.get("summary"), "entities": cat["entities"], "injection_flags": flags, "updated_at": now()}
    await db.messages.update_one({"_id": msg["_id"]}, {"$set": fields})
    msg = {**msg, **fields}
    threshold = await gateway.get("ai_confidence_threshold", gateway.DEFAULT_THRESHOLD)
    if cat["category"] == "spam" and not flags and (cat.get("confidence") or 0) >= threshold:
        await db.messages.update_one({"_id": msg["_id"]}, {"$set": {"status": "spam"}})
        return await db.messages.find_one({"_id": msg["_id"]})
    force = None
    if flags:
        force = "Possible instructions hidden in the message: " + "; ".join(flags)[:200]
    elif cat.get("failed"):
        force = "The AI could not read this message"
    dec = await gateway.decide("categorize_message", confidence=cat.get("confidence"), require_review=force,
                               proposed={"category": cat["category"], "priority": msg["priority"]},
                               summary=f"{msg['from_email']}: {msg.get('subject', '')}",
                               context={"message_id": msg["_id"], "from": msg["from_email"],
                                        "subject": msg.get("subject"), "sender": msg["sender"],
                                        "body_preview": (msg.get("body") or "")[:500]},
                               company_id=msg.get("company_id"))
    if dec["outcome"] != "auto":
        person = await db.users.find_one({"_id": dec.get("assigned_to")}, {"name": 1}) if dec.get("assigned_to") else None
        await db.messages.update_one({"_id": msg["_id"]}, {"$set": {
            "status": "in_review", "review_id": dec.get("review_id"), "review_reason": dec["reason"],
            "assigned_to": {"id": person["_id"], "name": person.get("name")} if person else None},
            "$push": {"actions": {"at": now(), "kind": "escalated", "outcome": "review", "reason": dec["reason"],
                                  "review_id": dec.get("review_id")}}})
        return await db.messages.find_one({"_id": msg["_id"]})
    await route(msg)
    await automate(await db.messages.find_one({"_id": msg["_id"]}))
    return await db.messages.find_one({"_id": msg["_id"]})


async def receive(raw: dict, channel: str = "email") -> dict:
    try:
        msg, is_new = await ingest(raw, channel)
    except Exception as e:  # a malformed message must never stop the poller
        log.exception("ingest failed")
        await llm.record_failure("comms_ingest", repr(e), {"message_id": raw.get("message_id")})
        return {"_id": None, "error": repr(e)[:300], "failed": True}
    if not is_new:
        return {**msg, "duplicate": True}
    try:
        return await process(msg)
    except Exception as e:  # keep the poller alive; the message stays visible for a person
        log.exception("processing %s failed", msg["_id"])
        await llm.record_failure("comms_processing", repr(e), {"message_id": msg["_id"]})
        await db.messages.update_one({"_id": msg["_id"]}, {"$set": {"status": "error", "error": repr(e)[:300]}})
        return await db.messages.find_one({"_id": msg["_id"]})


async def poll() -> dict:
    box = mail()
    try:
        items = await box.list_new()
    except Exception as e:  # sign-in or Graph failure (TMS-12 monitoring)
        await llm.record_failure("mail_signin", repr(e))
        raise
    new = dup = failed = 0
    for raw in items:
        res = await receive(raw)
        if res.get("failed"):
            failed += 1
        elif res.get("duplicate"):
            dup += 1
        else:
            new += 1
        await box.mark_processed(raw["message_id"], *([raw["graph_id"]] if raw.get("graph_id") else []))
    return {"fetched": len(items), "new": new, "duplicates": dup, "failed": failed}


jobs.register("email_poll", poll, description="Read new email and sort it (COM-02)", minute="*/5", ttl=240)


@gateway.on_resolved("categorize_message")
async def _on_review(review: dict, approved: bool, final, user: dict):
    msg = await db.messages.find_one({"_id": (review.get("context") or {}).get("message_id")})
    if not msg or msg.get("review_id") != review["_id"]:
        return None
    category = (final or {}).get("category") if approved and isinstance(final, dict) else None
    category = category if category in CATEGORIES else (msg["category"] if approved else "general")
    await db.messages.update_one({"_id": msg["_id"]}, {"$set": {"category": category, "status": "new",
                                                                "reviewed_by": {"id": user["_id"], "name": user.get("name")}}})
    msg = await db.messages.find_one({"_id": msg["_id"]})
    if category == "spam":
        await db.messages.update_one({"_id": msg["_id"]}, {"$set": {"status": "spam"}})
        return {"category": "spam"}
    routed = await route(msg, user)
    # Messages flagged for hidden instructions are routed to a person, but the AI does not act on them.
    if approved and not msg.get("injection_flags"):
        await automate(await db.messages.find_one({"_id": msg["_id"]}))
    return {"category": category, **(routed or {})}
