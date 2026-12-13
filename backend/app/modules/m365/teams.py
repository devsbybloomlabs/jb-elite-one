"""The JB Elite One Teams bot (P26D): /api/m365/teams.

* Inbound: Bot Framework posts activities to /bot/messages (verified in graph mode, see integrations/m365/bot.py). A
  linked person (signed in with Microsoft once) can answer an approval card with Approve or Reject, or type
  "approvals", "brief" or "help". The decision goes through `approvals.can_decide` and `approvals.decide`, exactly the
  rules of the Sign-off Desk (own request, wrong step, company scope and the reject reason all hold).
* Outbound (jobs): approval cards to the people who can decide the current step; urgent alerts to a person's own chat and
  per-module channel posts (rule `teams_notifications`); the morning brief for people who opted in.
Everything is sent through integrations/m365/bot.py: mock mode writes to `mock_teams_cards`."""

import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from app import rules
from app.core import approvals, audit, jobs
from app.core import ratelimit
from app.core.auth import client_ip, current_user
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import now
from app.core.settings_store import get_setting
from app.integrations import m365
from app.integrations.m365 import bot, teams_app
from app.modules.m365 import cards, links

log = logging.getLogger("m365.teams")
router = APIRouter(prefix="/teams", tags=["m365"])

# Which notifications may go to a shared channel, by entity. P27 (SEC3-6): personal HR notifications (leave decisions, payroll,
# expense rejections) are never here: they go to the person's own chat only, never to everyone in a channel.
ENTITY_MODULE = {"approval": "approvals", "invoice": "finance", "ar_invoice": "finance", "quotation": "sales",
                 "opportunity": "sales", "ticket": "service", "work_order": "service", "sales_order": "logistics",
                 "shipment": "logistics", "purchase_order": "purchasing"}
PERSONAL_ENTITIES = {"leave", "payroll", "overtime", "payslip", "expense", "expense_claim", "claim", "advance", "attendance"}


# ---------- who is this ----------

async def _linked_user(activity: dict) -> tuple[dict | None, dict | None]:
    """(user, link) for the person who sent an activity: by Entra object id and tenant; mock mode also by email."""
    frm = activity.get("from") or {}
    tid = ((activity.get("channelData") or {}).get("tenant") or {}).get("id")
    link = None
    if frm.get("aadObjectId"):
        link = await db.m365_links.find_one({"oid": frm["aadObjectId"], **({"tid": tid} if tid else {})})
    if not link and m365.mode() == "mock" and frm.get("email"):
        link = await db.m365_links.find_one({"upn": frm["email"].strip().lower()})
    user = await db.users.find_one({"_id": link["_id"], "active": True, "kind": {"$ne": "customer"}}) if link else None
    return (user, link) if user else (None, link)


async def _remember_conversation(user: dict, activity: dict):
    conv, svc = (activity.get("conversation") or {}), activity.get("serviceUrl")
    if m365.mode() != "mock" and not bot.valid_service_url(svc):
        return  # never store a connector address that is not a Microsoft host (P27, SEC3-10)
    if conv.get("id") and svc and conv.get("conversationType", "personal") == "personal":
        await db.m365_links.update_one({"_id": user["_id"]}, {"$set": {"bot": {
            "service_url": svc, "conversation_id": conv["id"], "bot_id": (activity.get("recipient") or {}).get("id"),
            "at": now()}}})


# ---------- deciding ----------

async def _decide(user: dict, value: dict) -> tuple[dict, str | None]:
    """Run an Approve or Reject pressed on a card. Returns (card, error). Never decides what the person may not."""
    aid = value.get("approval_id")
    # P27 (SEC3-10): the id comes from the card's data, so it must be a plain string, never a query object
    doc = await db.approvals.find_one({"_id": aid}) if isinstance(aid, str) else None
    if not doc:
        return cards.text_card("That approval no longer exists."), "missing"
    if doc["status"] != "pending":
        return cards.text_card(f"Already {doc['status']}: {doc['title']}"), "settled"
    if not approvals.can_decide(doc, user):
        return cards.text_card("You can't decide this one: it is waiting for someone else, or it is your own request."), "not_allowed"
    approve = value.get("verb") == "approve"
    comment = (value.get("comment") or "").strip() or None
    if not approve and not comment:
        return cards.approval_card(doc), "reason_needed"
    try:
        done = await approvals.decide(doc["_id"], user, approve, comment)
    except HTTPException as e:
        return cards.text_card(str(e.detail)), "refused"
    await audit.log(user, "m365.teams_decision", "approval", doc["_id"], meta={"approve": approve})
    return cards.decided_card(done, user.get("name") or "you", approve, comment), None


