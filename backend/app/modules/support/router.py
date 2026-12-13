"""/api/support: Teams webhook (TMS-02), the support inbox (TMS-10), takeover (TMS-09), response times (TMS-11),
client verification (TMS-03) and the approved knowledge the agent may use (TMS-04)."""

import hmac
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, field_validator

from app.core import audit
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.core.settings_store import get_setting
from app.integrations.m365 import mode as m365_mode, teams
from app.modules.common import actor, out, page
from app.modules.support import agent

register(Dataset("support_conversations", "Teams support conversations", "support_conversations", "support",
                 [("client.customer_name", "Client"), ("client.name", "Contact"), ("sender_name", "Teams sender"),
                  ("status", "Status"), ("owner.name", "Owner"), ("ai_paused", "AI paused"),
                  ("last_message_at", "Last message", "date"), ("created_at", "Started", "date")],
                 scoped=True, sort=[("last_message_at", -1)]))

router = APIRouter(prefix="/support", tags=["support"])


def client_state() -> str:
    return get_setting("TEAMS_CLIENT_STATE", "jb-dev-client-state")


RESOURCE_RX = re.compile(r"chats\('([^']+)'\)/messages\('([^']+)'\)")


def _scope(user: dict) -> dict:
    """Unmatched conversations (no company yet) are visible to support staff so they can verify the sender."""
    f = scope_filter(user)
    return {"$or": [f, {"company_id": None}]} if f else {}


@router.post("/teams/webhook")
async def webhook(request: Request, validationToken: str | None = None):
    """Microsoft Graph change notifications. No user auth: Graph proves itself with clientState."""
    if validationToken is not None:
        return PlainTextResponse(validationToken)
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "Invalid body")
    queued = dup = rejected = 0
    from app.core.startup_checks import DEV_TEAMS_CLIENT_STATE, dev_webhook_secrets_allowed, weak_webhook_secret
    expected = client_state()
    trusted = dev_webhook_secrets_allowed() or not weak_webhook_secret(expected, DEV_TEAMS_CLIENT_STATE)
    items = body.get("value") if isinstance(body, dict) else None
    if not isinstance(items, list):
        raise HTTPException(400, "Invalid body")
    for n in items:
        if not isinstance(n, dict):
            rejected += 1
            continue
        given = n.get("clientState")
        # PLT-08: never trust the public dev default; compared in constant time (P24, SEC-B-22)
        if not trusted or not isinstance(given, str) or not hmac.compare_digest(given.encode(), (expected or "").encode()):
            rejected += 1
            continue
        m = RESOURCE_RX.search(n.get("resource", ""))
        if not m:
            rejected += 1
            continue
        eid, is_new = await agent.enqueue(m.group(1), m.group(2))
        if is_new:
            queued += 1
            agent.spawn(eid)
        else:
            dup += 1
    if rejected:
        await audit.log(None, "support.webhook_rejected", "support_event", None, meta={"count": rejected})
    return {"queued": queued, "duplicates": dup, "rejected": rejected}


class MockTeamsIn(BaseModel):
    chat_id: str | None = None
    sender_id: str = Field(..., min_length=3)
    sender_name: str = "Client"
    text: str = Field(..., min_length=1, max_length=8000)
    message_id: str | None = None
    wait: bool = True

    @field_validator("text", "sender_id")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("can't be empty")
        return v.strip()


@router.post("/mock/inbound")
async def mock_inbound(body: MockTeamsIn, user: dict = Depends(require("support", "create"))):
    """Dev/demo only: a client message 'arrives in Teams'. wait=true processes it before returning."""
    if m365_mode() != "mock":
        raise HTTPException(404, "Not available")
    chat_id = body.chat_id or f"19:mock-{new_id('chat')}@thread.v2"
    note = await teams().inbound(chat_id=chat_id, sender_id=body.sender_id, sender_name=body.sender_name,
                                 sender_email=None, text=body.text, message_id=body.message_id)
    eid, is_new = await agent.enqueue(note["chat_id"], note["message_id"], source="mock")
    result = None
    if is_new and body.wait:
        result = await agent.process_event(eid)
    elif is_new:
        agent.spawn(eid)
    conv = await db.support_conversations.find_one({"chat_id": chat_id})
    return {"event_id": eid, "duplicate": not is_new, "result": result, "conversation_id": (conv or {}).get("_id"),
            "chat_id": chat_id}


