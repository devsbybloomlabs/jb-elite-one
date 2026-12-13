"""/api/marketing: BloomEngage / BloomConnect inside JB Elite (MKT-01..06). RBAC module `marketing`.
See docs/plan/p8a-build-brief.md (Agent M).

RBAC: view = Campaigns, Inbound, Leads, Credits (CEO has VIEW only). create (WORK: sales reps, LEAD: sales managers)
= convert a queued lead and send a demo event; edit (WORK and LEAD) = discard. Converting is ordinary CRM work
(reps already create customers in Sales), so WORK may do it. LEADs alone get the monthly credit warning."""

import json
import secrets
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from datetime import timedelta

from app.core import audit, jobs
from app.core.auth import current_user
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.rbac import can, require, scope_filter
from app.integrations.bloom import client, mode as bloom_mode, sign
from app.modules.common import actor, ensure_company, out, page, search
from app.modules.marketing import credits, sync
from app.modules.sales import customers

router = APIRouter(prefix="/marketing", tags=["marketing"])

register(Dataset("marketing_leads", "Marketing leads (BloomEngage, BloomConnect)", "marketing_leads", "marketing",
                 [("created_at", "Received", "date"), ("source", "Source"), ("channel", "Channel"),
                  ("campaign_name", "Campaign"), ("name", "Name"), ("email", "Email"), ("phone", "Phone"),
                  ("company", "Company"), ("title", "Title"), ("country", "Country"), ("status", "Status"),
                  ("customer_code", "Customer"), ("matched_by", "Matched by"), ("company_id", "JB entity"),
                  ("converted_by.name", "Converted by"), ("discard_reason", "Discard reason")],
                 scoped=True, sort=[("created_at", -1)]))

STATUSES = ("pending", "matched", "converted", "discarded")


async def ensure_indexes():
    await db.marketing_leads.create_index("external_id", unique=True)
    await db.marketing_leads.create_index([("status", 1), ("created_at", -1)])
    await db.marketing_leads.create_index([("source", 1), ("created_at", -1)])
    await db.bloom_events.create_index("event_id", unique=True)
    await db.bloom_events.create_index([("type", 1), ("at", -1)])
    await db.bloom_events.create_index([("type", 1), ("campaign_id", 1)])
    await db.marketing_activities.create_index([("customer_code", 1), ("at", -1)])
    await db.marketing_activities.create_index([("source", 1), ("at", -1)])
    await db.bloom_credit_ledger.create_index([("kind", 1), ("at", -1)])


# ---- webhook (no user auth: the HMAC signature proves Bloom sent it) ----

@router.post("/bloom/webhook")
async def webhook(request: Request):
    body = await request.body()
    return await sync.process(body, request.headers.get("X-Bloom-Signature"))


class MockEventIn(BaseModel):
    type: str = Field("lead.created", pattern=r"^(lead\.created|reply\.received|credits\.used|credits\.reloaded)$")
    data: dict | None = None


DEMO_LEADS = [
    {"name": "Carla Mendoza", "company": "Visayas Test Labs", "title": "Test Engineering Manager", "country": "PH",
     "source": "bloomengage", "channel": "linkedin", "campaign_id": "cmp_engage_li_ph",
     "campaign_name": "LinkedIn: PH test engineering managers",
     "message": "Interested in a quote for handler change kits for our new QFN line."},
    {"name": "Niran Suksawat", "company": "Chonburi Packaging Tech", "title": "Procurement Head", "country": "TH",
     "source": "bloomengage", "channel": "linkedin", "campaign_id": "cmp_engage_li_th",
     "campaign_name": "LinkedIn: TH OSAT procurement heads",
     "message": "Can you send your probe card catalogue and lead times?"},
    {"name": "Ramon Cruz", "company": "Cebu Precision Assembly", "title": "Plant Engineer", "country": "PH",
     "source": "bloomconnect", "channel": "whatsapp", "campaign_id": "cmp_connect_wa",
     "campaign_name": "WhatsApp: website and expo inbound",
     "message": "Hi, we met at the SEMICON booth. Need a burn-in board quotation."},
]


