"""The Teams support loop: intake (TMS-02) -> client matching (TMS-03) -> isolated context (TMS-04) -> model picks
one narrow action (TMS-05) -> Automation Matrix (TMS-06) -> verified result (TMS-08) -> reply in the same
conversation (TMS-07). Staff can pause and take over (TMS-09); every step is audited with first-reply and
resolution times (TMS-11); hidden instructions and failures are caught (TMS-12).
"""

import asyncio
import logging
import re
from datetime import timedelta

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.ai import gateway, llm
from app.ai.safety import UNTRUSTED_RULE, injection_signals, untrusted
from app.core import audit, jobs
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.integrations.m365 import teams
from app.modules.common import AI_USER
from app.modules.support import tools
from app.modules.support.matrix import mode_for
from app.rules import get

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
YES = re.compile(r"^\s*(yes|yep|yeah|sure|ok|okay|confirm(ed)?|please do|go ahead)\b", re.I)
NO = re.compile(r"^\s*(no|nope|cancel|don'?t|do not|stop)\b", re.I)
HANDOFF = "I've passed this to a colleague at JB Elite, who will reply here shortly."
ACTION_TEXT = {"order_status": "check your order status", "quote_status": "check your quotation",
               "create_ticket": "open a service ticket", "request_reschedule": "reschedule this delivery",
               "cancel_order": "cancel an order", "technical_query": "answer your technical question"}


# ---------- intake (TMS-02) ----------

async def enqueue(chat_id: str, message_id: str, *, source: str = "graph") -> tuple[str, bool]:
    """Queue one change notification. The (chat, message) pair is the idempotency key, so a notification
    Graph delivers twice is processed once."""
    eid = f"{chat_id}:{message_id}"
    try:
        await db.support_events.insert_one({"_id": eid, "chat_id": chat_id, "message_id": message_id, "source": source,
                                            "status": "queued", "attempts": 0, "next_at": now(), "received_at": now()})
    except DuplicateKeyError:
        return eid, False
    return eid, True


async def process_event(eid: str) -> dict | None:
    ev = await db.support_events.find_one_and_update(
        {"_id": eid, "status": {"$in": ["queued", "failed"]}, "attempts": {"$lt": MAX_ATTEMPTS}},
        {"$set": {"status": "processing", "started_at": now()}, "$inc": {"attempts": 1}},
        return_document=ReturnDocument.AFTER)
    if not ev:
        return None
    try:
        res = await handle_message(ev["chat_id"], ev["message_id"])
        await db.support_events.update_one({"_id": eid}, {"$set": {"status": "done", "done_at": now(), "result": res}})
        return res
    except Exception as e:  # retried with backoff by the support_retry job
        log.exception("support event %s failed", eid)
        delay = timedelta(seconds=30 * (2 ** (ev["attempts"] - 1)))
        await db.support_events.update_one({"_id": eid}, {"$set": {
            "status": "failed" if ev["attempts"] < MAX_ATTEMPTS else "dead", "error": repr(e)[:300],
            "next_at": now() + delay}})
        await llm.record_failure("teams_processing", repr(e), {"event": eid})
        return {"error": repr(e)}


def spawn(eid: str):
    asyncio.get_running_loop().create_task(process_event(eid))


async def retry_job() -> dict:
    stale = now() - timedelta(minutes=5)
    await db.support_events.update_many({"status": "processing", "started_at": {"$lt": stale}},
                                        {"$set": {"status": "failed"}})
    done = 0
    async for ev in db.support_events.find({"status": {"$in": ["queued", "failed"]}, "next_at": {"$lte": now()},
                                            "attempts": {"$lt": MAX_ATTEMPTS}}).limit(50):
        await process_event(ev["_id"])
        done += 1
    return {"retried": done}


jobs.register("support_retry", retry_job, description="Retry queued Teams messages (TMS-02)", minute="*", ttl=55)


# ---------- conversation bookkeeping (TMS-10/11) ----------

async def _conversation(msg: dict) -> dict:
    t = now()
    return await db.support_conversations.find_one_and_update(
        {"chat_id": msg["chat_id"]},
        {"$setOnInsert": {"_id": new_id("cnv"), "chat_id": msg["chat_id"], "channel": "teams", "sender_id": msg["sender_id"],
                          "sender_name": msg.get("sender_name"), "client": None, "company_id": None, "status": "open",
                          "ai_paused": False, "owner": None, "pending": None, "flags": [], "sla_id": None,
                          "created_at": t}},
        upsert=True, return_document=ReturnDocument.AFTER)


