"""Bloom Connect <-> JB Elite One (P26B). JB Elite is the source of truth for customers, deals and tasks; Connect is
the messaging layer. Two directions:

Connect to JB (webhook): a signed delivery (`X-Webhook-Signature: v1=hex` over `<X-Webhook-Timestamp>.<raw body>`,
fresh within 5 minutes, deduped on `X-Webhook-Delivery`) becomes a marketing lead, an inbox message, a customer Story,
a task, a notification or a credit-meter row. The payload has no `data` wrapper and no timestamp: blocks sit at the top
level (`contact`, `agent`, `user`, `message`, `appointment`).

JB to Connect: customer contacts are pushed (found by phone or email first, so nothing is duplicated), staff reply from
the customer's Chats tab, visit minutes are logged as Connect notes, and a deal's stage is mirrored. Every outbound hook
is best effort: it logs and returns, it never fails the JB write that triggered it."""

import hashlib
import json
import logging
import re
from datetime import timedelta

from pymongo.errors import DuplicateKeyError

from app.core import audit, events
from app.core.rbac import can
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.settings_store import get_setting
from app.integrations import bloom_connect
from app.integrations.bloom_connect.base import EVENT_CODES, ConnectError
from app.modules.activity import service as activity
from app.modules.marketing import credits, sync as mkt

log = logging.getLogger(__name__)

DEV_SECRET = "whsec_jb_dev_connect_secret"  # accepted only on demo (DEMO_LOGIN, not hosted) servers in mock mode
CONNECT_USER = {"_id": "connect-sync", "name": "Bloom Connect", "kind": "integration", "role_ids": [], "company_ids": ["*"]}
WEBHOOK_NAME = "JB Elite One"
SUBSCRIBE = ["Contact Created", "New Message", "Human Alerted", "Appointment Booked", "Task Created", "Task Completed",
             "Credits Spent", "Credits Recharged", "Low Credit Balance", "Daily Summary Created"]


def signing_secret() -> str | None:
    saved = get_setting("BLOOM_CONNECT_WEBHOOK_SECRET")
    if saved:
        return saved
    from app.core.startup_checks import dev_webhook_secrets_allowed
    return DEV_SECRET if bloom_connect.mode() == "mock" and dev_webhook_secrets_allowed() else None


def _digits(v):
    return re.sub(r"\D", "", v or "")


# ---------------- Connect to JB ----------------

async def _owner(cust: dict | None, company_id: str) -> dict | None:
    return await mkt.owner_for(company_id, (cust or {}).get("account_owner_email"))


def _lead_data(contact: dict, **extra) -> dict:
    name = " ".join(p for p in (contact.get("first_name"), contact.get("last_name")) if p).strip()
    return {"source": "bloomconnect", "lead_id": contact.get("id") or "unknown", "name": name or contact.get("email") or contact.get("phone_number"),
            "email": contact.get("email"), "phone": contact.get("phone_number"), "channel": extra.pop("channel", "whatsapp"), **extra}


async def _story(cust: dict, title: str, body: str, key: str, contact_id: str | None = None):
    # P27 (SEC3-12): a customer's private chat text must not reach everyone who can open Sales: team visibility (the
    # module's approvers), and only the start of the text; the whole chat sits on the customer's Chats tab
    await activity.post("story", user=CONNECT_USER, module="sales", company_id=cust["company_id"], title=title, body=body[:200],
                        visibility="team",
                        customer={"code": cust["code"], "name": cust["name"]},
                        refs=[{"type": "connect_chat", "id": contact_id or "", "label": "Open in Connect",
                               "link": f"/sales/customers/{cust['code']}?tab=chats"}],
                        tags=[activity.activity_tag("BloomConnect", auto=True)], key=key)


async def _jb_task(title: str, cust: dict | None, contact: dict, *, key: str, priority="high", due_hours=4, note=None, extra=None):
    """One JB task per Connect event (`connect_key` makes a repeat delivery a no-op)."""
    if await db.tasks.find_one({"connect_key": key}, {"_id": 1}):
        return None
    company_id = (cust or {}).get("company_id") or mkt.company_for(None)
    owner = await _owner(cust, company_id)
    t = now()
    doc = {"_id": new_id("tsk"), "title": title[:160], "note": note, "kind": "connect", "connect_key": key,
           "customer_code": (cust or {}).get("code"), "department": "sales", "assigned_to": owner, "priority": priority,
           "status": "open", "start_at": None, "due_at": t + timedelta(hours=due_hours), "company_id": company_id,
           "created_by": {"type": "integration", "id": CONNECT_USER["_id"], "name": CONNECT_USER["name"]}, "created_at": t,
           "updated_at": t, "started_at": None, "hold_seconds": 0, "requirements": [], "needs_photo": False, "files": [],
           "history": [], **(extra or {})}
    try:
        await db.tasks.insert_one(doc)
    except DuplicateKeyError:
        return None
    await audit.log(CONNECT_USER, "connect.task_created", "task", doc["_id"], company_id=company_id, actor_type="integration")
    if owner:
        await notify(title=title[:120], body=(note or "")[:300], tier="standard", user_ids=[owner["id"]], link="/comms/tasks",
                     entity="task", entity_id=doc["_id"])
    return doc