@router.post("/mock/event")
async def mock_event(body: MockEventIn, user: dict = Depends(require("marketing", "create"))):
    """Dev/demo only (BLOOM_MODE=mock): sign an event as Bloom would and send it through the webhook handler."""
    if bloom_mode() != "mock":
        raise HTTPException(400, "Demo events only exist with BLOOM_MODE=mock")
    if body.type.startswith("credits.") and not await can(user, "marketing", "approve"):
        raise HTTPException(403, "Only a marketing lead can simulate credit use or reloads")  # QA P8a: reps moved the balance
    tag = secrets.token_hex(3)
    data = dict(body.data or {})
    if body.type in ("lead.created", "reply.received") and not data:
        cos = user.get("company_ids") or []
        pool = [x for x in DEMO_LEADS if "*" in cos or sync.company_for(x["country"]) in cos] or DEMO_LEADS
        demo = dict(pool[int(tag, 16) % len(pool)])
        if "*" not in cos and sync.company_for(demo["country"]) not in cos and cos:
            demo["country"] = cos[0].split("-")[-1]  # keep the demo lead visible to whoever sent it
        slug = demo["company"].lower().replace(" ", "")
        data = {**demo, "name": f"{demo['name']} {tag.upper()}", "company": f"{demo['company']} {tag.upper()}",
                "email": f"{demo['name'].split()[0].lower()}.{tag}@{slug}{tag}.example"}
    if body.type in ("credits.used", "credits.reloaded") and not data:
        data = {"credits": 250, "product": "bloomengage", "campaign_id": "cmp_engage_li_ph"}
    if body.type == "lead.created":
        data.setdefault("lead_id", f"demo-{tag}")
    if body.type == "reply.received":
        data.setdefault("reply_id", f"demo-r-{tag}")
        data.setdefault("text", data.pop("message", None) or "Thanks, please send more details.")
    evt = {"event_id": f"mock-{new_id('evt')}", "type": body.type, "timestamp": int(time.time()), "data": data}
    raw = json.dumps(evt, default=str).encode()
    res = await sync.process(raw, sign(raw))
    await audit.log(user, "marketing.mock_event", "bloom_event", evt["event_id"], meta={"type": body.type})
    return res


# ---- MKT-01 / MKT-03 campaigns and stats ----

@router.get("/embed-check")
async def embed_check(request: Request, product: str = Query(..., pattern="^(connect|engage)$"),
                      origin: str | None = Query(None, max_length=200), user: dict = Depends(current_user)):
    """SALES-14: whether the configured Bloom embed address lets this app show it in a frame, read from its headers.
    Any signed-in staff member may ask (Deal Room opens Bloom Engage too); only the configured address is fetched."""
    from app.integrations.bloom import frame
    app_origin = frame._origin(origin) or frame._origin(request.headers.get("origin")) or frame._origin(request.headers.get("referer"))
    return await frame.check(product, app_origin)


@router.get("/status")
async def status(user: dict = Depends(require("marketing"))):
    return {"mode": bloom_mode()}


@router.get("/campaigns")
async def campaigns(user: dict = Depends(require("marketing")), product: str | None = None):
    bc = client()
    try:
        rows = await bc.list_campaigns()
    except NotImplementedError as e:
        raise HTTPException(503, str(e))
    items = []
    for c in rows:
        if product and c["product"] != product:
            continue
        items.append({**c, "stats": await bc.campaign_stats(c["id"])})
    return {"items": items, "mode": bc.mode}


@router.get("/inbound")
async def inbound(user: dict = Depends(require("marketing")), source: str = "bloomconnect",
                  limit: int = Query(50, le=200)):
    """MKT-02: recent inbound from one Bloom product: queued leads plus activity synced onto customers."""
    sf = scope_filter(user)
    leads = [out(d) | {"feed": "lead"} async for d in db.marketing_leads.find({"source": source, **sf})
             .sort("created_at", -1).limit(limit)]
    acts = [out(d) | {"feed": "activity", "created_at": d["at"]} async for d in db.marketing_activities
            .find({"source": source, **sf}).sort("at", -1).limit(limit)]
    items = sorted(leads + acts, key=lambda r: r["created_at"], reverse=True)[:limit]
    return {"items": items}


# ---- MKT-04 leads queue ----

@router.get("/leads")
async def list_leads(user: dict = Depends(require("marketing")), status: str | None = "pending",
                     source: str | None = None, q: str | None = None, limit: int = Query(100, le=500), skip: int = 0):
    f = {**scope_filter(user), **search(q, "name", "email", "company", "phone", "campaign_name")}
    if status and status != "all":
        if status not in STATUSES:
            raise HTTPException(400, f"status must be one of {STATUSES} or all")
        f["status"] = status
    if source:
        f["source"] = source
    res = await page("marketing_leads", f, [("created_at", -1)], limit, skip)
    res["counts"] = {r["_id"]: r["n"] async for r in db.marketing_leads.aggregate([
        {"$match": scope_filter(user)}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}])}
    return res