async def handle(activity: dict) -> list[dict]:
    """One inbound activity -> the replies to send. Pure of transport so tests and the endpoint share it."""
    kind = activity.get("type")
    user, link = await _linked_user(activity)
    if kind == "conversationUpdate" and not user:
        return [bot.card_activity(cards.text_card("Welcome to JB Elite One. Sign in with Microsoft once (Account > Settings > "
                                                   "Linked Microsoft account) and I can send you approvals here."))]
    if kind not in ("message", "invoke"):
        return []
    if not user:
        return [bot.card_activity(cards.text_card("I don't know who you are yet. Open JB Elite One, go to Account > Settings and "
                                                   "link your Microsoft account, then message me again."))]
    await _remember_conversation(user, activity)
    value = activity.get("value") if isinstance(activity.get("value"), dict) else None
    if kind == "invoke" and (activity.get("name") or "") == "adaptiveCard/action":
        value = ((activity.get("value") or {}).get("action") or {}).get("data") or value
    if value and value.get("verb") in ("approve", "reject"):
        card, _err = await _decide(user, value)
        return [bot.card_activity(card)]
    text = (activity.get("text") or "").strip().lower()
    if text.startswith("approv") or text == "pending":
        out = []
        async for a in db.approvals.find({"status": "pending"}).sort("created_at", 1):
            if approvals.can_decide(a, user):
                out.append(bot.card_activity(cards.approval_card(a)))
            if len(out) == 5:
                break
        return out or [bot.card_activity(cards.text_card("Nothing is waiting on you."))]
    if text.startswith("brief") or text.startswith("morning"):
        return [bot.card_activity(cards.brief_card(await _brief(user)))]
    return [bot.card_activity(cards.text_card("I can show what is waiting on you (type: approvals) or your morning brief "
                                               "(type: brief). Approve or reject straight from a card."))]


@router.post("/bot/messages")
async def bot_messages(request: Request):
    """Bot Framework's messaging endpoint. Public, but every call must carry Microsoft's signed token (graph mode)."""
    try:
        activity = await request.json()
    except Exception:
        raise HTTPException(400, "Not an activity")
    if not isinstance(activity, dict):
        raise HTTPException(400, "Not an activity")
    ip_key = f"bot:{client_ip(request)}"
    if ratelimit.blocked(ip_key):  # P27 (SEC3-10): no audit row or outbound fetch for a caller that keeps failing
        raise HTTPException(429, "Too many requests")
    try:
        await bot.verify_inbound(request.headers.get("authorization"), activity.get("serviceUrl"))
    except bot.BotAuthError as e:
        ratelimit.fail(ip_key)
        await audit.log(None, "m365.bot_rejected", "teams_bot", None, meta={"why": str(e)})
        raise HTTPException(401, "Not accepted")
    replies = await handle(activity)
    user, link = await _linked_user(activity)
    conv = (link or {}).get("bot")
    if conv and m365.mode() != "mock":
        for r in replies:  # graph: replies go back through the connector
            try:
                await bot.send(conv, r, user_id=(user or {}).get("_id"))
            except Exception:
                log.warning("reply to Teams failed")
        return JSONResponse({}, status_code=200)
    if user:
        for r in replies:
            await bot.send(conv or {"conversation_id": (activity.get("conversation") or {}).get("id")}, r, user_id=user["_id"])
    return {"replies": replies}


# ---------- outbound ----------

async def _conversation(user_id: str) -> dict | None:
    link = await db.m365_links.find_one({"_id": user_id}, {"bot": 1})
    return (link or {}).get("bot")


async def _sent_once(key: str) -> bool:
    """True the first time `key` is seen (so a card is sent once), else False."""
    try:
        await db.m365_teams_sent.insert_one({"_id": key, "at": now()})
        return True
    except Exception:
        return False


async def push_approvals() -> dict:
    """Cards to the people who can decide each pending approval's current step (once per person per step)."""
    sent = 0
    since = now() - timedelta(days=3)
    async for a in db.approvals.find({"status": "pending", "created_at": {"$gte": since}}):
        role = a["steps"][a["current"]]["role"]
        async for u in db.users.find({"role_ids": role, "active": True, "kind": {"$ne": "customer"}}):
            conv = await _conversation(u["_id"])
            if not conv or not approvals.can_decide(a, u):
                continue
            if not await _sent_once(f"apr:{a['_id']}:{a['current']}:{u['_id']}"):
                continue
            try:
                await bot.send(conv, bot.card_activity(cards.approval_card(a)), user_id=u["_id"])
                sent += 1
            except Exception as e:
                await db.m365_teams_sent.delete_one({"_id": f"apr:{a['_id']}:{a['current']}:{u['_id']}"})
                log.warning("approval card not sent: %s", e)
    return {"approval_cards": sent}