async def _on_contact_created(p: dict, delivery: str) -> dict:
    c = p.get("contact") or {}
    res = await mkt.sync_lead(_lead_data(c), f"connect:{delivery}")
    cust = None
    if res.get("matched"):
        cust = await db.customers.find_one({"code": res["matched"]})
        await _link_by_identity(c, cust["code"])
    return {**res}


async def _link_by_identity(c: dict, code: str):
    """Remember Connect's contact id on the JB contact that has the same email or phone (no data is overwritten)."""
    cid = c.get("id")
    if not isinstance(cid, (str, int)) or isinstance(cid, bool) or not cid:  # P27 (SEC3-10): never an operator object
        return
    email = (c.get("email") or "").lower()
    q = {"customer_code": code, "connect_contact_id": {"$exists": False}}
    if email:
        await db.contacts.update_many({**q, "email": email}, {"$set": {"connect_contact_id": cid}})
    digits = _digits(c.get("phone_number"))
    if len(digits) >= 7:
        async for con in db.contacts.find({**q, "phone": {"$ne": None}}, {"phone": 1}):
            if _digits(con.get("phone")) == digits:
                await db.contacts.update_one({"_id": con["_id"]}, {"$set": {"connect_contact_id": cid}})
                break


def _announce(cust: dict, contact_id) -> None:
    """FLOW3-7: tell open customer pages (their Chats tab) that a message arrived. Ids only; the tab refetches through the
    normal API, and only people who can open Sales hear it."""
    async def sales_viewer(u: dict) -> bool:
        return await can(u, "sales", "view") and ("*" in (u.get("company_ids") or []) or cust["company_id"] in (u.get("company_ids") or []))
    events.publish("connect_message", {"customer_code": cust["code"], "contact_id": contact_id}, check=sales_viewer)


async def _on_new_message(p: dict, delivery: str) -> dict:
    c, m = p.get("contact") or {}, p.get("message") or {}
    if m.get("direction") != "inbound":
        return {"ignored": "outbound message"}  # our own sends are already in JB; only the customer's words create work
    d = _lead_data(c, channel=m.get("channel") or "whatsapp") | {"reply_id": m.get("id") or delivery, "text": m.get("body") or ""}
    res = await mkt.sync_reply(d, f"connect:{delivery}")
    if res.get("matched"):
        cust = await db.customers.find_one({"code": res["matched"]})
        await _link_by_identity(c, cust["code"])
        await _story(cust, f"{d['name']} wrote on {d['channel'].replace('_', ' ').title()}", d["text"], f"connect_msg:{m.get('id') or delivery}", c.get("id"))
        _announce(cust, c.get("id"))
    return res


async def _on_human_alerted(p: dict, delivery: str) -> dict:
    c = p.get("contact") or {}
    cust, by, _ = await mkt.match(c.get("email"), c.get("phone_number"))
    name = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or c.get("phone_number") or "a contact"
    reason = c.get("human_alert_reason") or "The AI asked for a person to take over."
    task = await _jb_task(f"Reply to {name} on Bloom Connect", cust, c, key=f"alert:{c.get('id')}:{delivery}", note=reason,
                          priority="high", due_hours=2)
    if cust:
        await _story(cust, f"{name} needs a person", reason, f"connect_alert:{delivery}", c.get("id"))
    return {"task_id": task["_id"] if task else None, "matched": cust["code"] if cust else None}


async def _on_task_created(p: dict, delivery: str) -> dict:
    t, c = p.get("message") or {}, p.get("contact") or {}
    if t.get("source") == "api":
        return {"ignored": "created by JB Elite"}
    cust, _, _ = await mkt.match(c.get("email"), c.get("phone_number"))
    task = await _jb_task(t.get("title") or "Connect task", cust, c, key=f"task:{t.get('id')}", note=t.get("description"),
                          priority={"high": "high", "low": "low"}.get(t.get("priority"), "normal"), due_hours=24,
                          extra={"connect_task_id": t.get("id")})
    return {"task_id": task["_id"] if task else None, "duplicate": task is None}


