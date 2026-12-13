"""COM-03 / AI-01: an inbound RFQ email becomes a draft quotation (stock reserved) for the account owner to check.

The model lists the requested items; each is matched to the catalog by SKU, then by description. When every line
matches and the sender is a known customer contact, the gateway lets the AI create the draft alone (drafting is
routine, AI-08). Anything uncertain goes to a named person with the extracted lines attached (COM-06), and that
person's approval creates the draft from the (optionally edited) lines.
"""

import difflib
import re

from fastapi import HTTPException

from app.ai import gateway, llm
from app.ai.safety import UNTRUSTED_RULE, untrusted
from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.modules.common import AI_USER
from app.modules.sales.quotations import LineIn, create_draft

SCHEMA = {
    "type": "object",
    "properties": {
        "lines": {"type": "array", "items": {
            "type": "object",
            "properties": {"item": {"type": "string", "description": "SKU if given, otherwise the item as written"},
                           "qty": {"type": "integer"}},
            "required": ["item", "qty"], "additionalProperties": False}},
        "currency": {"type": ["string", "null"], "enum": ["PHP", "USD", "THB", "SGD", None]},
        "confidence": {"type": "number", "description": "0-1: how sure you are the list is complete and correct"},
        "notes": {"type": "string"},
    },
    "required": ["lines", "currency", "confidence", "notes"],
    "additionalProperties": False,
}
SYSTEM = ("You read customer emails sent to JB Elite, a semiconductor test-equipment distributor, and list the items "
          "the customer wants quoted with quantities. Use the SKU exactly when one is written. Do not invent items "
          "or quantities; if a quantity is missing use 1 and say so in notes. " + UNTRUSTED_RULE)


async def _catalog() -> dict[str, str]:
    cat: dict[str, str] = {}
    async for r in db.inventory_items.find({}, {"sku": 1, "description": 1}):
        cat.setdefault(r["sku"], r.get("description") or "")
    return cat


def _words(s: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2}


def match_item(item: str, catalog: dict[str, str]) -> tuple[str | None, str]:
    key = item.strip().upper()
    if key in catalog:
        return key, "sku"
    close = difflib.get_close_matches(key, list(catalog), n=1, cutoff=0.9)
    if close:
        return close[0], "sku_fuzzy"
    want = _words(item)
    best, score = None, 0.0
    for sku, desc in catalog.items():
        have = _words(desc)
        if not want or not have:
            continue
        s = len(want & have) / len(want)
        if s > score:
            best, score = sku, s
    return (best, "description") if best and score >= 0.67 else (None, "unmatched")


async def extract(msg: dict) -> dict | None:
    prompt = (f"Sender: {msg.get('from_name') or ''} <{msg['from_email']}>\nSubject: {msg.get('subject', '')}\n\n"
              + untrusted(msg.get("body", ""), "customer email"))
    data = await llm.structured("rfq_extract", SYSTEM, prompt, SCHEMA, company_id=msg.get("company_id"), ref=msg["_id"])
    if data is None:
        return None
    catalog = await _catalog()
    lines = []
    for ln in data.get("lines", []):
        sku, how = match_item(str(ln.get("item", "")), catalog)
        lines.append({"item": ln.get("item"), "qty": max(1, int(ln.get("qty") or 1)), "sku": sku, "matched_by": how,
                      "description": catalog.get(sku) if sku else None})
    return {**data, "lines": lines}


# P28 (SEC4-4): a drafted quotation reserves stock, so what the AI may draft by itself is capped; bigger asks go to a person.
MAX_AUTO_LINES, MAX_AUTO_QTY, MAX_AUTO_TOTAL_QTY = 30, 500, 2000


