"""/api/comms: the AI-sorted inbox (COM-02..08) and the task list it feeds (COM-05)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core import quota
from app.ai import llm
from app.core import audit, offline
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import can, require, scope_filter
from app.integrations.m365 import mail, mode as m365_mode
from app.integrations.messaging.channels import CHANNELS
from app.modules.comms import inbox, replies, rfq, suppliers
from app.modules.comms.routing import CATEGORIES, route
from app.modules.comms import tasks as task_ops
from app.modules.comms.tasks import ACTIVE as ACTIVE_TASKS
from app.modules.activity import service as activity
from app.modules.common import actor, get_scoped, out, page, search

register(Dataset("messages", "Inbox messages", "messages", "comms",
                 [("received_at", "Received", "date"), ("channel", "Channel"), ("from_email", "From"),
                  ("subject", "Subject"), ("category", "Category"), ("confidence", "Confidence"),
                  ("status", "Status"), ("department", "Department"), ("assigned_to.name", "Assigned to")],
                 scoped=True, sort=[("received_at", -1)]))
register(Dataset("tasks", "Tasks", "tasks", "comms",
                 [("title", "Task"), ("department", "Department"), ("assigned_to.name", "Assigned to"),
                  ("priority", "Priority"), ("status", "Status"), ("due_at", "Due", "date"), ("created_at", "Created", "date")],
                 scoped=True, sort=[("created_at", -1)]))

router = APIRouter(prefix="/comms", tags=["comms"])
LIST_FIELDS = {"body": 0, "actions": 0, "entities": 0}


async def _my_inbox(user: dict) -> dict:
    """P28 (SEC4-8): comms managers (approve) read the whole company inbox; everyone else reads the messages assigned to
    them or routed to their department (routing already sets `assigned_to` and `department`)."""
    if await can(user, "comms", "approve"):
        return {}
    ors: list[dict] = [{"assigned_to.id": user["_id"]}]
    dept = (user.get("department") or "").strip().lower()
    if dept:
        ors.append({"department": dept})
    return {"$or": ors}


def _and(f: dict, mine: dict) -> dict:
    return {"$and": [f, mine]} if mine else f


async def _message(mid: str, user: dict) -> dict:
    msg = await get_scoped("messages", mid, user, "Message")
    mine = await _my_inbox(user)
    if mine and not await db.messages.count_documents({"_id": mid, **mine}):
        raise HTTPException(404, "Message not found")
    return msg


def _message_filter(user: dict, q: str | None, status: str | None, mine: bool, channel: str | None) -> dict:
    """The inbox list's filter (category aside), shared with /stats so a category count is what its chip opens."""
    f = {**scope_filter(user), **search(q, "subject", "from_email", "from_name", "summary")}
    if status:
        f["status"] = status
    elif not q:
        f["status"] = {"$ne": "spam"}
    if channel:
        f["channel"] = channel
    if mine:
        f["assigned_to.id"] = user["_id"]
    return f


@router.get("/messages")
async def list_messages(user: dict = Depends(require("comms")), q: str | None = None, category: str | None = None,
                        status: str | None = None, mine: bool = False, channel: str | None = None,
                        limit: int = Query(100, ge=1, le=500), skip: int = Query(0, ge=0)):
    f = _and(_message_filter(user, q, status, mine, channel), await _my_inbox(user))
    if category:
        f["category"] = category
    total = await db.messages.count_documents(f)
    items = [out(m) async for m in db.messages.find(f, LIST_FIELDS).sort("received_at", -1).skip(skip).limit(limit)]
    return {"items": items, "total": total}