async def _on_task_completed(p: dict, delivery: str) -> dict:
    t = p.get("message") or {}
    if not isinstance(t.get("id"), (str, int)) or isinstance(t.get("id"), bool) or not t.get("id"):
        return {"ignored": "no task id"}
    res = await db.tasks.update_one({"connect_task_id": t["id"], "status": {"$in": ["open", "in_progress", "on_hold"]}},
                                    {"$set": {"status": "done", "done_at": now(), "done_by": {"type": "integration", "id": CONNECT_USER["_id"],
                                                                                           "name": CONNECT_USER["name"]}, "updated_at": now()},
                                     "$push": {"history": {"at": now(), "status": "done", "remarks": "Completed in Bloom Connect",
                                                           "by": {"id": CONNECT_USER["_id"], "name": CONNECT_USER["name"]}}}})
    return {"completed": bool(res.modified_count)}


async def _on_booked(p: dict, delivery: str) -> dict:
    c, a = p.get("contact") or {}, p.get("appointment") or {}
    cust, _, _ = await mkt.match(c.get("email"), c.get("phone_number"))
    name = " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x) or "A contact"
    when = (a.get("start_time") or "")[:16].replace("T", " ")
    title = f"{name} booked {a.get('description') or 'an appointment'}" + (f" for {when} UTC" if when else "")
    if cust:
        await _story(cust, title, a.get("summary") or a.get("description") or "", f"connect_booked:{a.get('appointment_id') or delivery}", c.get("id"))
    owner = await _owner(cust, (cust or {}).get("company_id") or mkt.company_for(None))
    if owner:
        await notify(title=title[:120], body="Booked through Bloom Connect.", tier="standard", user_ids=[owner["id"]],
                     link=f"/sales/customers/{cust['code']}" if cust else "/marketing/inbound", entity="connect_appointment",
                     entity_id=str(a.get("appointment_id") or delivery))
    return {"matched": cust["code"] if cust else None, "notified": bool(owner)}


def _credits_of(p: dict) -> int:
    for src in (p, p.get("message") or {}, p.get("data") or {}):
        for k in ("credits", "amount", "credits_spent", "credits_recharged"):
            v = src.get(k)
            if isinstance(v, (int, float)) and v > 0:
                return int(round(v))
    return 0


async def _on_credits(p: dict, delivery: str, kind: str) -> dict:
    n = _credits_of(p)
    if not n:
        return {"ignored": "no credit amount in the payload"}
    return await credits.record(kind, n, product="bloomconnect", event_id=f"connect:{delivery}")


async def _on_low_balance(p: dict, delivery: str) -> dict:
    bal, thr = p.get("balance"), p.get("threshold")
    await notify(title="Bloom Connect credits are low", body=f"Balance {bal} is below the alert level of {thr}. Reload before the AI pauses.",
                 tier="urgent", roles=await credits.lead_roles(), link="/marketing/credits", entity="connect_credits",
                 entity_id=now().strftime("%Y-%m-%d"))
    return {"notified": True}


async def _on_daily_summary(p: dict, delivery: str) -> dict:
    text = ((p.get("message") or {}).get("body") or (p.get("summary") if isinstance(p.get("summary"), str) else None) or "Your daily summary is ready in Bloom Connect.")
    await notify(title="Bloom Connect daily summary", body=str(text)[:400], tier="standard", roles=await credits.lead_roles(),
                 link="/sales/connect", entity="connect_summary", entity_id=now().strftime("%Y-%m-%d"))
    return {"notified": True}


HANDLERS = {
    "contactCreated": _on_contact_created, "new_message": _on_new_message, "humanAlerted": _on_human_alerted,
    "taskCreated": _on_task_created, "taskCompleted": _on_task_completed, "booked": _on_booked,
    "creditsSpent": lambda p, d: _on_credits(p, d, "used"), "creditsRecharged": lambda p, d: _on_credits(p, d, "reload"),
    "lowCreditBalance": _on_low_balance, "Low Credit Balance": _on_low_balance, "dailySummaryCreated": _on_daily_summary,
}


