"""COM-04 / AI-01 / AI-02: the AI drafts replies; a person sends them.

Routine drafts are ready to send in one click. Sensitive drafts (complaints, or anything mentioning prices,
discounts or commitments) go to a named person for review before they can be sent (AI-07 spirit, COM-04).
"""

import re

from app.ai import gateway, llm
from app.ai.safety import UNTRUSTED_RULE, untrusted
from app.core.db import db
from app.core.ids import now

SYSTEM = ("You draft short, polite email replies for JB Elite, a semiconductor test-equipment distributor in Asia. "
          "Write only the reply body, signed 'JB Elite'. Use only the facts given in the Context lines; never promise "
          "prices, discounts, dates or refunds that are not in them. " + UNTRUSTED_RULE)
SENSITIVE_RX = re.compile(r"\b(price|pricing|discount|refund|compensat\w*|penalt\w*|guarantee\w*|free of charge|"
                          r"commit(?:s|ment|ments)?)\b|\d+\s?%", re.I)
NO_REPLY = {"spam", "supplier_update"}


async def _order_context(msg: dict) -> tuple[str | None, str | None]:
    code = msg["sender"].get("customer_code")
    if not code:
        return None, None
    nums = (msg.get("entities") or {}).get("so_numbers") or []
    so = await db.sales_orders.find_one({"number": {"$in": nums}, "customer_code": code}) if nums else None
    if not so:
        so = await db.sales_orders.find_one({"customer_code": code, "status": {"$nin": ["closed", "cancelled"]}},
                                            sort=[("created_at", -1)])
    if not so:
        return None, None
    status = so["status"].replace("_", " ")
    return so["number"], f"{status}, committed delivery {so.get('committed_date')}"


def sensitive_reason(category: str, text: str) -> str | None:
    if category == "complaint":
        return "Replies to complaints are checked by a person before sending"
    if SENSITIVE_RX.search(text or ""):
        return "Draft mentions prices, discounts or commitments"
    return None


async def draft(msg: dict) -> dict | None:
    if msg.get("category") in NO_REPLY or (msg.get("draft_reply") or {}).get("status") in ("sent", "sending"):
        return None
    ref, status = None, None
    if msg.get("links", {}).get("quotation_number"):
        ref = msg["links"]["quotation_number"]
    elif msg.get("category") == "order_status":
        ref, status = await _order_context(msg)
    context = [f"Category: {msg.get('category', 'general')}",
               f"Sender name: {(msg.get('from_name') or msg['sender'].get('name') or 'there').split(' ')[0]}"]
    if ref:
        context.append(f"Reference: {ref}")
    elif msg.get("category") == "rfq":  # OPS-14: no quotation exists, so the reply must not say one is being prepared
        context.append("Quotation status: none yet (a colleague will review the request and follow up; do not promise one)")
    if status:
        context.append(f"Order status: {status}")
    unquoted = msg.get("links", {}).get("unquoted_items")
    if unquoted:
        context.append(f"Items not quoted: {', '.join(unquoted)} (not in our catalog; a colleague will follow up)")
    prompt = "\n".join(context) + f"\nSubject: {msg.get('subject', '')}\n\n" + untrusted(msg.get("body", ""), "email")
    text = await llm.complete("draft_reply", SYSTEM, prompt, company_id=msg.get("company_id"), ref=msg["_id"])
    # a new draft replaces the old one, so any review still open for the old draft is closed
    old = (msg.get("draft_reply") or {}).get("review_id")
    if old:
        await db.ai_reviews.update_one({"_id": old, "status": "open"}, {"$set": {
            "status": "superseded", "resolved_at": now(), "comment": "Replaced by a newer draft"}})
    if text is None:
        entry = {"text": "", "status": "failed", "reason": "The AI could not draft a reply", "drafted_at": now()}
    else:
        reason = sensitive_reason(msg.get("category", ""), text)
        res = await gateway.decide("draft_reply", confidence=0.9, proposed={"text": text}, require_review=reason,
                                   summary=f"Reply to {msg['from_email']}: {msg.get('subject', '')}",
                                   context={"message_id": msg["_id"], "category": msg.get("category")},
                                   company_id=msg.get("company_id"))
        entry = {"text": text, "status": "ready" if res["outcome"] == "auto" else "needs_review",
                 "reason": reason, "review_id": res.get("review_id"), "drafted_at": now()}
    await db.messages.update_one({"_id": msg["_id"]}, {"$set": {"draft_reply": entry, "updated_at": now()},
                                                       "$push": {"actions": {"at": now(), "kind": "draft_reply",
                                                                             "outcome": entry["status"]}}})
    return entry


@gateway.on_resolved("draft_reply")
async def _on_review(review: dict, approved: bool, final, user: dict):
    mid = (review.get("context") or {}).get("message_id")
    msg = await db.messages.find_one({"_id": mid})
    if not msg or (msg.get("draft_reply") or {}).get("review_id") != review["_id"]:
        return None
    upd = {"draft_reply.status": "ready" if approved else "rejected", "draft_reply.reviewed_by":
           {"id": user["_id"], "name": user.get("name")}, "updated_at": now()}
    if approved and isinstance(final, dict) and final.get("text"):
        upd["draft_reply.text"] = final["text"]
    await db.messages.update_one({"_id": mid}, {"$set": upd})
    return {"draft_status": upd["draft_reply.status"]}
