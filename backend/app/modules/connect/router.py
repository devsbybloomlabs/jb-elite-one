"""/api/connect: Bloom Connect inside JB Elite (P26B). RBAC: `sales` for the customer's Chats tab and pushes, `marketing`
for the credit meter and the demo simulator, `admin` for registering the webhook. The webhook itself has no user: the
HMAC signature proves Connect sent it (see `sync.py`)."""

import json
import time
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.core import audit, ratelimit, settings_store
from app.core.auth import client_ip
from app.core.db import db, register_indexes
from app.core.ids import now
from app.core.links import base_url
from app.core.rbac import require, scope_filter
from app.core.settings_store import get_setting
from app.integrations import bloom_connect
from app.integrations.bloom_connect.base import ConnectError
from app.modules.activity import service as activity
from app.modules.connect import sync

router = APIRouter(prefix="/connect", tags=["connect"])


@register_indexes
async def _indexes():
    await db.connect_events.create_index("delivery_id", unique=True)
    await db.connect_events.create_index("sig_key", unique=True, partialFilterExpression={"sig_key": {"$type": "string"}})
    await db.connect_events.create_index("received_at", expireAfterSeconds=90 * 86400)
    await db.tasks.create_index("connect_key", unique=True, partialFilterExpression={"connect_key": {"$type": "string"}})


def _err(e: ConnectError):
    return HTTPException(502 if e.status in (0, 500, 502, 503) else (e.status if 400 <= e.status < 500 else 502), str(e))


async def _customer(code: str, user: dict) -> dict:
    c = await db.customers.find_one({"code": code, **scope_filter(user)})
    if not c:
        raise HTTPException(404, "Customer not found")
    return c


async def _webhook_state() -> dict:
    wid = get_setting("BLOOM_CONNECT_WEBHOOK_ID")
    return {"registered": bool(wid and get_setting("BLOOM_CONNECT_WEBHOOK_SECRET")), "id": wid,
            "url": get_setting("BLOOM_CONNECT_WEBHOOK_URL")}


# ---- webhook (no user auth: the signature proves Connect sent it) ----

@router.post("/webhook")
async def webhook(request: Request):
    body = await request.body()
    ip_key = f"connect:{client_ip(request)}"
    if ratelimit.blocked(ip_key):  # P27 (SEC3-10): a caller that keeps sending bad signatures stops costing audit rows
        raise HTTPException(429, "Too many requests")
    try:
        return await sync.process(body, request.headers)
    except PermissionError:
        ratelimit.fail(ip_key)
        raise HTTPException(401, "Invalid signature")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(500, str(e))


# ---- status, credits ----

@router.get("/status")
async def status(user: dict = Depends(require("sales"))):
    out = {"mode": bloom_connect.mode(), "key_set": bool(get_setting("BLOOM_CONNECT_API_KEY")), "webhook": await _webhook_state()}
    try:
        out["balance"] = (await bloom_connect.client().credits()).get("balance")
    except ConnectError as e:
        out["error"] = str(e)
    return out


@router.get("/credits")
async def credits_view(user: dict = Depends(require("marketing")), days: int = Query(30, ge=1, le=120)):
    """The balance Connect reports now, its credit ledger and AI cost for the period."""
    cl = bloom_connect.client()
    end = now().date()
    start = (end - timedelta(days=days)).isoformat()
    try:
        return {"mode": bloom_connect.mode(), "balance": await cl.credits(),
                "ledger": await cl.credit_ledger(start=start, end=end.isoformat()),
                "ai_cost": await cl.ai_cost(start=start, end=end.isoformat())}
    except ConnectError as e:
        raise _err(e)


# ---- hub actions ----

class RegisterIn(BaseModel):
    url: str | None = Field(None, max_length=500)  # defaults to this server's public address