async def _lead(lid: str, user: dict) -> dict:
    d = await db.marketing_leads.find_one({"_id": lid, **scope_filter(user)})
    if not d:
        raise HTTPException(404, "Lead not found")
    return d


@router.get("/leads/{lid}")
async def get_lead(lid: str, user: dict = Depends(require("marketing"))):
    return out(await _lead(lid, user))


class ConvertIn(BaseModel):
    customer_name: str | None = Field(None, min_length=2, max_length=200)
    company_id: str | None = None
    country: str | None = Field(None, min_length=2, max_length=2)


@router.post("/leads/{lid}/convert")
async def convert(lid: str, body: ConvertIn | None = None, user: dict = Depends(require("marketing", "create"))):
    """Queued lead -> prospect customer + contact + lead-stage opportunity. One conditional claim
    (pending -> converting) so a double click or two people cannot create two customers."""
    body = body or ConvertIn()
    lead = await _lead(lid, user)
    company_id = body.company_id or lead.get("company_id") or sync.DEFAULT_COMPANY
    ensure_company(user, company_id)
    company = await db.companies.find_one({"_id": company_id})
    if not company:
        raise HTTPException(400, "Unknown company")
    made = await db.customers.find_one({"marketing_lead_id": lid}, {"code": 1})
    if made:  # P28 (FLOW4-15): an interrupted conversion already made the customer; attach to it instead of making another
        raise HTTPException(409, f"A customer was already made from this lead ({made['code']}). Attach the lead to it.")
    claim = await db.marketing_leads.update_one({"_id": lid, "status": "pending"},
                                                {"$set": {"status": "converting", "claimed_by": actor(user),
                                                          "updated_at": now()}})
    if claim.modified_count != 1:
        raise HTTPException(409, f"Lead is already {lead['status'] if lead['status'] != 'pending' else 'being converted'}")
    try:
        t = now()
        owner = {"id": user["_id"], "name": user.get("name")}
        cust = {"_id": new_id("cus"), "name": body.customer_name or lead.get("company") or lead["name"],
                "company_id": company_id, "country": (body.country or lead.get("country") or company["country"]).upper(),
                "industry": None, "address": None, "payment_terms_days": 30, "credit_limit": None,
                "currency": company.get("currency") or "PHP", "account_owner_email": user.get("email"),
                "prospect": True, "source": lead["source"], "marketing_lead_id": lid, "active": True,
                "created_at": t, "created_by": user["_id"]}
        # No portal domain here: only staff approve portal domains (CSX-02). Later leads from the same company still
        # match this customer through the new contact's email domain (sync.match).
        # sales numbers it from the shared atomic counter (counting rows let two conversions take one code)
        cust = await customers.insert_customer(
            cust, user, reason=f"Converted {sync.SOURCE_LABELS.get(lead['source'], lead['source'])} lead")
        con = {"_id": new_id("con"), "name": lead["name"], "email": lead.get("email"), "phone": lead.get("phone"),
               "title": lead.get("title"), "is_primary": True, "decision_maker": False, "customer_code": cust["code"],
               "company_id": company_id, "source": lead["source"], "created_at": t}
        await db.contacts.insert_one(con)
        await audit.log(user, "contact.created", "customer", cust["code"], after=con, company_id=company_id)
        from app.modules.sales import pipeline
        opp = await pipeline.new_opportunity(user, cust, title=await sync._opportunity_title(lead["source"], cust["name"]),
                                             currency=cust["currency"], source=lead["source"], owner=owner,
                                             extra={"marketing": True, "marketing_lead_id": lid})
    except Exception:
        await db.marketing_leads.update_one({"_id": lid, "status": "converting"}, {"$set": {"status": "pending"},
                                                                                  "$unset": {"claimed_by": ""}})
        raise
    changes = {"status": "converted", "customer_code": cust["code"], "customer_name": cust["name"],
               "contact_id": con["_id"], "opportunity_id": opp["_id"], "converted_by": actor(user),
               "converted_at": now(), "updated_at": now(), "company_id": company_id}
    await db.marketing_leads.update_one({"_id": lid}, {"$set": changes})
    after = await db.marketing_leads.find_one({"_id": lid})
    await audit.log(user, "marketing.lead_converted", "marketing_lead", lid, before=lead, after=after,
                    company_id=company_id)
    return {**out(after), "customer": out(cust), "opportunity_id": opp["_id"], "opportunity_number": opp["number"]}


CLAIM_STALE_MINUTES = 10