@router.get("/stats")
async def stats(user: dict = Depends(require("comms")), mine: bool = False, q: str | None = None,
                status: str | None = None, channel: str | None = None, listed: bool = False):
    """`listed=true` (the Inbox chips) counts each category with the list's own filters (mine, status, search), so the
    number on a chip is what it opens (SALES-18). Without it: open messages company-wide, as before."""
    inbox_mine = await _my_inbox(user)
    f = _and(scope_filter(user), inbox_mine)
    match = _and(_message_filter(user, q, status, mine, channel), inbox_mine) if listed \
        else _and({**scope_filter(user), "status": {"$nin": ["closed", "spam"]}}, inbox_mine)
    by_cat = {r["_id"]: r["n"] async for r in db.messages.aggregate([
        {"$match": match}, {"$group": {"_id": "$category", "n": {"$sum": 1}}}])}
    by_status = {r["_id"]: r["n"] async for r in db.messages.aggregate([
        {"$match": f}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}])}
    mine = await db.tasks.count_documents({"assigned_to.id": user["_id"], "status": {"$in": ACTIVE_TASKS}})
    return {"by_category": by_cat, "by_status": by_status, "my_open_tasks": mine, "mode": m365_mode()}


@router.get("/messages/{mid}")
async def get_message(mid: str, user: dict = Depends(require("comms"))):
    msg = await _message(mid, user)
    d = out(msg)
    if msg.get("task_id"):
        d["task"] = out(await db.tasks.find_one({"_id": msg["task_id"]}))
    qid = msg.get("links", {}).get("quotation_id")
    if qid:
        qt = await db.quotations.find_one({"_id": qid}, {"number": 1, "status": 1, "total_minor": 1, "currency": 1,
                                                          "lines.sku": 1, "lines.qty": 1, "lines.shortfall": 1})
        d["quotation"] = out(qt)
    review_ids = [a["review_id"] for a in msg.get("actions", []) if a.get("review_id")]
    if msg.get("review_id"):
        review_ids.append(msg["review_id"])
    d["reviews"] = [out(r) async for r in db.ai_reviews.find({"_id": {"$in": review_ids}},
                                                             {"action": 1, "label": 1, "status": 1, "reason": 1,
                                                              "assigned_to": 1, "proposed": 1, "created_at": 1})]
    return d


class ReassignIn(BaseModel):
    user_id: str


@router.get("/messages/{mid}/assignees")
async def assignees(mid: str, user: dict = Depends(require("comms", "edit")), q: str | None = Query(None, max_length=60)):
    """P24 (FLOW-17): the people this message can be handed to: active staff of its company who work the inbox."""
    import re
    msg = await _message(mid, user)
    f: dict = {"kind": {"$ne": "customer"}, "active": True}
    if msg.get("company_id"):
        f["company_ids"] = {"$in": [msg["company_id"], "*"]}
    if q:
        f["name"] = {"$regex": re.escape(q.strip()), "$options": "i"}
    out_ = []
    async for p in db.users.find(f, {"name": 1, "role_ids": 1, "department": 1}).sort("name", 1).limit(300):
        if await can(p, "comms", "edit"):
            out_.append({"id": p["_id"], "name": p.get("name"), "department": p.get("department")})
        if len(out_) >= 50:
            break
    return {"items": out_}


@router.post("/messages/{mid}/reassign")
async def reassign(mid: str, body: ReassignIn, user: dict = Depends(require("comms", "edit"))):
    msg = await _message(mid, user)
    person = await db.users.find_one({"_id": body.user_id, "active": True})
    if not person:
        raise HTTPException(404, "User not found")
    cos = person.get("company_ids") or []
    if not await can(person, "comms", "edit") or (msg.get("company_id") and "*" not in cos and msg["company_id"] not in cos):
        raise HTTPException(400, f"{person.get('name')} can't work on this message (no inbox access for {msg.get('company_id')})")
    who = {"id": person["_id"], "name": person.get("name")}
    await db.messages.update_one({"_id": mid}, {"$set": {"assigned_to": who, "updated_at": now()}})
    if msg.get("task_id"):
        await db.tasks.update_one({"_id": msg["task_id"]}, {"$set": {"assigned_to": who, "updated_at": now()}})
    else:
        tid = new_id("tsk")
        await db.tasks.insert_one({"_id": tid, "title": f"Message: {msg.get('subject') or 'no subject'}"[:160],
                                   "kind": "message", "message_id": mid, "department": msg.get("department"),
                                   "role": None, "assigned_to": who, "priority": msg.get("priority", "normal"),
                                   "status": "open", "due_at": now(), "company_id": msg.get("company_id"),
                                   "created_at": now()})
        await db.messages.update_one({"_id": mid}, {"$set": {"task_id": tid}})
    await audit.log(user, "message.reassigned", "message", mid, before={"assigned_to": msg.get("assigned_to")},
                    after={"assigned_to": who}, company_id=msg.get("company_id"))
    return out(await db.messages.find_one({"_id": mid}))