@router.post("/webhook/register")
async def register_webhook(request: Request, body: RegisterIn | None = None, user: dict = Depends(require("admin", "edit"))):
    """Create the webhook subscription in Connect that points at our receiver, and keep its signing secret. Replaces the
    subscription made before (one subscription named JB Elite One)."""
    url = (body.url if body and body.url else None) or f"{base_url(request, 'PUBLIC_API_URL', 'APP_BASE_URL', 'PORTAL_BASE_URL')}/api/connect/webhook"
    live = bloom_connect.mode() == "live"
    if live:  # FLOW3-12: Connect would accept an address it can never reach and the hub would show a green "registered"
        from app.core import netguard
        if not await netguard.public_url(url):
            raise HTTPException(422, "Connect can only deliver to a public https address. Set the public API address "
                                     "(PUBLIC_API_URL or APP_BASE_URL) or pass a url that resolves to a public host.")
    cl = bloom_connect.client()
    try:
        old = get_setting("BLOOM_CONNECT_WEBHOOK_ID")
        if old:
            await cl.delete_webhook(old)
        else:  # a half-finished earlier try may have left one with our name
            for w in await cl.list_webhooks():
                if w.get("name") == sync.WEBHOOK_NAME:
                    await cl.delete_webhook(w.get("id"))
        w = await cl.create_webhook(url=url, events=sync.SUBSCRIBE, name=sync.WEBHOOK_NAME)
    except ConnectError as e:
        raise _err(e)
    if not w.get("signing_secret"):
        raise HTTPException(502, "Connect did not return a signing secret")
    await settings_store.save("BLOOM_CONNECT_WEBHOOK_SECRET", w["signing_secret"], user)
    await settings_store.save("BLOOM_CONNECT_WEBHOOK_ID", str(w["id"]), user)
    await settings_store.save("BLOOM_CONNECT_WEBHOOK_URL", url, user)
    await audit.log(user, "connect.webhook_registered", "integration", "bloom_connect_api", meta={"url": url, "events": sync.SUBSCRIBE})
    return {"registered": True, "id": w["id"], "url": url, "events": sync.SUBSCRIBE, "mode": "live" if live else "mock",
            "note": None if live else "Demo mode: no real subscription was made in Connect; the receiver accepts simulated events only."}


@router.delete("/webhook/register")
async def unregister_webhook(user: dict = Depends(require("admin", "edit"))):
    """Remove the subscription from Connect and forget its signing secret."""
    wid = get_setting("BLOOM_CONNECT_WEBHOOK_ID")
    if wid:
        try:
            await bloom_connect.client().delete_webhook(wid)
        except ConnectError as e:
            raise _err(e)
    for name in ("BLOOM_CONNECT_WEBHOOK_SECRET", "BLOOM_CONNECT_WEBHOOK_ID", "BLOOM_CONNECT_WEBHOOK_URL"):
        if settings_store.source_of(name) == "saved":
            await settings_store.clear(name, user)
    await audit.log(user, "connect.webhook_removed", "integration", "bloom_connect_api")
    return {"registered": False}


# ---- customer page: Chats tab ----

class MessageIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)


async def _chat_contact(cid: str, user: dict) -> tuple[dict, dict]:
    con = await db.contacts.find_one({"_id": cid})
    if not con:
        raise HTTPException(404, "Contact not found")
    cust = await _customer(con["customer_code"], user)
    return con, cust


@router.get("/customers/{code}/chats")
async def customer_chats(code: str, user: dict = Depends(require("sales")), messages: int = Query(40, ge=1, le=100)):
    """Each of the customer's contacts with its Connect thread (oldest first). A contact that Connect already knows by
    phone or email is linked on the way; nothing is created until someone presses Push."""
    await _customer(code, user)
    cl = bloom_connect.client()
    rows, error = [], None
    async for con in db.contacts.find({"customer_code": code, "active": {"$ne": False}}).sort([("is_primary", -1), ("name", 1)]):
        row = {"id": con["_id"], "name": con.get("name"), "title": con.get("title"), "phone": con.get("phone"), "email": con.get("email"),
               "connect_contact_id": con.get("connect_contact_id"), "messages": [], "can_push": bool(con.get("phone") or con.get("email"))}
        try:
            cid = await sync.link_contact(con, create=False)
            row["connect_contact_id"] = cid
            if cid:
                try:
                    row["messages"] = await cl.list_messages(cid, limit=messages)
                except ConnectError as e:
                    if e.status != 404:
                        raise
                    # the contact was deleted in Connect (or a demo restart forgot it): drop the stale link, look again
                    await db.contacts.update_one({"_id": con["_id"]}, {"$unset": {"connect_contact_id": ""}})
                    row["connect_contact_id"] = cid = await sync.link_contact({k: v for k, v in con.items() if k != "connect_contact_id"}, create=False)
                    if cid:
                        row["messages"] = await cl.list_messages(cid, limit=messages)
        except ConnectError as e:
            error = str(e)
        rows.append(row)
    return {"mode": bloom_connect.mode(), "contacts": rows, "error": error,
            "linked": sum(1 for r in rows if r["connect_contact_id"])}