async def draft_from_message(msg: dict) -> dict:
    """Run COM-03 for one message. Returns what happened; never raises for business reasons."""
    if msg["sender"].get("type") != "customer":
        return {"outcome": "skipped", "reason": "Sender is not a known customer contact"}
    if msg.get("links", {}).get("quotation_id"):
        return {"outcome": "skipped", "reason": "Quotation already drafted"}
    pending = await db.ai_reviews.find_one({"action": "draft_quotation", "context.message_id": msg["_id"], "status": "open"},
                                           {"_id": 1})
    if pending:
        return {"outcome": "skipped", "reason": "A person is already reviewing this RFQ", "review_id": pending["_id"]}
    ex = await extract(msg)
    if ex is None:
        res = await gateway.decide("draft_quotation", confidence=None, proposed=None,
                                   summary=f"Could not read RFQ from {msg['from_email']}", context={"message_id": msg["_id"]},
                                   require_review="The AI could not read this RFQ", company_id=msg.get("company_id"))
        return await _log(msg, {"outcome": "review", "review_id": res.get("review_id"), "reason": res["reason"]})
    matched = [ln for ln in ex["lines"] if ln["sku"]]
    unmatched = [ln for ln in ex["lines"] if not ln["sku"]]
    fuzzy = [ln for ln in matched if ln["matched_by"] != "sku"]
    conf = float(ex.get("confidence") or 0)
    proposed = {"customer_code": msg["sender"]["customer_code"], "contact_id": msg["sender"].get("contact_id"),
                "currency": ex.get("currency"),
                "lines": [{"sku": ln["sku"], "qty": ln["qty"], "item": ln["item"], "matched_by": ln["matched_by"]}
                          for ln in ex["lines"]]}
    why = None
    if not ex["lines"]:
        why = "No items found in the request"
    elif unmatched:
        why = f"{len(unmatched)} item(s) not in the catalog: " + ", ".join(str(u["item"]) for u in unmatched)[:200]
    elif fuzzy:
        why = "Some items were matched by description, not SKU"
    elif len(matched) > MAX_AUTO_LINES or any(int(ln["qty"]) > MAX_AUTO_QTY for ln in matched) \
            or sum(int(ln["qty"]) for ln in matched) > MAX_AUTO_TOTAL_QTY:
        why = "The request is larger than the AI may reserve on its own: a person confirms the quantities"
    res = await gateway.decide("draft_quotation", confidence=conf, proposed=proposed, require_review=why,
                               summary=f"Draft quotation for {msg['sender'].get('customer_name')} from email "
                                       f"'{msg.get('subject', '')}'",
                               context={"message_id": msg["_id"], "subject": msg.get("subject"),
                                        "from": msg["from_email"], "notes": ex.get("notes")},
                               company_id=msg.get("company_id"))
    if res["outcome"] != "auto":
        return await _log(msg, {"outcome": "review", "review_id": res.get("review_id"), "reason": res["reason"],
                                "proposed": proposed})
    return await _create(msg, proposed, AI_USER)


async def _create(msg: dict, proposed: dict, by: dict) -> dict:
    lines = [LineIn(sku=ln["sku"], qty=int(ln["qty"])) for ln in proposed["lines"] if ln.get("sku")]
    if not lines:
        return await _log(msg, {"outcome": "failed", "reason": "No catalog items to quote"})
    unquoted = [str(ln.get("item")) for ln in proposed["lines"] if not ln.get("sku")]
    cust = await db.customers.find_one({"code": proposed["customer_code"]})
    merged: dict[str, int] = {}
    for ln in lines:
        merged[ln.sku] = merged.get(ln.sku, 0) + ln.qty
    try:
        qt = await create_draft(by, cust, [LineIn(sku=k, qty=v) for k, v in merged.items()],
                                currency=proposed.get("currency"), contact_id=proposed.get("contact_id"),
                                notes=f"Drafted from email '{msg.get('subject', '')}'"
                                + (f". Not quoted (not in catalog): {', '.join(unquoted)}" if unquoted else ""),
                                source={"type": "email", "message_id": msg["_id"]})
    except HTTPException as e:
        return await _log(msg, {"outcome": "failed", "reason": str(e.detail)})
    await db.messages.update_one({"_id": msg["_id"]}, {"$set": {
        "links.quotation_id": qt["_id"], "links.quotation_number": qt["number"], "links.unquoted_items": unquoted,
        "updated_at": now()}})
    fresh = await db.messages.find_one({"_id": msg["_id"]})
    if fresh.get("draft_reply") and fresh["draft_reply"].get("status") != "sent":
        from app.modules.comms import replies  # redraft so the reply names the quotation
        await replies.draft(fresh)
    return await _log(msg, {"outcome": "done", "quotation_id": qt["_id"], "quotation_number": qt["number"],
                            "total_minor": qt["total_minor"], "currency": qt["currency"],
                            **({"reason": f"Not quoted: {', '.join(unquoted)}"} if unquoted else {})})


async def _log(msg: dict, result: dict) -> dict:
    await db.messages.update_one({"_id": msg["_id"]}, {"$push": {"actions": {"at": now(), "kind": "draft_quotation",
                                                                             **result}}})
    return result


@gateway.on_resolved("draft_quotation")
async def _on_review(review: dict, approved: bool, final, user: dict):
    msg = await db.messages.find_one({"_id": (review.get("context") or {}).get("message_id")})
    if not msg or not approved or not final:
        return None
    if msg.get("links", {}).get("quotation_id"):
        return {"outcome": "skipped", "reason": "Quotation already drafted"}
    await audit.log(user, "message.rfq_review_approved", "message", msg["_id"], company_id=msg.get("company_id"))
    return await _create(msg, final, user)
