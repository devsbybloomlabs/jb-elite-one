"""MKT-04 CRM sync: Bloom webhook events into the customer database, pipeline and inbox.

Every event is signed (HMAC-SHA256 of the raw body), must be fresh (5 minutes) and is stored once by `event_id`.
Leads and replies are matched to a customer by exact contact email, then by email domain (customer
`portal_domains` or a contact on the same domain; free-mail domains never match), then by phone. Matched: an
activity on the customer and, if it has no open opportunity, a lead-stage one owned by the account owner.
Unmatched: a `marketing_leads` row waits in the queue for a person to convert or discard.
BloomConnect replies (WhatsApp and the like) also enter the comms inbox on the `bloomconnect` channel."""

import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app import rules
from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.integrations.bloom import client
from app.modules.marketing import credits

log = logging.getLogger(__name__)

SOURCES = {"bloomengage": "Bloom Engage", "bloomconnect": "Bloom Connect"}  # sources Bloom may sign webhooks for
SOURCE_LABELS = {**SOURCES, "website": "Website"}  # every lead source, incl. the public site form (WEB-05)
EVENT_TYPES = ("lead.created", "reply.received", "credits.used", "credits.reloaded")
MAX_AGE_S = 300
# Free-mail and ISP domains never identify a company (PLACEHOLDER list, extend as needed).
from app.core.email_domains import FREE_MAIL  # noqa: E402  shared with the portal
from app.modules.sales.pipeline import CLOSED_STAGES
COUNTRY_COMPANY = {"PH": "JBE-PH", "TH": "JBE-TH", "SG": "JBE-SG", "US": "JBE-US"}
DEFAULT_COMPANY = "JBE-PH"
# Acts for the sync in code that expects a user (audit actor type "integration"; sees every company).
BLOOM_USER = {"_id": "bloom-sync", "name": "Bloom sync", "kind": "integration", "role_ids": [], "company_ids": ["*"]}
EMAIL_RX = re.compile(r"^[^@\s]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")


def _digits(v: str | None) -> str:
    return re.sub(r"\D", "", v or "")


def domain_of(email: str | None) -> str | None:
    email = (email or "").strip().lower()
    if not EMAIL_RX.match(email):
        return None
    return email.split("@", 1)[1]


def company_for(country: str | None) -> str:
    return COUNTRY_COMPANY.get((country or "").upper(), DEFAULT_COMPANY)


async def match(email: str | None, phone: str | None) -> tuple[dict | None, str | None, dict | None]:
    """Return (customer, matched_by, contact). matched_by is email | domain | phone."""
    email = (email or "").strip().lower()
    if email:
        con = await db.contacts.find_one({"email": email})
        if con:
            cust = await db.customers.find_one({"code": con["customer_code"]})
            if cust:
                return cust, "email", con
        dom = domain_of(email)
        if dom and dom not in FREE_MAIL:
            cust = await db.customers.find_one({"portal_domains": dom})
            if cust:
                return cust, "domain", None
            con = await db.contacts.find_one({"email": {"$regex": f"@{re.escape(dom)}$", "$options": "i"}})
            if con:
                cust = await db.customers.find_one({"code": con["customer_code"]})
                if cust:
                    return cust, "domain", None
    digits = _digits(phone)
    if len(digits) >= 7:
        async for con in db.contacts.find({"phone": {"$exists": True, "$ne": None}}, {"phone": 1, "customer_code": 1}):
            if _digits(con.get("phone")) == digits:
                cust = await db.customers.find_one({"code": con["customer_code"]})
                if cust:
                    return cust, "phone", con
    return None, None, None


async def owner_for(company_id: str, account_owner_email: str | None = None) -> dict | None:
    """Account owner if the customer has one, else the first active user of the `bloom_sync` default role there."""
    if account_owner_email:
        u = await db.users.find_one({"email": account_owner_email, "active": True}, {"name": 1})
        if u:
            return {"id": u["_id"], "name": u.get("name")}
    role = (await rules.get("bloom_sync", {}) or {}).get("default_owner_role", "sales_manager")
    u = await db.users.find_one({"role_ids": role, "active": True, "kind": {"$ne": "customer"},
                                 "company_ids": {"$in": [company_id, "*"]}}, {"name": 1}, sort=[("_id", 1)])
    return {"id": u["_id"], "name": u.get("name")} if u else None