@router.post("/customers/{code}/push")
async def push_customer(code: str, user: dict = Depends(require("sales", "edit"))):
    await _customer(code, user)
    try:
        return await sync.push_customer(code, user)
    except ConnectError as e:
        raise _err(e)


@router.post("/contacts/{cid}/push")
async def push_contact(cid: str, user: dict = Depends(require("sales", "edit"))):
    con, cust = await _chat_contact(cid, user)
    if not (con.get("phone") or con.get("email")):
        raise HTTPException(422, "Add a phone number or email to this contact first")
    try:
        connect_id = await sync.link_contact(con)
    except ConnectError as e:
        raise _err(e)
    await audit.log(user, "connect.contact_pushed", "contact", cid, company_id=cust["company_id"], meta={"connect_contact_id": connect_id})
    return {"connect_contact_id": connect_id}


@router.post("/contacts/{cid}/messages")
async def send_message(cid: str, body: MessageIn, user: dict = Depends(require("sales", "edit"))):
    """Reply to the customer's contact through Connect (their channel, usually WhatsApp). Marked as a person's reply so
    the AI does not also answer."""
    con, cust = await _chat_contact(cid, user)
    connect_id = con.get("connect_contact_id")
    if not connect_id:
        raise HTTPException(409, "Push this contact to Connect first")
    try:
        res = await bloom_connect.client().send_message(connect_id, body.body.strip(), human_reply=True)
    except ConnectError as e:
        if e.status == 404:
            await db.contacts.update_one({"_id": cid}, {"$unset": {"connect_contact_id": ""}})
            raise HTTPException(409, "This contact is no longer in Connect. Push it again.")
        raise _err(e)
    await audit.log(user, "connect.message_sent", "contact", cid, company_id=cust["company_id"],
                    meta={"connect_contact_id": connect_id, "message_id": res.get("message_id"), "chars": len(body.body)})
    await activity.post("story", user=user, module="sales", company_id=cust["company_id"],
                        title=f"Replied to {con.get('name')} on {(res.get('channel') or 'WhatsApp').replace('_', ' ').title()}",
                        body=body.body.strip()[:1000], customer={"code": cust["code"], "name": cust["name"]},
                        tags=[activity.activity_tag("BloomConnect", auto=True)], key=f"connect_out:{res.get('message_id') or uuid.uuid4().hex}")
    return {"message_id": res.get("message_id"), "channel": res.get("channel")}


@router.get("/opportunities/{oid}/link")
async def opportunity_link(oid: str, user: dict = Depends(require("sales"))):
    """Where "Open in Connect" should land for a deal: the contact's chat when linked, else the deals board."""
    opp = await db.opportunities.find_one({"_id": oid, **scope_filter(user)})
    if not opp:
        raise HTTPException(404, "Opportunity not found")
    con = await db.contacts.find_one({"customer_code": opp.get("customer_code"), "connect_contact_id": {"$exists": True}},
                                     sort=[("is_primary", -1)])
    return {"connect_contact_id": (con or {}).get("connect_contact_id"), "connect_deal_id": opp.get("connect_deal_id"),
            "customer_code": opp.get("customer_code")}


# ---- demo simulator (mock mode only) ----