class RecategorizeIn(BaseModel):
    category: str
    run_automation: bool = True


@router.post("/messages/{mid}/recategorize")
async def recategorize(mid: str, body: RecategorizeIn, user: dict = Depends(require("comms", "edit"))):
    """A person corrects the AI's category; the message is re-routed and that category's automation runs."""
    msg = await _message(mid, user)
    if body.category not in CATEGORIES:
        raise HTTPException(400, f"Category must be one of {', '.join(CATEGORIES)}")
    await db.messages.update_one({"_id": mid}, {"$set": {"category": body.category, "updated_at": now(),
                                                         "confidence": None, "category_by": actor(user),
                                                         "summary": f"Re-sorted by {user.get('name')}: {msg.get('subject') or ''}"[:200],
                                                         "status": "spam" if body.category == "spam" else
                                                         ("new" if msg["status"] in ("spam", "in_review") else msg["status"])}})
    await audit.log(user, "message.recategorized", "message", mid, before={"category": msg.get("category")},
                    after={"category": body.category}, company_id=msg.get("company_id"))
    msg = await db.messages.find_one({"_id": mid})
    if body.category != "spam":
        await route(msg, user)
        if body.run_automation and not msg.get("injection_flags"):
            await inbox.automate(await db.messages.find_one({"_id": mid}))
    return out(await db.messages.find_one({"_id": mid}))


class LinkCustomerIn(BaseModel):
    customer_code: str | None = None  # an existing customer to match the sender to
    new_name: str | None = Field(None, min_length=2, max_length=120)  # or the name of a new prospect to create


@router.post("/messages/{mid}/link-customer")
async def link_customer(mid: str, body: LinkCustomerIn, user: dict = Depends(require("comms", "edit"))):
    """OPS-14: an RFQ from an unknown sender can be matched to a customer, or turned into a new prospect, so it can be quoted."""
    msg = await _message(mid, user)
    if not await can(user, "sales", "create"):
        raise HTTPException(403, "You don't have create access to sales")
    if (msg.get("sender") or {}).get("type") != "unknown":
        raise HTTPException(409, "This sender is already matched")
    email = (msg.get("from_email") or "").strip().lower()
    if not email or "@" not in email:
        raise HTTPException(400, "Only an email sender can be matched here")
    from app.modules.sales import customers as sales_customers  # shared helper lives in the sales service file
    if body.customer_code:
        cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
        if not cust:
            raise HTTPException(404, "Customer not found")
    elif body.new_name:
        cust = await sales_customers.insert_customer(
            {"_id": new_id("cus"), "name": body.new_name.strip(), "company_id": msg.get("company_id") or "JBE-PH", "country": "PH",
             "industry": None, "address": None, "payment_terms_days": 30, "credit_limit": None, "currency": "PHP",
             "account_owner_email": user.get("email"), "active": True, "prospect": True, "created_at": now(),
             "created_by": user["_id"]}, user, reason=f"Created from message {mid}")
    else:
        raise HTTPException(422, "Pick a customer or give the new customer's name")
    name = (msg.get("from_name") or email.split("@")[0]).strip() or email
    con = await db.contacts.find_one({"customer_code": cust["code"], "email": email})
    if not con:
        con = {"_id": new_id("con"), "name": name if len(name) >= 2 else email, "email": email, "phone": None, "title": None,
               "is_primary": not await db.contacts.count_documents({"customer_code": cust["code"]}), "decision_maker": False,
               "customer_code": cust["code"], "company_id": cust["company_id"], "created_at": now()}
        await db.contacts.insert_one(con)
        await audit.log(user, "contact.created", "customer", cust["code"], after=con, company_id=cust["company_id"])
    sender = {"type": "customer", "customer_code": cust["code"], "customer_name": cust["name"], "contact_id": con["_id"],
              "name": con["name"]}
    await db.messages.update_one({"_id": mid}, {"$set": {"sender": sender, "updated_at": now()}})
    await audit.log(user, "message.sender_linked", "message", mid, after={"customer_code": cust["code"]}, company_id=msg.get("company_id"))
    return out(await db.messages.find_one({"_id": mid}))