@router.get("/conversations")
async def conversations(user: dict = Depends(require("support")), status: str | None = None, mine: bool = False,
                        limit: int = Query(100, ge=1, le=500)):
    f = _scope(user)
    if status:
        f = {**f, "status": status}
    if mine:
        f = {**f, "owner.id": user["_id"]}
    res = await page("support_conversations", f, [("last_message_at", -1)], limit)
    target = await agent.get("support_sla_seconds", 180)
    for c in res["items"]:
        sla = await db.support_sla.find_one({"_id": c.get("sla_id")}) if c.get("sla_id") else None
        c["waiting_seconds"] = (now() - sla["opened_at"]).total_seconds() if sla and not sla["first_reply_at"] else None
        c["sla_breached"] = bool(c["waiting_seconds"] and c["waiting_seconds"] > target)
        last = await db.support_messages.find_one({"conversation_id": c["id"]}, sort=[("at", -1)])
        c["last_text"] = (last or {}).get("text", "")[:140]
    return res


async def _conv(cid: str, user: dict) -> dict:
    c = await db.support_conversations.find_one({"_id": cid, **_scope(user)})
    if not c:
        raise HTTPException(404, "Conversation not found")
    return c


@router.get("/conversations/{cid}")
async def conversation(cid: str, user: dict = Depends(require("support"))):
    c = await _conv(cid, user)
    d = out(c)
    d["messages"] = [out(m) async for m in db.support_messages.find({"conversation_id": cid}).sort("at", 1)]
    d["sla"] = [out(s) async for s in db.support_sla.find({"conversation_id": cid}).sort("opened_at", -1)]
    d["timeline"] = [out(a) async for a in db.audit_log.find({"entity": "support_conversation", "entity_id": cid},
                                                             {"action": 1, "at": 1, "actor": 1, "reason": 1})
                     .sort("at", 1)]
    d["tickets"] = [out(t) async for t in db.tickets.find({"conversation_id": cid}, {"number": 1, "subject": 1, "status": 1})]
    return d


async def _set(c: dict, fields: dict, user: dict, action: str):
    await db.support_conversations.update_one({"_id": c["_id"]}, {"$set": {**fields, "updated_at": now()}})
    await audit.log(user, action, "support_conversation", c["_id"], before={k: c.get(k) for k in fields},
                    after=fields, company_id=c.get("company_id"))
    return out(await db.support_conversations.find_one({"_id": c["_id"]}))


@router.post("/conversations/{cid}/pause")
async def pause(cid: str, user: dict = Depends(require("support", "edit"))):
    c = await _conv(cid, user)
    return await _set(c, {"ai_paused": True, "owner": actor(user)}, user, "support.ai_paused")


@router.post("/conversations/{cid}/resume")
async def resume(cid: str, user: dict = Depends(require("support", "edit"))):
    c = await _conv(cid, user)
    return await _set(c, {"ai_paused": False}, user, "support.ai_resumed")


class ReplyIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("can't be empty")
        return v.strip()


@router.post("/conversations/{cid}/reply")
async def staff_reply(cid: str, body: ReplyIn, user: dict = Depends(require("support", "edit"))):
    """Human takeover: a staff reply pauses the AI in this conversation until someone resumes it."""
    c = await _conv(cid, user)
    if not c.get("ai_paused"):
        c = {**c, **(await _set(c, {"ai_paused": True, "owner": actor(user)}, user, "support.ai_paused"))}
        c["_id"] = cid
    msg = await agent.post(c, body.text, author={"type": "staff", "id": user["_id"], "name": user.get("name")})
    if not msg["delivered"]:
        raise HTTPException(502, "The reply could not be delivered to Teams")
    await db.support_conversations.update_one({"_id": cid}, {"$set": {"status": "waiting_client"}})
    return out(msg)


class AssignIn(BaseModel):
    user_id: str


@router.post("/conversations/{cid}/assign")
async def assign(cid: str, body: AssignIn, user: dict = Depends(require("support", "edit"))):
    c = await _conv(cid, user)
    u = await db.users.find_one({"_id": body.user_id, "active": True}, {"name": 1})
    if not u:
        raise HTTPException(404, "User not found")
    return await _set(c, {"owner": {"id": u["_id"], "name": u.get("name")}}, user, "support.assigned")


