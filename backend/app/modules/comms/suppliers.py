"""COM-08 / CSX-06: suppliers stay on email; the AI reads their emails and records commitments on the PO.

The update goes through the same function as the manual "Log supplier update" (purchasing), so the customer's
ETA moves, the LOG-04 status hold is released and delay risk is re-assessed. A supplier can only update its own
POs; anything unclear goes to the purchasing manager with the email attached.
"""

from datetime import date

from fastapi import HTTPException

from app.ai import gateway, llm
from app.ai.safety import UNTRUSTED_RULE, untrusted
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.modules.common import AI_USER
from app.modules.purchasing.service import SupplierUpdateIn, apply_supplier_update

SCHEMA = {
    "type": "object",
    "properties": {
        "po_number": {"type": ["string", "null"], "description": "JB Elite PO number, e.g. PO-PH-2026-0012"},
        "committed_date": {"type": ["string", "null"], "description": "New delivery or ship date, YYYY-MM-DD"},
        "note": {"type": "string", "description": "One line: what the supplier said"},
        "confidence": {"type": "number"},
    },
    "required": ["po_number", "committed_date", "note", "confidence"],
    "additionalProperties": False,
}
SYSTEM = ("You read supplier emails sent to JB Elite's purchasing team. Find the JB Elite purchase order number "
          "and any new delivery or ship date the supplier commits to. Leave a field null when the email does not "
          "state it. " + UNTRUSTED_RULE)


async def track(msg: dict) -> dict:
    if msg["sender"].get("type") != "supplier":
        return {"outcome": "skipped", "reason": "Sender is not a known supplier"}
    prompt = f"Subject: {msg.get('subject', '')}\n\n" + untrusted(msg.get("body", ""), "supplier email")
    ex = await llm.structured("supplier_update_extract", SYSTEM, prompt, SCHEMA, fast=True,
                              company_id=msg.get("company_id"), ref=msg["_id"])
    if ex is None:
        return await _log(msg, {"outcome": "failed", "reason": "The AI could not read this email"})
    po = await db.purchase_orders.find_one({"number": ex.get("po_number")}) if ex.get("po_number") else None
    why = None
    if msg["sender"].get("domain_only"):
        why = "Sender matched the supplier by domain only, not a known address"
    elif not po:
        why = "No matching PO number in the email"
    elif po.get("supplier_code") != msg["sender"].get("supplier_code"):
        why = f"{po['number']} belongs to another supplier"
    elif po["status"] not in ("sent", "partially_received", "approved"):
        why = f"{po['number']} is {po['status']}"
    committed = ex.get("committed_date")
    try:
        committed_d = date.fromisoformat(committed) if committed else None
    except ValueError:
        committed_d, why = None, why or "Date in the email could not be read"
    if committed_d and committed_d < local_today():
        why = why or f"Date {committed_d.isoformat()} is in the past"
    proposed = {"po_id": po["_id"] if po else None, "po_number": ex.get("po_number"),
                "committed_date": committed_d.isoformat() if committed_d else None,
                "note": ex.get("note") or msg.get("subject") or "Supplier email"}
    res = await gateway.decide("supplier_update_from_email", confidence=float(ex.get("confidence") or 0),
                               proposed=proposed, require_review=why,
                               summary=f"Supplier update from {msg['sender'].get('supplier_name')}: {proposed['note']}",
                               context={"message_id": msg["_id"], "from": msg["from_email"], "subject": msg.get("subject")},
                               company_id=(po or {}).get("company_id") or msg.get("company_id"))
    if res["outcome"] != "auto":
        return await _log(msg, {"outcome": "review", "review_id": res.get("review_id"), "reason": res["reason"],
                                "proposed": proposed})
    return await _apply(msg, proposed, AI_USER)


async def _apply(msg: dict, proposed: dict, by: dict) -> dict:
    po = await db.purchase_orders.find_one({"_id": proposed.get("po_id")})
    if not po:
        return await _log(msg, {"outcome": "failed", "reason": "PO not found"})
    body = SupplierUpdateIn(committed_date=date.fromisoformat(proposed["committed_date"]) if proposed.get("committed_date")
                            else None, note=(proposed.get("note") or "Supplier email")[:500].ljust(3, "."),
                            source="ai_email")
    try:
        await apply_supplier_update(po, body, by)
    except HTTPException as e:
        return await _log(msg, {"outcome": "failed", "reason": str(e.detail)})
    await db.messages.update_one({"_id": msg["_id"]}, {"$set": {"links.po_id": po["_id"], "links.po_number": po["number"],
                                                                "updated_at": now()}})
    return await _log(msg, {"outcome": "done", "po_id": po["_id"], "po_number": po["number"],
                            "committed_date": proposed.get("committed_date")})


async def _log(msg: dict, result: dict) -> dict:
    await db.messages.update_one({"_id": msg["_id"]}, {"$push": {"actions": {"at": now(), "kind": "supplier_update",
                                                                             **result}}})
    return result


@gateway.on_resolved("supplier_update_from_email")
async def _on_review(review: dict, approved: bool, final, user: dict):
    msg = await db.messages.find_one({"_id": (review.get("context") or {}).get("message_id")})
    if not msg or not approved or not final:
        return None
    if not final.get("po_id") and final.get("po_number"):
        po = await db.purchase_orders.find_one({"number": final["po_number"]})
        final = {**final, "po_id": po["_id"] if po else None}
    return await _apply(msg, final, user)