@router.post("/messages/{mid}/draft-quote")
async def draft_quote(mid: str, user: dict = Depends(require("comms", "edit"))):
    msg = await _message(mid, user)
    if not await can(user, "sales", "create"):
        raise HTTPException(403, "You don't have create access to sales")
    return await rfq.draft_from_message(msg)


@router.post("/messages/{mid}/track-supplier")
async def track_supplier(mid: str, user: dict = Depends(require("comms", "edit"))):
    msg = await _message(mid, user)
    return await suppliers.track(msg)


@router.post("/messages/{mid}/draft-reply")
async def draft_reply(mid: str, user: dict = Depends(require("comms", "edit")), _q: dict = Depends(quota.limit("model_ask", 60, model=True))):
    msg = await _message(mid, user)
    if msg.get("category") in replies.NO_REPLY:
        raise HTTPException(400, "No reply is drafted for this category")
    if (msg.get("draft_reply") or {}).get("status") == "sent":
        raise HTTPException(409, "A reply was already sent")
    return await replies.draft(msg)


class ReplyIn(BaseModel):
    text: str = Field(..., min_length=2, max_length=10000)


@router.put("/messages/{mid}/reply")
async def edit_reply(mid: str, body: ReplyIn, user: dict = Depends(require("comms", "edit"))):
    """A person writes or edits the reply; it is theirs now, so it is ready to send."""
    msg = await _message(mid, user)
    dr = msg.get("draft_reply") or {}
    if dr.get("status") == "sent":
        raise HTTPException(409, "A reply was already sent")
    if dr.get("status") == "needs_review" and not await can(user, "comms", "approve"):
        raise HTTPException(403, "This reply is waiting for review by a manager")
    entry = {**dr, "text": body.text, "status": "ready", "edited_by": actor(user), "edited_at": now()}
    await db.messages.update_one({"_id": mid}, {"$set": {"draft_reply": entry, "updated_at": now()}})
    await audit.log(user, "message.reply_edited", "message", mid, company_id=msg.get("company_id"))
    return out(await db.messages.find_one({"_id": mid}))


@router.post("/messages/{mid}/reply/send")
async def send_reply(mid: str, user: dict = Depends(require("comms", "edit"))):
    msg = await _message(mid, user)
    dr = msg.get("draft_reply") or {}
    if dr.get("status") == "sent":
        raise HTTPException(409, "A reply was already sent")
    if dr.get("status") != "ready" or not dr.get("text"):
        raise HTTPException(409, "The reply needs review before it can be sent" if dr.get("status") == "needs_review"
                            else "There is no reply ready to send")
    claimed = await db.messages.update_one({"_id": mid, "draft_reply.status": "ready"},
                                           {"$set": {"draft_reply.status": "sending"}})
    if not claimed.modified_count:
        raise HTTPException(409, "A reply was already sent")
    subject = msg.get("subject") or ""
    subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    if msg["channel"] == "email":
        from app.modules.m365.sendas import sender_for  # P26D: "send as me" when the person turned it on
        oid = await mail().send(msg["from_email"], subject, dr["text"], reply_to_id=msg["external_id"],
                                meta={"message_id": mid}, sender=await sender_for(user["_id"]))
    else:
        from app.integrations.messaging.channels import send
        oid = await send(msg["channel"], msg["from_email"], dr["text"], {"message_id": mid})
    await db.messages.update_one({"_id": mid}, {"$set": {
        "draft_reply.status": "sent", "draft_reply.sent_at": now(), "draft_reply.sent_by": actor(user),
        "draft_reply.outbox_id": oid, "status": "replied", "updated_at": now()},
        "$push": {"actions": {"at": now(), "kind": "reply_sent", "outcome": "done", "by": actor(user)}}})
    await audit.log(user, "message.reply_sent", "message", mid, after={"to": msg["from_email"], "outbox_id": oid},
                    company_id=msg.get("company_id"))
    return out(await db.messages.find_one({"_id": mid}))