@router.post("/conversations/{cid}/close")
async def close(cid: str, user: dict = Depends(require("support", "edit"))):
    c = await _conv(cid, user)
    await agent.resolve(c, user, "closed by staff")
    return out(await db.support_conversations.find_one({"_id": cid}))


@router.get("/contacts")
async def contacts(user: dict = Depends(require("support", "approve")), q: str | None = Query(None, max_length=100),
                   limit: int = Query(30, ge=1, le=100)):
    """Active client contacts staff can link a Teams sender to (support staff may lack Sales access). Searched on the
    server over contact name/email and customer code/name, so it works however many contacts there are."""
    from app.modules.common import search
    f = {**scope_filter(user), "active": {"$ne": False}}
    if q and q.strip():
        cust_codes = [c["code"] async for c in db.customers.find({**scope_filter(user), **search(q, "name", "code")},
                                                                  {"code": 1}).limit(200)]
        f["$or"] = search(q, "name", "email", "customer_code")["$or"] + ([{"customer_code": {"$in": cust_codes}}]
                                                                         if cust_codes else [])
    found = [c async for c in db.contacts.find(f).sort([("customer_code", 1), ("name", 1)]).limit(limit)]
    codes = list({c["customer_code"] for c in found})
    names = {c["code"]: c["name"] async for c in db.customers.find({"code": {"$in": codes}}, {"code": 1, "name": 1})}
    rows = [{"id": c["_id"], "name": c["name"], "title": c.get("title"), "email": c.get("email"),
             "customer_code": c["customer_code"], "customer_name": names.get(c["customer_code"]),
             "teams_linked": bool(c.get("teams_user_id"))} for c in found]
    return {"items": rows}


class LinkIn(BaseModel):
    contact_id: str


@router.post("/conversations/{cid}/link-contact")
async def link_contact(cid: str, body: LinkIn, user: dict = Depends(require("support", "approve"))):
    """TMS-03: staff verify who the Teams sender is. From then on the sender is matched by Teams id."""
    c = await _conv(cid, user)
    con = await db.contacts.find_one({"_id": body.contact_id, **scope_filter(user)})
    if not con:
        raise HTTPException(404, "Contact not found")
    if con.get("active") is False:
        raise HTTPException(409, f"{con['name']} is inactive. Reactivate the contact first.")
    other = await db.contacts.find_one({"teams_user_id": c["sender_id"], "_id": {"$ne": con["_id"]}})
    if other:
        raise HTTPException(409, f"This Teams account is already linked to {other['name']}")
    if con.get("teams_user_id") == c["sender_id"] and (c.get("client") or {}).get("contact_id") == con["_id"]:
        return out(c)  # already verified as this contact: nothing to do, nothing re-sent
    if con.get("teams_user_id") and con["teams_user_id"] != c["sender_id"]:
        raise HTTPException(409, f"{con['name']} is already linked to another Teams account. Unlink it first.")
    await db.contacts.update_one({"_id": con["_id"]}, {"$set": {"teams_user_id": c["sender_id"],
                                                                "teams_verified_by": actor(user), "teams_verified_at": now()}})
    cust = await db.customers.find_one({"code": con["customer_code"]}, {"name": 1})
    client = {"contact_id": con["_id"], "name": con["name"], "customer_code": con["customer_code"],
              "customer_name": (cust or {}).get("name"), "company_id": con["company_id"]}
    res = await _set(c, {"client": client, "company_id": con["company_id"], "escalation_reason": None}, user,
                     "support.client_verified")
    # the escalation that asked for verification is done; answer what the client asked while waiting
    await db.ai_reviews.update_many({"context.conversation_id": cid, "action": "escalation", "status": "open",
                                     "reason": {"$regex": "^Teams sender is not linked"}},
                                    {"$set": {"status": "approved", "resolved_by": user["_id"], "resolved_at": now(),
                                              "comment": "Sender verified"}})
    conv = await db.support_conversations.find_one({"_id": cid})
    last = await db.support_messages.find_one({"conversation_id": cid, "direction": "in"}, sort=[("at", -1)])
    if last and not conv.get("ai_paused"):
        await db.support_conversations.update_one({"_id": cid}, {"$set": {"status": "open"}})
        conv["status"] = "open"
        res["answered"] = await agent.respond(conv, last["text"])
    return res