async def process(body: bytes, headers) -> dict:
    """Verify, dedupe and apply one delivery. Raises ValueError("reason") for a rejected one (the router maps it)."""
    secret = signing_secret()
    why = bloom_connect.verify_signature(body, headers.get("X-Webhook-Signature"), headers.get("X-Webhook-Timestamp"), secret)
    if why:
        await audit.log(None, "connect.webhook_rejected", "connect_event", None, meta={"reason": why})
        raise PermissionError(why)
    try:
        p = json.loads(body)
        if not isinstance(p, dict):
            raise ValueError
    except ValueError:
        raise ValueError("Body must be a JSON object")
    code = p.get("event") or headers.get("X-Webhook-Event") or ""
    # P27 (SEC3-7): the delivery id header is not signed, so dedupe on the signed content (timestamp + body) as well: a
    # captured delivery replayed with a fresh id (or none) is the same delivery
    sig_key = hashlib.sha256(f"{headers.get('X-Webhook-Timestamp')}.".encode() + body).hexdigest()
    delivery = headers.get("X-Webhook-Delivery") or f"sig-{sig_key[:24]}"
    row = {"_id": new_id("cev"), "delivery_id": delivery, "sig_key": sig_key, "event": code, "label": EVENT_CODES.get(code), "received_at": now(),
           "status": "received"}
    try:
        await db.connect_events.insert_one(row)
    except DuplicateKeyError:
        return {"delivery_id": delivery, "duplicate": True}
    handler = HANDLERS.get(code)
    if not handler:
        await db.connect_events.update_one({"_id": row["_id"]}, {"$set": {"status": "ignored"}})
        return {"delivery_id": delivery, "duplicate": False, "ignored": f"event {code} is not used"}
    try:
        result = await handler(p, delivery)
    except Exception:
        log.exception("connect event %s failed", delivery)
        await db.connect_events.delete_one({"_id": row["_id"]})  # Connect's retry (5xx) runs it again
        raise RuntimeError("Event could not be applied; retry later")
    await db.connect_events.update_one({"_id": row["_id"]}, {"$set": {"status": "processed", "result": result}})
    return {"delivery_id": delivery, "duplicate": False, **(result or {})}


# ---------------- JB to Connect ----------------

async def link_contact(jb_contact: dict, *, create: bool = True) -> str | None:
    """The Connect contact id for a JB contact: stored, else found by phone/email, else created (when `create`)."""
    if jb_contact.get("connect_contact_id"):
        return jb_contact["connect_contact_id"]
    cl = bloom_connect.client()
    phone, email = jb_contact.get("phone"), jb_contact.get("email")
    found = await cl.find_contact(phone=phone) if phone else None
    if not found and email:
        found = await cl.find_contact(email=email)
    cid = found["id"] if found else None
    if not cid and create and (phone or email):
        first, _, last = (jb_contact.get("name") or "").partition(" ")
        cid = (await cl.create_contact(phone=phone, first_name=first, last_name=last, email=email,
                                       custom={"jb_customer_code": jb_contact.get("customer_code")}))["contact_id"]
    if cid:
        await db.contacts.update_one({"_id": jb_contact["_id"]}, {"$set": {"connect_contact_id": cid}})
    return cid


async def push_customer(code: str, user: dict) -> dict:
    cust = await db.customers.find_one({"code": code}, {"company_id": 1})
    pushed, skipped = [], []
    async for con in db.contacts.find({"customer_code": code, "active": {"$ne": False}}):
        if not (con.get("phone") or con.get("email")):
            skipped.append({"id": con["_id"], "reason": "no phone or email"})
            continue
        had = bool(con.get("connect_contact_id"))
        cid = await link_contact(con)
        (pushed if cid else skipped).append({"id": con["_id"], "connect_contact_id": cid, "already_linked": had} if cid else {"id": con["_id"], "reason": "not found"})
    await audit.log(user, "connect.contacts_pushed", "customer", code, meta={"pushed": len(pushed), "skipped": len(skipped)},
                    company_id=(cust or {}).get("company_id"))
    return {"pushed": pushed, "skipped": skipped}


async def _safe(label: str, coro):
    try:
        return await coro
    except ConnectError as e:
        log.warning("bloom connect %s: %s", label, e)
    except Exception:
        log.exception("bloom connect %s failed", label)
    return None


async def _visit_contact(v: dict) -> dict | None:
    q = {"customer_code": v["customer_code"], "connect_contact_id": {"$exists": True}}
    if v.get("contact_id"):
        con = await db.contacts.find_one({"_id": v["contact_id"], **q})
        if con:
            return con
    return await db.contacts.find_one(q, sort=[("is_primary", -1)])


async def log_visit_note(visit: dict, minutes: dict, user: dict):
    """After minutes are confirmed: a Connect note on the customer's linked contact (never sent to them)."""
    async def go():
        con = await _visit_contact(visit)
        if not con:
            return
        lines = [f"Visit {visit.get('number') or ''} by {user.get('name')}: {minutes.get('summary') or ''}".strip()]
        if minutes.get("decisions"):
            lines.append("Decisions: " + "; ".join(minutes["decisions"]))
        actions = [a["text"] for a in minutes.get("action_items") or []]
        if actions:
            lines.append("Next: " + "; ".join(actions))
        await bloom_connect.client().add_note(con["connect_contact_id"], "\n".join(lines)[:4000], author=f"{user.get('name')} (JB Elite)",
                                              external_id=f"visit:{visit['_id']}")
        await audit.log(user, "connect.note_logged", "visit", visit["_id"], company_id=visit.get("company_id"))
    await _safe("visit note", go())


def _stage_id(stages: list[dict], jb_stage: str, label: str) -> str | None:
    """JB stage to Connect stage: same name, else won/lost outcome, else the same position."""
    ordered = sorted(stages, key=lambda s: s.get("position", 0))
    for s in ordered:
        if s["name"].strip().lower() == label.strip().lower():
            return s["id"]
    for s in ordered:
        if s.get("outcome") == jb_stage:
            return s["id"]
    order = ["lead", "rfq", "quoted", "won", "lost"]
    open_stages = [s for s in ordered if not s.get("outcome")]
    if jb_stage in ("won", "lost"):
        return None
    i = order.index(jb_stage) if jb_stage in order else 0
    return open_stages[min(i, len(open_stages) - 1)]["id"] if open_stages else None


_BG: set = set()


def schedule_mirror(oid: str) -> None:
    """FLOW3-16: run the deal mirror in the background, so a drag on the board never waits for up to three Connect calls."""
    import asyncio
    try:
        t = asyncio.get_running_loop().create_task(mirror_opportunity(oid))
    except RuntimeError:  # no running loop (a script): do nothing, the next change mirrors it
        return
    _BG.add(t)
    t.add_done_callback(_BG.discard)


async def _mirror_failed(oid: str, opp: dict | None, reason: str) -> None:
    """A failed mirror is visible: a mark on the deal (`connect_sync`) and a row in the Connect card's history."""
    await db.opportunities.update_one({"_id": oid}, {"$set": {"connect_sync": {"status": "failed", "error": reason[:200], "at": now()}}})
    await db.integration_checks.insert_one({"_id": new_id("chk"), "key": "bloom_connect_api", "at": now(), "mode": bloom_connect.mode(),
                                            "ok": False, "detail": f"Deal mirror failed for {(opp or {}).get('number') or oid}: {reason}"[:400],
                                            "latency_ms": 0, "by": "deal mirror", "skipped": True})  # skipped: history only, never an alert


async def mirror_opportunity(oid: str):
    """JB is the source of truth: create or move the deal in Connect to match the opportunity's stage. Does nothing
    until the customer has a linked Connect contact."""
    async def go():
        from app.modules.sales.pipeline import STAGES
        opp = await db.opportunities.find_one({"_id": oid})
        if not opp:
            return
        con = await db.contacts.find_one({"customer_code": opp.get("customer_code"), "connect_contact_id": {"$exists": True}},
                                         sort=[("is_primary", -1)])
        if not con:
            return
        cl = bloom_connect.client()
        stages = ((await cl.list_pipelines()) or [{"stages": []}])[0]["stages"]
        stage = _stage_id(stages, opp["stage"], dict(STAGES).get(opp["stage"], opp["stage"]))
        if not stage:
            return
        value = (opp.get("value_minor") or 0) / 100
        if opp.get("connect_deal_id"):
            await cl.update_deal(opp["connect_deal_id"], {"title": opp["title"], "value": value})
            if opp.get("connect_stage") != stage:
                await cl.move_deal(opp["connect_deal_id"], stage)
        else:
            did = (await cl.create_deal(title=opp["title"], stage=stage, value=value, contact_id=con["connect_contact_id"]))["deal_id"]
            await db.opportunities.update_one({"_id": oid}, {"$set": {"connect_deal_id": did}})
        await db.opportunities.update_one({"_id": oid}, {"$set": {"connect_stage": stage, "connect_sync": {"status": "ok", "at": now()}}})
        await audit.log(CONNECT_USER, "connect.deal_mirrored", "opportunity", oid, meta={"stage": stage}, actor_type="integration",
                        company_id=opp.get("company_id"))
    try:
        await go()
    except ConnectError as e:
        log.warning("bloom connect deal mirror: %s", e)
        await _mirror_failed(oid, await db.opportunities.find_one({"_id": oid}, {"number": 1}), str(e))
    except Exception as e:  # noqa: BLE001 - the board never depends on Connect
        log.exception("bloom connect deal mirror failed")
        await _mirror_failed(oid, await db.opportunities.find_one({"_id": oid}, {"number": 1}), f"{type(e).__name__}: {e}")