async def push_alerts() -> dict:
    """New notifications -> the person's own chat (tiers from the rule) and the module's channel (rule). Off by default."""
    cfg = await rules.get("teams_notifications", {}) or {}
    cur = await db.m365_cursors.find_one({"_id": "teams_alerts"})
    t = now()
    if not cur:  # first run: start from now, never replay history
        await db.m365_cursors.insert_one({"_id": "teams_alerts", "at": t})
        return {"started": True}
    if not cfg.get("enabled"):
        await db.m365_cursors.update_one({"_id": "teams_alerts"}, {"$set": {"at": t}})
        return {"skipped": True}
    chat = chan = 0
    async for n in db.notifications.find({"created_at": {"$gt": cur["at"], "$lte": t}}).sort("created_at", 1).limit(500):
        if n.get("entity") == "approval":  # approvals have their own cards
            continue
        card = cards.alert_card(n["title"], n.get("body") or "", n.get("link"), n.get("tier", "standard"))
        if n.get("tier") in (cfg.get("chat_alert_tiers") or []):
            conv = await _conversation(n["user_id"])
            link = await links.for_user(n["user_id"]) if conv else None
            if conv and link and await _sent_once(f"ntf:{n['_id']}"):
                try:
                    await bot.send(conv, bot.card_activity(card), user_id=n["user_id"])
                    chat += 1
                except Exception as e:
                    log.warning("alert not sent: %s", e)
        mod = None if n.get("entity") in PERSONAL_ENTITIES else ENTITY_MODULE.get(n.get("entity") or "")
        ch = (cfg.get("channels") or {}).get(mod or "", {})
        hook = get_setting(f"TEAMS_CHANNEL_{mod.upper()}_WEBHOOK") if mod else None
        if mod and ch.get("enabled") and hook and n.get("tier") in (ch.get("tiers") or []):
            if await _sent_once(f"chan:{mod}:{n.get('entity')}:{n.get('entity_id') or n['_id']}:{n['title'][:40]}"):
                try:
                    await bot.post_channel(hook, card, key=mod)
                    chan += 1
                except Exception as e:
                    log.warning("channel post failed: %s", e)
    await db.m365_cursors.update_one({"_id": "teams_alerts"}, {"$set": {"at": t}})
    return {"chat": chat, "channel": chan}


async def _brief(user: dict) -> dict:
    from app.modules.activity import brief
    from app.modules.activity.router import home
    cfg = await rules.get("activity_feed", {}) or {}
    return await brief.get_or_build(user, await home(user), int(cfg.get("stale_deal_days") or 14))


async def send_brief(user: dict, *, force: bool = False) -> bool:
    conv = await _conversation(user["_id"])
    if not conv:
        return False
    if not force and not await _sent_once(f"brief:{user['_id']}:{local_today().isoformat()}"):
        return False
    await bot.send(conv, bot.card_activity(cards.brief_card(await _brief(user))), user_id=user["_id"])
    return True


async def morning_briefs() -> dict:
    n = 0
    async for link in db.m365_links.find({"teams_brief": True, "bot.conversation_id": {"$exists": True}}):
        user = await db.users.find_one({"_id": link["_id"], "active": True})
        try:
            if user and await send_brief(user):
                n += 1
        except Exception as e:
            log.warning("brief not sent: %s", e)
    return {"briefs": n}


async def _outbound():
    return {**await push_approvals(), **await push_alerts()}


jobs.register("m365_teams_outbound", _outbound, description="Teams: approval cards and alerts to linked people and channels",
              ttl=55, minute="*")
jobs.register("m365_teams_brief", morning_briefs, description="Teams: morning brief to opted-in people", ttl=300, hour=7, minute=30)


# ---------- routes for the signed-in person ----------

@router.get("/status")
async def status(user: dict = Depends(current_user)):
    link = await links.for_user(user["_id"])
    return {"linked": bool(link), "chat_ready": bool((link or {}).get("bot")), "bot_id_set": bool(teams_app.bot_id()),
            "mode": m365.mode()}


@router.post("/brief-now")
async def brief_now(user: dict = Depends(current_user)):
    if not await send_brief(user, force=True):
        raise HTTPException(409, "Message the JB Elite One bot in Teams once (type: hi) so it knows your chat, then try again.")
    return {"sent": True}


@router.get("/mock/cards")
async def mock_cards(user: dict = Depends(current_user)):
    """Mock mode: the cards the bot 'sent' to this person's Teams (demos and tests)."""
    if m365.mode() != "mock":
        raise HTTPException(404, "Not found")
    rows = [r async for r in db.mock_teams_cards.find({"user_id": user["_id"]}).sort("at", -1).limit(50)]
    return {"items": [{"id": r["_id"], "at": r["at"], "card": (r["activity"].get("attachments") or [{}])[0].get("content"),
                       "text": r["activity"].get("text")} for r in rows]}