@router.post("/contacts/{contact_id}/unlink-teams")
async def unlink_teams(contact_id: str, user: dict = Depends(require("support", "approve"))):
    con = await db.contacts.find_one({"_id": contact_id, **scope_filter(user)})
    if not con:
        raise HTTPException(404, "Contact not found")
    await db.contacts.update_one({"_id": contact_id}, {"$unset": {"teams_user_id": "", "teams_verified_by": "",
                                                                  "teams_verified_at": ""}})
    # TMS-03: conversations verified through this link are no longer verified; the AI stops sharing records there
    await db.support_conversations.update_many({"client.contact_id": contact_id}, {"$set": {"client": None}})
    await audit.log(user, "support.teams_unlinked", "contact", contact_id, before={"teams_user_id": con.get("teams_user_id")},
                    company_id=con.get("company_id"))
    return {"id": contact_id, "teams_user_id": None}


@router.get("/metrics")
async def metrics(user: dict = Depends(require("support")), days: int = Query(30, ge=1, le=365)):
    from datetime import timedelta
    since = now() - timedelta(days=days)
    f = {"opened_at": {"$gte": since}, **scope_filter(user)}
    rows = [r async for r in db.support_sla.aggregate([
        {"$match": f},
        {"$group": {"_id": None, "requests": {"$sum": 1},
                    "replied": {"$sum": {"$cond": [{"$ne": ["$first_reply_at", None]}, 1, 0]}},
                    "within": {"$sum": {"$cond": ["$within_target", 1, 0]}},
                    "avg_first_reply": {"$avg": "$first_reply_seconds"},
                    "resolved": {"$sum": {"$cond": [{"$ne": ["$resolved_at", None]}, 1, 0]}},
                    "avg_resolution": {"$avg": "$resolution_seconds"}}}])]
    r = rows[0] if rows else {"requests": 0, "replied": 0, "within": 0, "avg_first_reply": None, "resolved": 0,
                              "avg_resolution": None}
    r.pop("_id", None)
    r["target_seconds"] = await agent.get("support_sla_seconds", 180)
    r["within_target_pct"] = round(100 * r["within"] / r["replied"], 1) if r["replied"] else None
    by_status = {x["_id"]: x["n"] async for x in db.support_conversations.aggregate([
        {"$match": _scope(user)}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}])}
    failures = await db.ai_failures.count_documents({"at": {"$gte": now() - timedelta(hours=24)}})
    return {**r, "by_status": by_status, "failures_24h": failures, "mode": m365_mode()}


class KnowledgeIn(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    body: str = Field(..., min_length=3, max_length=8000)


@router.get("/knowledge")
async def knowledge(user: dict = Depends(require("support"))):
    return {"items": [out(k) async for k in db.knowledge.find({}).sort("title", 1)]}


@router.post("/knowledge")
async def add_knowledge(body: KnowledgeIn, user: dict = Depends(require("support", "edit"))):
    doc = {"_id": new_id("kb"), "title": body.title, "body": body.body, "approved": False, "created_by": actor(user),
           "created_at": now()}
    await db.knowledge.insert_one(doc)
    await audit.log(user, "knowledge.created", "knowledge", doc["_id"], after={"title": body.title})
    return out(doc)


@router.post("/knowledge/{kid}/approve")
async def approve_knowledge(kid: str, user: dict = Depends(require("support", "approve"))):
    """Only approved articles reach the agent (TMS-04)."""
    res = await db.knowledge.update_one({"_id": kid}, {"$set": {"approved": True, "approved_by": actor(user),
                                                                "approved_at": now()}})
    if not res.matched_count:
        raise HTTPException(404, "Article not found")
    await audit.log(user, "knowledge.approved", "knowledge", kid)
    return out(await db.knowledge.find_one({"_id": kid}))


@router.get("/tickets")
async def tickets(user: dict = Depends(require("support")), status: str | None = "open"):
    f = scope_filter(user)
    if status:
        f["status"] = status
    return await page("tickets", f, [("created_at", -1)], 200)