async def _open_cycle(conv: dict, at) -> dict:
    """Start a new request cycle (SLA clock) when the conversation has none open."""
    if conv.get("sla_id"):
        return conv
    sid = new_id("sla")
    target = await get("support_sla_seconds", 180)
    await db.support_sla.insert_one({"_id": sid, "conversation_id": conv["_id"], "company_id": conv.get("company_id"),
                                     "opened_at": at, "first_reply_at": None, "first_reply_seconds": None,
                                     "resolved_at": None, "resolution_seconds": None, "target_seconds": target,
                                     "within_target": None})
    await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"sla_id": sid, "status": "open",
                                                                             "resolved_at": None}})
    return {**conv, "sla_id": sid, "status": "open"}


async def _mark_first_reply(conv: dict, at):
    if not conv.get("sla_id"):
        return
    sla = await db.support_sla.find_one({"_id": conv["sla_id"]})
    if sla and not sla["first_reply_at"]:
        secs = (at - sla["opened_at"]).total_seconds()
        await db.support_sla.update_one({"_id": sla["_id"]}, {"$set": {
            "first_reply_at": at, "first_reply_seconds": secs, "within_target": secs <= sla["target_seconds"]}})


async def resolve(conv: dict, by: dict | None, note: str = "") -> None:
    t = now()
    if conv.get("sla_id"):
        sla = await db.support_sla.find_one({"_id": conv["sla_id"]})
        if sla:
            await db.support_sla.update_one({"_id": sla["_id"]}, {"$set": {
                "resolved_at": t, "resolution_seconds": (t - sla["opened_at"]).total_seconds()}})
    await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {
        "status": "resolved", "resolved_at": t, "sla_id": None, "pending": None, "escalation_reason": None,
        "updated_at": t}})
    await audit.log(by or AI_USER, "support.resolved", "support_conversation", conv["_id"], reason=note or None,
                    company_id=conv.get("company_id"))


async def post(conv: dict, text: str, *, author: dict, tool: str | None = None, result: dict | None = None,
               counts: bool = True) -> dict:
    """counts=False for automatic holding replies ("a colleague will reply"), which must not stop the
    first-reply clock (TMS-11)."""
    """Send a reply into the same Teams conversation and record it."""
    t = now()
    doc = {"_id": new_id("smg"), "conversation_id": conv["_id"], "direction": "out", "author": author, "text": text,
           "tool": tool, "result": result, "at": t, "delivered": False}
    try:
        doc["ext_id"] = await teams().post_reply(conv["chat_id"], text)
        doc["delivered"] = True
    except Exception as e:  # reply route not available or Graph failure: staff must answer
        doc["error"] = repr(e)[:300]
        await llm.record_failure("teams_reply", repr(e), {"conversation_id": conv["_id"]})
    if not doc.get("ext_id"):
        doc.pop("ext_id", None)  # sparse unique index: a missing key is skipped, a null one is not
    await db.support_messages.insert_one(doc)
    upd = {"last_message_at": t, "updated_at": t}
    if not doc["delivered"]:
        upd["status"] = "waiting_staff"
    await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": upd})
    if doc["delivered"] and counts:
        await _mark_first_reply(conv, t)
    await audit.log(author if author.get("type") == "staff" and author.get("id") else AI_USER, "support.reply",
                    "support_conversation", conv["_id"], after={"text": text[:500], "tool": tool,
                                                                "delivered": doc["delivered"]},
                    company_id=conv.get("company_id"))
    return doc


AI_AUTHOR = {"type": "ai", "name": "JB Elite AI"}


async def escalate(conv: dict, reason: str, *, reply: str | None = HANDOFF, context: dict | None = None):
    """Hand the conversation to a named person with the context attached (TMS-09, COM-06)."""
    dec = await gateway.decide("escalation", confidence=None, proposed={"conversation_id": conv["_id"]},
                               require_review=reason, route_to_role="service_manager",
                               summary=f"Teams: {(conv.get('client') or {}).get('customer_name') or conv.get('sender_name')}",
                               context={"conversation_id": conv["_id"], **(context or {})},
                               company_id=conv.get("company_id"))
    owner = None
    if dec.get("assigned_to"):
        u = await db.users.find_one({"_id": dec["assigned_to"]}, {"name": 1})
        owner = {"id": u["_id"], "name": u.get("name")} if u else None
    await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {
        "status": "waiting_staff", "owner": conv.get("owner") or owner, "escalation_reason": reason,
        "review_id": dec.get("review_id"), "updated_at": now()}})
    if reply:
        await post(conv, reply, author=AI_AUTHOR, counts=False)
    return dec


