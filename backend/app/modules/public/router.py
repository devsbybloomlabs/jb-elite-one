"""/api/public: endpoints the public JB Elite website calls without a login (P8b, WEB-05).

`POST /public/inquiry` takes the contact and RFQ forms. It answers every accepted body with the same 202, so it never
says whether a sender is a known customer, and drops honeypot hits and floods silently. Inquiries enter the CRM through
the marketing sync (`marketing/sync.sync_lead`, source "website"): a known customer gets an activity and, with no open
deal, a lead-stage opportunity for its account owner; anyone else waits in the Marketing > Leads queue for convert or
discard, exactly like BloomEngage and BloomConnect leads."""

import logging
from datetime import timedelta

from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError, field_validator

from app import rules
from app.core.auth import client_ip
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.integrations.messaging import send_email
from app.modules.marketing import sync
from app.modules.public.rules import DEFAULT_INQUIRY

log = logging.getLogger(__name__)
router = APIRouter(prefix="/public", tags=["public"])

ACCEPTED = {"ok": True, "message": "Thank you. Your message reached JB Elite and our team will get back to you shortly."}
HIT_TTL_S = 24 * 3600


async def ensure_indexes():
    await db.public_inquiry_hits.create_index("at", expireAfterSeconds=HIT_TTL_S)
    await db.public_inquiry_hits.create_index([("key", 1), ("at", -1)])


class ItemIn(BaseModel):
    part: str = Field(..., min_length=1, max_length=120)
    qty: int = Field(1, ge=1, le=1_000_000)


class InquiryIn(BaseModel):
    kind: str = Field("contact", pattern="^(contact|rfq)$")
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., max_length=254)
    company: str | None = Field(None, max_length=160)
    phone: str | None = Field(None, max_length=40)
    country: str | None = Field(None, max_length=2)
    message: str = Field("", max_length=4000)
    items: list[ItemIn] = Field(default_factory=list, max_length=50)
    website: str | None = Field(None, max_length=200)  # honeypot: people never see or fill it

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("Enter your name")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not sync.EMAIL_RX.match(v):
            raise ValueError("Enter a valid email address")
        return v

    @field_validator("country")
    @classmethod
    def _country(cls, v: str | None) -> str | None:
        v = (v or "").strip().upper()
        if v and (len(v) != 2 or not v.isalpha()):
            raise ValueError("Country must be a 2-letter code")
        return v or None


def _client_ip(request: Request) -> str:
    return client_ip(request) or "unknown"


async def _over_limit(ip: str, email: str, cfg: dict) -> bool:
    since = now() - timedelta(minutes=int(cfg.get("window_minutes") or 60))
    if await db.public_inquiry_hits.count_documents({"key": f"ip:{ip}", "at": {"$gte": since}}) >= int(cfg.get("max_per_ip") or 10):
        return True
    if await db.public_inquiry_hits.count_documents({"key": f"email:{email}", "at": {"$gte": since}}) >= int(cfg.get("max_per_email") or 5):
        return True
    # P24 (SEC-C-5): a ceiling across every sender, so rotating addresses can't flood the leads queue or the mail server
    if await db.public_inquiry_hits.count_documents({"key": {"$regex": "^ip:"}, "at": {"$gte": since}}) >= int(cfg.get("max_total") or 200):
        return True
    return False


def _message(body: InquiryIn) -> str:
    text = body.message.strip()
    if body.items:
        lines = "\n".join(f"- {i.part.strip()} x {i.qty}" for i in body.items)
        text = f"{text}\n\nRequested items:\n{lines}".strip()
    return text


@router.post("/inquiry", status_code=202)
async def inquiry(request: Request, raw: dict = Body(...)):
    """WEB-05 contact and RFQ form. Same 202 body for every accepted request. The honeypot is checked before any
    validation, so a bot never learns anything from a 422."""
    if raw.get("website"):  # bot filled the hidden field
        return JSONResponse(ACCEPTED, status_code=202)
    try:
        body = InquiryIn.model_validate(raw)
    except ValidationError as e:
        raise RequestValidationError([{**err, "loc": ("body", *err["loc"])} for err in e.errors()])
    if body.kind == "rfq" and not body.items and not body.message.strip():
        raise HTTPException(422, "Add at least one item or describe what you need")
    if body.kind == "contact" and len(body.message.strip()) < 5:
        raise HTTPException(422, "Tell us a little about what you need")
    cfg = {**DEFAULT_INQUIRY, **(await rules.get("website_inquiry", {}) or {})}
    ip = _client_ip(request)
    if await _over_limit(ip, body.email, cfg):
        log.info("website inquiry dropped (rate limit) ip=%s", ip)
        return JSONResponse(ACCEPTED, status_code=202)
    t = now()
    await db.public_inquiry_hits.insert_many([{"key": f"ip:{ip}", "at": t}, {"key": f"email:{body.email}", "at": t}])

    label = "RFQ" if body.kind == "rfq" else "Contact"
    d = {"source": "website", "channel": body.kind, "lead_id": new_id("web"), "name": body.name,
         "email": body.email, "phone": (body.phone or "").strip() or None, "company": (body.company or "").strip() or None,
         "country": body.country, "message": _message(body), "campaign_name": f"Website {'RFQ' if body.kind == 'rfq' else 'contact'} form",
         "items": [i.model_dump() for i in body.items]}
    # unverified sender: only an exact contact email attaches it to a customer; domain/phone matches wait for review
    result = await sync.sync_lead(d, f"website:{d['lead_id']}", auto_match=("email",))
    who = d["company"] or d["name"]
    if result.get("matched"):
        cust = await db.customers.find_one({"code": result["matched"]}, {"name": 1})
        title, link = f"Website {label} from {cust['name'] if cust else who}", f"/sales/customers/{result['matched']}"
    else:
        title, link = f"New website {label} to review: {who}", "/marketing/leads"
    await notify(title=title, body=f"{d['name']} ({d['email']})", roles=list(cfg.get("notify_roles") or ["sales_manager"]),
                 link=link, entity="marketing_lead", entity_id=result.get("lead_id"))
    if cfg.get("ack_email", True):
        # no caller-supplied text in the acknowledgement: it goes to an address nobody has verified (P24, SEC-C-5)
        await send_email(d["email"], "We received your message - JB Elite",
                         f"Hello,\n\nThank you for contacting JB Elite. We received your "
                         f"{'request for quotation' if body.kind == 'rfq' else 'message'} and a member of our team will "
                         f"reply shortly.\n\nJB Elite",
                         {"kind": "website_ack", "lead_id": result.get("lead_id")})
    return JSONResponse(ACCEPTED, status_code=202)