async def restore_stale_claims() -> dict:
    """P28 (FLOW4-15): `convert` and `attach` claim a lead (converting, attaching) and restore it only when they fail in
    process. A restart in that window left a status outside STATUSES: hidden from the queue and not retryable. A claim older
    than a few minutes goes back to pending; `convert` then refuses to make a second customer from it."""
    cutoff = now() - timedelta(minutes=CLAIM_STALE_MINUTES)
    n = 0
    async for lead in db.marketing_leads.find({"status": {"$in": ["converting", "attaching"]}, "updated_at": {"$lt": cutoff}}):
        res = await db.marketing_leads.update_one(
            {"_id": lead["_id"], "status": lead["status"], "updated_at": lead["updated_at"]},
            {"$set": {"status": "pending", "claim_restored_at": now(), "updated_at": now()}, "$unset": {"claimed_by": ""}})
        n += res.modified_count
    return {"restored": n}


jobs.register("marketing_restore_claims", restore_stale_claims, hour="*", minute="*/10",
              description="Put leads stuck in converting or attaching back in the queue (FLOW4-15)")


class AttachIn(BaseModel):
    customer_code: str = Field(..., min_length=3, max_length=40)


@router.post("/leads/{lid}/attach")
async def attach(lid: str, body: AttachIn, user: dict = Depends(require("marketing", "create"))):
    """Queued lead -> an existing customer (usually the suggested one from a domain or phone match on an unverified
    website sender). Same effect as an automatic match: activity, plus a lead-stage deal if the customer has none."""
    lead = await _lead(lid, user)
    cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    claim = await db.marketing_leads.update_one({"_id": lid, "status": "pending"},
                                                {"$set": {"status": "attaching", "claimed_by": actor(user), "updated_at": now()}})
    if claim.modified_count != 1:
        raise HTTPException(409, f"Lead is already {lead['status']}")
    try:
        d = {**lead, "text": lead.get("message"), "lead_id": lid}
        opp = await sync.open_opportunity(cust, lead["source"], lead["name"])
        act = await sync._activity(cust, "lead", d, (lead.get("event_ids") or [lid])[0], "staff",
                                   opportunity_id=opp["_id"] if opp else None)
    except Exception:
        await db.marketing_leads.update_one({"_id": lid, "status": "attaching"},
                                            {"$set": {"status": "pending"}, "$unset": {"claimed_by": ""}})
        raise
    await db.marketing_leads.update_one({"_id": lid}, {"$set": {
        "status": "matched", "customer_code": cust["code"], "customer_name": cust["name"], "matched_by": "staff",
        "activity_id": act["_id"], "opportunity_id": opp["_id"] if opp else None, "company_id": cust["company_id"],
        "attached_by": actor(user), "updated_at": now()}})
    after = await db.marketing_leads.find_one({"_id": lid})
    await audit.log(user, "marketing.lead_attached", "marketing_lead", lid, before=lead, after=after,
                    company_id=cust["company_id"])
    return out(after)


class DiscardIn(BaseModel):
    reason: str | None = Field(None, max_length=500)


@router.post("/leads/{lid}/discard")
async def discard(lid: str, body: DiscardIn | None = None, user: dict = Depends(require("marketing", "edit"))):
    """Discard keeps the row (status discarded) so the same lead id never re-enters the queue."""
    lead = await _lead(lid, user)
    res = await db.marketing_leads.update_one({"_id": lid, "status": "pending"},
                                              {"$set": {"status": "discarded", "discarded_by": actor(user),
                                                        "discard_reason": (body.reason if body else None),
                                                        "discarded_at": now(), "updated_at": now()}})
    if res.modified_count != 1:
        raise HTTPException(409, f"Lead is already {lead['status']}")
    after = await db.marketing_leads.find_one({"_id": lid})
    await audit.log(user, "marketing.lead_discarded", "marketing_lead", lid, before=lead, after=after,
                    reason=body.reason if body else None, company_id=lead.get("company_id"))
    return out(after)


@router.get("/activities")
async def activities(user: dict = Depends(require("marketing")), customer_code: str | None = None,
                     limit: int = Query(50, le=200)):
    """Bloom leads and replies synced onto customers (MKT-04)."""
    f = {**scope_filter(user), **({"customer_code": customer_code} if customer_code else {})}
    return {"items": [out(d) async for d in db.marketing_activities.find(f).sort("at", -1).limit(limit)]}


# ---- MKT-05 / MKT-06 credits and licence ----

@router.get("/credits")
async def credit_summary(user: dict = Depends(require("marketing"))):
    s = await credits.summary()
    s["mode"] = bloom_mode()
    return s