# ---------- the agent turn ----------

async def handle_message(chat_id: str, message_id: str) -> dict:
    msg = await teams().get_message(chat_id, message_id)
    if not msg:
        raise RuntimeError("Message not found in Teams")
    conv = await _conversation(msg)
    t = now()
    try:
        await db.support_messages.insert_one({"_id": new_id("smg"), "conversation_id": conv["_id"], "direction": "in",
                                              "author": {"type": "client", "name": msg.get("sender_name"),
                                                         "id": msg["sender_id"]},
                                              "text": msg["text"], "ext_id": f"teams:{message_id}", "at": t})
    except DuplicateKeyError:
        return {"outcome": "duplicate"}
    await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"last_message_at": t, "updated_at": t}})
    conv = await _open_cycle(conv, t)

    # TMS-03: identity comes from the Teams sender id linked to a verified contact, never from the message text
    # only an active contact of an active customer counts as verified
    contact = await db.contacts.find_one({"teams_user_id": msg["sender_id"], "active": {"$ne": False}})
    cust = await db.customers.find_one({"code": contact["customer_code"]}, {"name": 1, "company_id": 1, "active": 1}) \
        if contact else None
    if contact and (not cust or cust.get("active") is False):
        contact = None
    if contact:
        client = {"contact_id": contact["_id"], "name": contact["name"], "customer_code": contact["customer_code"],
                  "customer_name": (cust or {}).get("name"), "company_id": contact["company_id"]}
        if conv.get("client") != client:
            await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {
                "client": client, "company_id": client["company_id"]}})
            conv = {**conv, "client": client, "company_id": client["company_id"]}
        if conv.get("sla_id"):
            await db.support_sla.update_one({"_id": conv["sla_id"]}, {"$set": {"company_id": client["company_id"]}})
    elif conv.get("client"):  # the Teams account was unlinked since: no longer a verified client
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"client": None}})
        conv = {**conv, "client": None}
    await audit.log(AI_USER, "support.request", "support_conversation", conv["_id"],
                    after={"text": msg["text"][:500], "sender": msg.get("sender_name"), "matched": bool(contact)},
                    company_id=conv.get("company_id"))

    if conv.get("ai_paused"):
        owner = conv.get("owner") or {}
        name = (conv.get("client") or {}).get("customer_name") or msg.get("sender_name")
        await notify(title=f"New Teams message from {name}", body=msg["text"][:200],
                     user_ids=[owner["id"]] if owner.get("id") else None,
                     roles=None if owner.get("id") else ["service_manager"],
                     link=f"/support/{conv['_id']}", entity="support_conversation", entity_id=conv["_id"])
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_staff"}})
        return {"outcome": "paused"}
    if not contact:
        if conv["status"] == "waiting_staff":
            return {"outcome": "waiting_staff"}
        await escalate(conv, "Teams sender is not linked to a verified client contact",
                       reply="Thanks for your message. We couldn't match your Teams account to a JB Elite customer "
                             "yet, so a colleague will verify it and reply here shortly.",
                       context={"sender_name": msg.get("sender_name"), "text": msg["text"][:500]})
        return {"outcome": "unmatched"}
    return await respond(conv, msg["text"])


async def respond(conv: dict, text: str) -> dict:
    """One agent turn for a verified client message."""
    t = now()
    flags = injection_signals(text)
    if flags:
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$push": {"flags": {"at": t, "signals": flags}}})
        await escalate(conv, "Possible instructions hidden in the message: " + "; ".join(flags)[:200],
                       context={"text": text[:500]})
        return {"outcome": "flagged", "signals": flags}

    pending = conv.get("pending")
    if pending:
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"pending": None}})
        if YES.match(text):
            return await run_tool(conv, pending["tool"], pending["input"], confirmed=True)
        if NO.match(text):
            await post(conv, "No problem, I won't go ahead with that. Is there anything else I can help with?",
                       author=AI_AUTHOR)
            await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_client"}})
            return {"outcome": "declined"}

    turn = await llm.tool_call("support_turn", await _system(conv), await _history(conv), tools.TOOLS,
                               company_id=conv.get("company_id"), ref=conv["_id"])
    if turn is None:
        await escalate(conv, "The AI could not process this message", context={"text": text[:500]})
        return {"outcome": "failed"}
    if not turn.get("tool"):
        reply = (turn.get("text") or "").strip() or HANDOFF
        await post(conv, reply, author=AI_AUTHOR)
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_client"}})
        return {"outcome": "answered"}
    return await run_tool(conv, turn["tool"], tools.clean_args(turn["tool"], turn.get("input") or {}))