class MockEventIn(BaseModel):
    event: str = Field("new_message", pattern=r"^(contactCreated|new_message|humanAlerted|taskCreated|taskCompleted|booked|creditsSpent|lowCreditBalance|dailySummaryCreated)$")
    customer_code: str | None = None  # use this customer's primary contact (name, email, phone)
    text: str | None = Field(None, max_length=1000)


@router.post("/mock/event")
async def mock_event(body: MockEventIn, user: dict = Depends(require("marketing", "create"))):
    """Make Connect "send" us an event: builds the real payload shape, signs it as Connect would and runs it through the
    same receiver the live webhook uses."""
    if bloom_connect.mode() != "mock":
        raise HTTPException(409, "The simulator only runs in mock mode")
    con = None
    if body.customer_code:
        await _customer(body.customer_code, user)
        con = await db.contacts.find_one({"customer_code": body.customer_code}, sort=[("is_primary", -1)])
    first, _, last = ((con or {}).get("name") or "Demo Contact").partition(" ")
    contact = {"id": (con or {}).get("connect_contact_id") or f"ctc_sim_{uuid.uuid4().hex[:6]}", "first_name": first, "last_name": last,
               "email": (con or {}).get("email") or f"demo.{uuid.uuid4().hex[:5]}@example.com",
               "phone_number": (con or {}).get("phone") or "+639170000000", "human_alerted": body.event == "humanAlerted",
               "human_alert_reason": "Customer asked for a discount the AI can't approve." if body.event == "humanAlerted" else None}
    p: dict = {"event": body.event, "contact": contact, "agent": {"id": "agt_front", "name": "Front Desk"},
               "user": {"id": "acct_jb", "email": "ops@jbelite.example"}}
    uid = uuid.uuid4().hex[:8]
    if body.event == "new_message":
        p["message"] = {"id": f"msg_{uid}", "body": body.text or "Hi, can I get an update on my order?", "direction": "inbound",
                        "status": "received", "created_at": now().isoformat(), "channel": "whatsapp"}
    elif body.event in ("taskCreated", "taskCompleted"):
        p["message"] = {"id": f"tsk_{uid}", "title": body.text or "Follow up on the quote", "description": "Created in Connect", "priority": "high",
                        "source": "ai_tool"}
    elif body.event == "booked":
        p["appointment"] = {"appointment_id": f"apt_{uid}", "start_time": (now() + timedelta(days=2)).isoformat(), "description": body.text or "Site walk-through",
                            "status": "Confirmed"}
    elif body.event == "creditsSpent":
        p["credits"] = 24
    elif body.event == "lowCreditBalance":
        p = {"event": "Low Credit Balance", "balance": 80, "threshold": 100, "account_email": "ops@jbelite.example"}
    elif body.event == "dailySummaryCreated":
        p = {"event": body.event, "user": p["user"], "message": {"body": body.text or "12 conversations, 3 handed to a person, 2 appointments booked."}}
    if body.event in ("new_message", "contactCreated"):  # the simulated person exists in the mock Connect too
        from app.integrations.bloom_connect import mock as m
        st = m._state()
        st["contacts"].setdefault(contact["id"], {**contact, "name": f"{first} {last}".strip(), "channel": "whatsapp", "tags": [],
                                                  "is_bot_active": True, "last_message_at": None})
        if body.event == "new_message":
            st["messages"].setdefault(contact["id"], []).append({**p["message"], "contact_id": contact["id"], "type": "message", "source": None, "author": None})
    raw = json.dumps(p).encode()
    ts = str(int(time.time()))
    secret = sync.signing_secret()
    headers = {"X-Webhook-Signature": bloom_connect.sign(raw, ts, secret), "X-Webhook-Timestamp": ts,
               "X-Webhook-Delivery": f"sim-{uid}", "X-Webhook-Event": p["event"]}
    result = await sync.process(raw, headers)
    await audit.log(user, "connect.mock_event", "connect_event", f"sim-{uid}", meta={"event": body.event})
    return {"event": body.event, "result": result}