@router.post("/messages/{mid}/close")
async def close_message(mid: str, user: dict = Depends(require("comms", "edit"))):
    msg = await _message(mid, user)
    await db.messages.update_one({"_id": mid}, {"$set": {"status": "closed", "closed_by": actor(user), "updated_at": now()}})
    if msg.get("task_id"):
        await db.tasks.update_one({"_id": msg["task_id"], "status": "open"},
                                  {"$set": {"status": "done", "done_at": now(), "done_by": actor(user)}})
    await audit.log(user, "message.closed", "message", mid, company_id=msg.get("company_id"))
    return out(await db.messages.find_one({"_id": mid}))


@router.get("/tasks")
async def list_tasks(user: dict = Depends(require("comms")), status: str | None = "open", mine: bool = True,
                     department: str | None = None, q: str | None = None,
                     limit: int = Query(200, ge=1, le=1000), skip: int = Query(0, ge=0)):
    f = {**scope_filter(user), **search(q, "title")}
    if status:  # "open" means every active task (not started, in progress, on hold)
        f["status"] = {"$in": ACTIVE_TASKS} if status == "open" else "open" if status == "not_started" else status
    if mine:
        f["assigned_to.id"] = user["_id"]
    if department:
        f["department"] = department
    return await page("tasks", f, [("due_at", 1)], limit, skip)


@router.post("/tasks/{tid}/done")
async def task_done(tid: str, body: task_ops.DoneIn | None = None, user: dict = Depends(require("comms", "edit"))):
    task = await get_scoped("tasks", tid, user, "Task")
    return await task_ops.complete(task, user, await offline.when(body.captured_at if body else None, "task_done"),
                                   body.remarks if body else None)


class InboundIn(BaseModel):
    channel: str = "email"
    from_email: str = Field(..., min_length=3, max_length=200, description="Email, or a phone/handle for messaging channels")
    from_name: str | None = Field(None, max_length=200)
    subject: str = Field("", max_length=300)
    body: str = Field(..., min_length=1, max_length=20000)
    message_id: str | None = Field(None, max_length=200)

    @field_validator("from_email", "subject", "body")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @model_validator(mode="after")
    def _check(self):
        if not self.body:
            raise ValueError("Message can't be empty")
        if self.channel == "email" and not inbox.EMAIL_RX.match(self.from_email.lower()):
            raise ValueError("From must be a valid email address")
        return self


@router.post("/mock/inbound")
async def mock_inbound(body: InboundIn, user: dict = Depends(require("comms", "create"))):
    """Dev/demo only (M365_MODE=mock): drop a message in the mock inbox and process it straight away."""
    if m365_mode() != "mock":
        raise HTTPException(404, "Not available")
    if body.channel != "email" and body.channel not in CHANNELS:
        raise HTTPException(400, "Unknown channel")
    raw = {"message_id": body.message_id or new_id("mail"), "from_email": str(body.from_email),
           "from_name": body.from_name, "subject": body.subject, "body": body.body, "received_at": now()}
    if body.channel == "email":
        raw = await mail().deliver(**{k: raw[k] for k in ("from_email", "from_name", "subject", "body", "message_id")})
        res = await inbox.receive(raw)
        await mail().mark_processed(raw["message_id"])
    else:
        res = await inbox.receive(raw, channel=body.channel)
    await audit.log(user, "comms.mock_inbound", "message", res["_id"], company_id=res.get("company_id"))
    return out(res)


@router.post("/poll")
async def poll_now(user: dict = Depends(require("comms", "create"))):
    return await inbox.poll()


@router.get("/ai-usage")
async def ai_usage(user: dict = Depends(require("admin")), days: int = Query(30, ge=1, le=365)):
    return await llm.usage_summary(days)