async def run_tool(conv: dict, tool: str, args: dict, *, confirmed: bool = False, approved_by: dict | None = None) -> dict:
    mode = await mode_for(tool)
    label = ACTION_TEXT.get(tool, tool.replace("_", " "))
    if approved_by is None and mode in ("confirm", "staff_approval") and tool in tools.PRECHECKS:
        problem = await tools.PRECHECKS[tool](conv["client"], **args)
        if problem:  # nothing to confirm or approve: tell the client what is missing
            await post(conv, problem, author=AI_AUTHOR, tool=tool)
            await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_client"}})
            return {"outcome": "needs_info", "tool": tool}
    if approved_by is None and mode == "refuse":
        await escalate(conv, f"Client asked for '{label}', which the AI may not do",
                       reply=f"I'm not able to {label} here, so I've passed your request to a colleague who will "
                             "reply shortly.", context={"tool": tool, "input": args})
        return {"outcome": "refused", "tool": tool}
    if approved_by is None and mode == "confirm" and not confirmed:
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {
            "pending": {"tool": tool, "input": args, "asked_at": now()}, "status": "waiting_client"}})
        detail = f": \"{args.get('subject')}\"" if args.get("subject") else ""
        await post(conv, f"Shall I {label}{detail}? Reply yes to go ahead or no to cancel.", author=AI_AUTHOR, tool=tool)
        return {"outcome": "confirm", "tool": tool}
    if approved_by is None and mode == "staff_approval":
        dec = await gateway.decide("support_action", confidence=None, proposed={"tool": tool, "input": args},
                                   summary=f"{conv['client']['customer_name']} asks to {label}",
                                   context={"conversation_id": conv["_id"], "tool": tool},
                                   company_id=conv.get("company_id"))
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {
            "status": "waiting_staff", "review_id": dec.get("review_id")}})
        await post(conv, f"I've sent your request to {label} to our team for approval. This is not done yet; I'll "
                         "confirm here as soon as it is approved.", author=AI_AUTHOR, tool=tool,
                   result={"ok": True, "done": False, "partial": True}, counts=False)
        return {"outcome": "staff_approval", "tool": tool, "review_id": dec.get("review_id")}

    runner = tools.RUNNERS.get(tool)
    if not runner:
        await escalate(conv, f"No platform function for '{tool}'")
        return {"outcome": "refused", "tool": tool}
    try:
        res = await runner(conv["client"], conversation_id=conv["_id"], approved_by=approved_by, **args)
    except Exception as e:
        log.exception("tool %s failed", tool)
        await llm.record_failure("support_tool", repr(e), {"tool": tool, "conversation_id": conv["_id"]})
        res = {"ok": False, "done": False, "verified": False, "summary": ""}
    # TMS-08: only claim completion when the system confirmed it
    if res["ok"] and res["done"] and res["verified"]:
        text = res["summary"]
    elif res["ok"]:
        text = f"{res['summary']}\nI couldn't confirm every step yet, so a colleague will double-check and follow up."
    elif res.get("verified"):
        text = res["summary"]
    else:
        text = "Something went wrong on our side, so this is not done yet. A colleague will follow up here."
    failed = not res["ok"] and not res.get("verified")
    await post(conv, text, author=AI_AUTHOR, tool=tool, result={k: res.get(k) for k in ("ok", "done", "verified")},
               counts=not failed)
    await audit.log(approved_by or AI_USER, f"support.action.{tool}", "support_conversation", conv["_id"],
                    after={"input": args, "ok": res["ok"], "done": res["done"], "verified": res["verified"]},
                    company_id=conv.get("company_id"))
    conv = await db.support_conversations.find_one({"_id": conv["_id"]})
    if res["ok"] and res["done"] and res["verified"]:
        await resolve(conv, approved_by, f"{tool} completed")
    elif not res["ok"] and not res.get("verified"):
        await escalate(conv, f"{tool} failed", reply=None, context={"tool": tool, "input": args})
    elif isinstance(res.get("data"), dict) and res["data"].get("review_id"):
        # handed to staff for review (e.g. a technical answer the AI was unsure of): staff owe the client a reply
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_staff"}})
    else:
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_client"}})
    return {"outcome": "done" if res["done"] else "partial", "tool": tool, "result": res}