async def _opportunity_title(source: str, name: str) -> str:
    tpl = (await rules.get("bloom_sync", {}) or {}).get("opportunity_title") or "{source} lead: {name}"
    try:
        return tpl.format(source=SOURCE_LABELS.get(source, source), name=name)
    except (KeyError, IndexError, ValueError):
        return f"{SOURCE_LABELS.get(source, source)} lead: {name}"


async def open_opportunity(cust: dict, source: str, name: str) -> dict | None:
    """MKT-04: a lead-stage opportunity for a matched customer that has no open one."""
    from app.modules.sales import pipeline  # late import keeps router import order simple
    sync_rule = await rules.get("bloom_sync", {}) or {}
    if not sync_rule.get("create_opportunity", True):
        return None
    if await db.opportunities.find_one({"customer_code": cust["code"], "stage": {"$nin": list(CLOSED_STAGES)}}, {"_id": 1}):
        return None
    if not await _claim_opportunity(cust["code"]):  # another event for this customer is opening one right now
        return None
    owner = await owner_for(cust["company_id"], cust.get("account_owner_email"))
    try:
        opp = await pipeline.new_opportunity(BLOOM_USER, cust, title=await _opportunity_title(source, name),
                                             currency=cust.get("currency") or "PHP", source=source, owner=owner,
                                             extra={"marketing": True})
    except Exception:
        await db.marketing_opp_claims.delete_one({"_id": cust["code"], "opportunity_id": None})
        raise
    await db.marketing_opp_claims.update_one({"_id": cust["code"]}, {"$set": {"opportunity_id": opp.get("id") or opp.get("_id")}})
    return opp


async def _claim_opportunity(code: str) -> bool:
    """One marketing opportunity per customer at a time, even when two lead events arrive together (insert of a claim
    row keyed by customer code). A claim whose opportunity is closed or gone is released and taken again."""
    for _ in range(2):
        try:
            await db.marketing_opp_claims.insert_one({"_id": code, "opportunity_id": None, "at": now()})
            return True
        except DuplicateKeyError:
            old = await db.marketing_opp_claims.find_one({"_id": code})
            if not old:
                continue
            oid = old.get("opportunity_id")
            if not oid:
                stale = old.get("at") and now() - old["at"] > timedelta(minutes=5)  # a crashed claim
                if not stale:
                    return False
            elif await db.opportunities.find_one({"_id": oid, "stage": {"$nin": list(CLOSED_STAGES)}}, {"_id": 1}):
                return False
            await db.marketing_opp_claims.delete_one({"_id": code, "opportunity_id": oid})
    return False


async def _activity(cust: dict, kind: str, d: dict, event_id: str, matched_by: str, **extra) -> dict:
    doc = {"_id": new_id("mka"), "customer_code": cust["code"], "customer_name": cust["name"],
           "company_id": cust["company_id"], "kind": kind, "source": d["source"], "channel": d.get("channel"),
           "campaign_id": d.get("campaign_id"), "campaign_name": d.get("campaign_name"), "name": d.get("name"),
           "email": (d.get("email") or "").lower() or None, "phone": d.get("phone"),
           "text": d.get("message") or d.get("text"), "lead_id": d.get("lead_id"), "event_id": event_id,
           "matched_by": matched_by, "at": now(), **extra}
    await db.marketing_activities.insert_one(doc)
    await audit.log(BLOOM_USER, f"marketing.{kind}_synced", "customer", cust["code"], after=doc,
                    company_id=cust["company_id"])
    return doc


def _lead_doc(d: dict, event_id: str, status: str, cust: dict | None = None, matched_by: str | None = None) -> dict:
    company = cust["company_id"] if cust else company_for(d.get("country"))
    t = now()
    return {"_id": new_id("mkl"), "external_id": f"{d['source']}:{d['lead_id']}", "source": d["source"],
            "channel": d.get("channel"), "campaign_id": d.get("campaign_id"), "campaign_name": d.get("campaign_name"),
            "name": d.get("name") or d.get("email") or d.get("phone") or "Unknown",
            "email": (d.get("email") or "").lower() or None, "phone": d.get("phone"), "company": d.get("company"),
            "title": d.get("title"), "country": (d.get("country") or "").upper() or None, "message": d.get("message") or d.get("text"),
            "company_id": company, "status": status, "customer_code": cust["code"] if cust else None,
            "customer_name": cust["name"] if cust else None, "matched_by": matched_by, "event_ids": [event_id],
            "replies": [], "created_at": t, "updated_at": t}


async def _store_lead(doc: dict) -> tuple[dict, bool]:
    try:
        await db.marketing_leads.insert_one(doc)
        return doc, True
    except DuplicateKeyError:
        existing = await db.marketing_leads.find_one({"external_id": doc["external_id"]})
        await db.marketing_leads.update_one({"_id": existing["_id"]},
                                            {"$addToSet": {"event_ids": doc["event_ids"][0]}, "$set": {"updated_at": now()}})
        return existing, False


async def sync_lead(d: dict, event_id: str, *, auto_match: tuple[str, ...] = ("email", "domain", "phone")) -> dict:
    """`auto_match` limits which kinds of match attach the lead to a customer on their own. Unverified senders (the
    public website form) attach only on an exact contact email; a domain or phone match waits in the queue with the
    customer as a suggestion, so an outsider can't write onto a customer's timeline or open a deal for it."""
    cust, by, _con = await match(d.get("email"), d.get("phone"))
    if cust and by not in auto_match:
        lead, is_new = await _store_lead({**_lead_doc(d, event_id, "pending"), "suggested_customer_code": cust["code"],
                                          "suggested_customer_name": cust["name"], "suggested_by": by})
        if is_new:
            await audit.log(BLOOM_USER, "marketing.lead_queued", "marketing_lead", lead["_id"], after=lead,
                            company_id=lead["company_id"])
        return {"lead_id": lead["_id"], "queued": True, "duplicate_lead": not is_new}
    if cust:
        lead, is_new = await _store_lead(_lead_doc(d, event_id, "matched", cust, by))
        if not is_new:
            return {"lead_id": lead["_id"], "duplicate_lead": True}
        opp = await open_opportunity(cust, d["source"], lead["name"])
        act = await _activity(cust, "lead", d, event_id, by, opportunity_id=opp["_id"] if opp else None)
        await db.marketing_leads.update_one({"_id": lead["_id"]}, {"$set": {"activity_id": act["_id"],
                                                                            "opportunity_id": opp["_id"] if opp else None}})
        return {"lead_id": lead["_id"], "matched": cust["code"], "matched_by": by,
                "opportunity_id": opp["_id"] if opp else None, "activity_id": act["_id"]}
    lead, is_new = await _store_lead(_lead_doc(d, event_id, "pending"))
    if is_new:
        await audit.log(BLOOM_USER, "marketing.lead_queued", "marketing_lead", lead["_id"], after=lead,
                        company_id=lead["company_id"])
    return {"lead_id": lead["_id"], "queued": True, "duplicate_lead": not is_new}


async def sync_reply(d: dict, event_id: str) -> dict:
    from app.modules.comms import inbox  # late import: comms pulls in the AI stack
    res: dict = {}
    if d["source"] == "bloomconnect":  # MKT-02: WhatsApp and other BloomConnect messages land in the inbox
        msg = await inbox.receive({"message_id": d["reply_id"], "from_email": d.get("email") or d.get("phone") or "",
                                   "from_name": d.get("name"),
                                   "subject": f"Bloom Connect {d.get('channel') or 'message'}",
                                   "body": d.get("text") or ""}, channel="bloomconnect")
        res["message_id"] = msg.get("_id")
    cust, by, _con = await match(d.get("email"), d.get("phone"))
    if cust:
        act = await _activity(cust, "reply", d, event_id, by, message_id=res.get("message_id"))
        return {**res, "matched": cust["code"], "matched_by": by, "activity_id": act["_id"]}
    reply = {"at": now(), "text": d.get("text"), "channel": d.get("channel"), "event_id": event_id}
    if d.get("lead_id"):
        lead = await db.marketing_leads.find_one({"external_id": f"{d['source']}:{d['lead_id']}"})
        if lead:
            await db.marketing_leads.update_one({"_id": lead["_id"]}, {"$push": {"replies": reply},
                                                                       "$set": {"updated_at": now()}})
            return {**res, "lead_id": lead["_id"], "appended": True}
    lead, _ = await _store_lead({**_lead_doc({**d, "lead_id": d.get("lead_id") or d["reply_id"],
                                             "message": d.get("text")}, event_id, "pending"), "replies": [reply]})
    await audit.log(BLOOM_USER, "marketing.lead_queued", "marketing_lead", lead["_id"], after=lead,
                    company_id=lead["company_id"])
    return {**res, "lead_id": lead["_id"], "queued": True}


def _validate(evt: dict) -> str | None:
    if not isinstance(evt, dict):
        return "Body must be a JSON object"
    if not isinstance(evt.get("event_id"), str) or not evt["event_id"].strip():
        return "event_id is required"
    if evt.get("type") not in EVENT_TYPES:
        return f"type must be one of {EVENT_TYPES}"
    d = evt.get("data")
    if not isinstance(d, dict):
        return "data must be an object"
    if evt["type"] in ("lead.created", "reply.received"):
        if d.get("source") not in SOURCES:
            return f"data.source must be one of {tuple(SOURCES)}"
        key = "lead_id" if evt["type"] == "lead.created" else "reply_id"
        if not isinstance(d.get(key), str) or not d[key].strip():
            return f"data.{key} is required"
        if not (d.get("email") or d.get("phone")):
            return "data.email or data.phone is required"
    else:
        if not isinstance(d.get("credits"), int) or d["credits"] <= 0:
            return "data.credits must be a positive integer"
    return None


async def process(body: bytes, signature: str | None) -> dict:
    """Verify, dedupe and apply one webhook body. Raises HTTPException on anything rejected."""
    from app.core.startup_checks import DEV_BLOOM_SECRET, dev_webhook_secrets_allowed, weak_webhook_secret
    from app.integrations.bloom.base import secret
    if weak_webhook_secret(secret(), DEV_BLOOM_SECRET) and not dev_webhook_secrets_allowed():
        # PLT-08: the dev secret is public, so a non-demo host never trusts it
        await audit.log(None, "marketing.webhook_rejected", "bloom_event", None, meta={"reason": "dev_secret"})
        raise HTTPException(401, "Invalid signature")
    if not client().verify_signature(body, signature):
        await audit.log(None, "marketing.webhook_rejected", "bloom_event", None, meta={"reason": "signature"})
        raise HTTPException(401, "Invalid signature")
    try:
        evt = json.loads(body)
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    ts = evt.get("timestamp") if isinstance(evt, dict) else None
    if not isinstance(ts, (int, float)) or abs(time.time() - ts) > MAX_AGE_S:
        await audit.log(None, "marketing.webhook_rejected", "bloom_event", None, meta={"reason": "timestamp"})
        raise HTTPException(401, "Stale or missing timestamp")
    err = _validate(evt)
    if err:
        raise HTTPException(400, err)
    d = evt["data"]
    row = {"_id": new_id("bev"), "event_id": evt["event_id"], "type": evt["type"],
           "at": datetime.fromtimestamp(ts, timezone.utc), "received_at": now(), "source": d.get("source"),
           "campaign_id": d.get("campaign_id"), "status": "received"}
    try:
        await db.bloom_events.insert_one(row)
    except DuplicateKeyError:
        return {"event_id": evt["event_id"], "duplicate": True}
    try:
        if evt["type"] == "lead.created":
            result = await sync_lead(d, evt["event_id"])
        elif evt["type"] == "reply.received":
            result = await sync_reply(d, evt["event_id"])
        else:
            result = await credits.record("used" if evt["type"] == "credits.used" else "reload", d["credits"],
                                          product=d.get("product") or d.get("source"),
                                          campaign_id=d.get("campaign_id"), event_id=evt["event_id"])
    except Exception:
        log.exception("bloom event %s failed", evt["event_id"])
        await db.bloom_events.delete_one({"_id": row["_id"]})  # let Bloom's retry run it again
        raise HTTPException(500, "Event could not be applied; retry later")
    await db.bloom_events.update_one({"_id": row["_id"]}, {"$set": {"status": "processed", "result": result}})
    return {"event_id": evt["event_id"], "duplicate": False, **result}