@gateway.on_resolved("support_action")
async def _on_review(review: dict, approved: bool, final, user: dict):
    conv = await db.support_conversations.find_one({"_id": (review.get("context") or {}).get("conversation_id")})
    if not conv:
        return None
    proposed = final if isinstance(final, dict) and final.get("tool") else review["proposed"]
    label = ACTION_TEXT.get(proposed["tool"], proposed["tool"].replace("_", " "))
    if not approved:
        await post(conv, f"Our team could not approve your request to {label}. {review.get('comment') or ''} "
                         "A colleague will contact you about the options.".replace("  ", " "),
                   author={"type": "staff", "id": user["_id"], "name": user.get("name")})
        await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_staff"}})
        return {"outcome": "rejected"}
    return await run_tool(conv, proposed["tool"], tools.clean_args(proposed["tool"], proposed.get("input") or {}),
                          approved_by={"id": user["_id"], "name": user.get("name")})


@gateway.on_resolved("technical_query")
async def _on_technical_review(review: dict, approved: bool, final, user: dict):
    """CSX-05: staff reviewed an answer the AI was unsure of; the client gets the approved (or edited) answer."""
    conv = await db.support_conversations.find_one({"_id": (review.get("context") or {}).get("conversation_id")})
    if not conv:
        return None
    staff = {"type": "staff", "id": user["_id"], "name": user.get("name")}
    if not approved:
        await post(conv, "One of our service engineers will follow up with you here about your question.", author=staff)
        return {"outcome": "rejected"}
    edited = final.get("answer") if isinstance(final, dict) else final
    answer = edited.strip() if isinstance(edited, str) and edited.strip() else (review.get("proposed") or {}).get("answer")
    await post(conv, f"{answer}\nIf this doesn't solve it, reply \"open a ticket\" and I'll open a service ticket for "
                     "an engineer.", author=staff)
    await db.support_conversations.update_one({"_id": conv["_id"]}, {"$set": {"status": "waiting_client"}})
    return {"outcome": "answered"}


# ---------- context (TMS-04) ----------

async def _system(conv: dict) -> str:
    client = conv["client"]
    code = client["customer_code"]
    orders = [f"- {so['number']} (PO {so.get('customer_po')}): {so['status']}, committed {so.get('committed_date')}"
              async for so in db.sales_orders.find({"customer_code": code, "status": {"$nin": ["closed", "cancelled"]}})
              .sort("created_at", -1).limit(5)]
    quotes = [f"- {q['number']}: {q['status']}" async for q in db.quotations.find(
        {"customer_code": code, "status": {"$in": ["sent", "approved"]}}).sort("created_at", -1).limit(5)]
    kb = [f"## {k['title']}\n{k['body']}" async for k in db.knowledge.find({"approved": True}).limit(20)]
    return "\n".join([
        "You are JB Elite's support assistant in Microsoft Teams. JB Elite distributes and services semiconductor "
        "test handlers and spare parts in Asia.",
        f"You are speaking with {client['name']} of {client['customer_name']} (verified). Only discuss this "
        "client's own records, which are listed below; you have no access to other clients.",
        "Use a tool for order status, quotation status, technical questions about the client's own equipment, "
        "service tickets, reschedules or cancellations; the system "
        "decides whether the action runs, needs confirmation or needs staff approval. Never say something is done "
        "unless a tool result confirmed it. Answer other questions only from the approved knowledge below; if it "
        "does not cover the question, say a colleague will follow up. Keep replies short and plain.",
        UNTRUSTED_RULE,
        "# This client's open orders", *(orders or ["- none"]),
        "# This client's open quotations", *(quotes or ["- none"]),
        "# Approved knowledge", *(kb or ["(none)"]),
    ])


async def _history(conv: dict) -> list[dict]:
    rows = [m async for m in db.support_messages.find({"conversation_id": conv["_id"]}).sort("at", -1).limit(12)]
    msgs: list[dict] = []
    for m in reversed(rows):
        role = "user" if m["direction"] == "in" else "assistant"
        text = untrusted(m["text"], "teams message") if role == "user" else m["text"]
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"] += "\n\n" + text
        else:
            msgs.append({"role": role, "content": text})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs
