"""INT-07: courier and freight tracking. Mounted under /api/logistics.

Two ways in: the courier adapter (`app/integrations/couriers`, mock until JB Elite shares carrier API access) polled
by `courier_tracking_sweep` or a manual refresh, and carrier notification emails read by the AI
(`llm.structured("carrier_email")`). Both land in `apply()`, which keeps `tracking_events`, `eta`,
`tracking_status` on the shipment and moves the shipment status. A carrier "delivered" scan takes the same path as a
proof of delivery upload (order delivered, finance delivery hook), with the carrier's signature as the proof.

Carrier emails: the comms pipeline has no hook for them yet, so `from_message(msg)` is the seam for the lead to call
from `comms/inbox.automate`, and `POST /shipments/{id}/tracking/parse-email` reads one by hand."""

import re
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.ai import gateway, llm, safety
from app.core import audit, jobs
from app.core.dates import TZ, local_today
from app.core.db import db
from app.core.ids import now
from app.core.rbac import require, scope_filter
from app.integrations.couriers import base as couriers
from app.modules.common import AI_USER, actor, get_scoped
from app.modules.logistics import orders
from app.modules.logistics.orders import add_event

router = APIRouter(prefix="/logistics", tags=["logistics"])
STATUSES = ("in_transit", "at_port", "customs", "out_for_delivery", "delivered", "exception")
SWEEP_DAYS = 60      # shipments dispatched more than this long ago are left alone by the sweep
SWEEP_LIMIT = 300

EVENT = {"type": "object", "additionalProperties": False, "required": ["at", "status", "location", "description"],
         "properties": {"at": {"type": "string"}, "status": {"type": "string", "enum": list(STATUSES)},
                        "location": {"type": "string"}, "description": {"type": "string"}}}
EMAIL_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["tracking_no", "status", "eta", "events", "confidence"],
                "properties": {"tracking_no": {"type": "string"},
                               "status": {"type": "string", "enum": list(STATUSES)},
                               "eta": {"type": ["string", "null"]}, "events": {"type": "array", "items": EVENT},
                               "signed_by": {"type": ["string", "null"]},
                               "confidence": {"type": "number"}}}
SIGNED_RX = re.compile(r"(?:signed|received)\s+by[:\s]+([A-Za-z][\w .'-]{1,60}?)(?:[\n,;]|\.\s|$)", re.I)
EMAIL_SYSTEM = (
    "You read shipment notification emails from courier and freight companies for JB Elite's logistics team. "
    "Extract the tracking number, the latest shipment status, the estimated delivery date (YYYY-MM-DD or null) and "
    "every scan event in the email (time as ISO 8601, status, location, description), and who signed for a delivery "
    "(signed_by, or null). Use only what the email says. "
    "Give a confidence between 0 and 1. " + safety.UNTRUSTED_RULE)


# ---------- applying tracking data ----------

def _dt(v) -> datetime | None:
    if isinstance(v, datetime):
        return v
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def _iso_day(v) -> str | None:
    if not v:
        return None
    try:
        return date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError:
        return None


async def mark_delivered(ship: dict, ddate: str, received_by: str, by: dict, source: str) -> bool:
    """The proof-of-delivery path (logistics/router.py proof_of_delivery) for a carrier-confirmed delivery.
    Single conditional update: only the first caller delivers."""
    entry = {"at": now(), "status": "delivered", "note": f"Carrier confirmed delivery, signed by {received_by}",
             "by": by, "source": source}
    claim = await db.shipments.update_one(
        {"_id": ship["_id"], "status": {"$nin": ["delivered", "cancelled"]}},
        {"$set": {"status": "delivered", "delivered_date": ddate, "delayed": False,
                  "pod": {"source": "carrier", "carrier": ship.get("carrier"), "tracking_no": ship.get("tracking_no"),
                          "received_by": received_by, "kind": "carrier_confirmation"}},
         "$push": {"status_history": entry}})
    if not claim.modified_count:
        return False
    so = await db.sales_orders.find_one({"_id": ship["so_id"]})
    if not so:
        return True
    others = await db.shipments.count_documents({"so_id": so["_id"], "status": {"$nin": ["delivered", "cancelled"]}})
    if not others and all(ln.get("shipped_qty", 0) >= ln["qty"] for ln in so["lines"]):
        await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"delivered_date": ddate, "delayed": False}})
        await orders.set_status(so["_id"], "delivered", f"Delivered, carrier confirmation signed by {received_by}", by)
        from app.modules.finance import hooks  # FIN-01 delivery milestone + cost of sales
        await hooks.so_delivered(so["_id"], by, ddate)
        if so.get("opportunity_id"):
            await db.opportunities.update_one({"_id": so["opportunity_id"]}, {"$set": {"delivered": True}})
    else:
        await add_event(so["_id"], "delivery", f"{ship['number']} delivered (carrier confirmation, {received_by})", by)
    await audit.log(by, "shipment.delivered", "shipment", ship["_id"],
                    after={"source": source, "received_by": received_by}, company_id=ship["company_id"])
    return True


async def apply(ship: dict, result: dict, by: dict, source: str) -> dict:
    """Merge scan events, store the ETA and move the shipment status. Returns what changed."""
    # one scan per local day, status and text: a carrier that re-times a scan (or a refresh after a clock fix) does not
    # add a second copy of it
    def _key(at, e):
        return (at.astimezone(TZ).date().isoformat(), e.get("status"), e.get("description"))
    seen = {_key(_dt(e.get("at")), e) for e in ship.get("tracking_events") or [] if _dt(e.get("at"))}
    new = []
    for e in result.get("events") or []:
        at = _dt(e.get("at"))
        if not at or e.get("status") not in STATUSES:
            continue
        key = _key(at, e)
        if key in seen:
            continue
        seen.add(key)
        new.append({"at": at, "status": e["status"], "location": (e.get("location") or "")[:120],
                    "description": (e.get("description") or "")[:300], "source": source})
    events = sorted([*(ship.get("tracking_events") or []), *new], key=lambda e: e["at"])
    eta = _iso_day(result.get("eta"))
    status = result.get("status") if result.get("status") in STATUSES else None
    t = now()
    upd = {"tracking_events": events, "tracking_refreshed_at": t, "tracking_source": source}
    if status:
        upd["tracking_status"] = status
    if eta or status == "delivered":
        upd["eta"] = eta
    late = bool(eta and ship.get("committed_date") and eta > ship["committed_date"] and ship["status"] != "delivered")
    if late:
        upd["delayed"] = True
    await db.shipments.update_one({"_id": ship["_id"]}, {"$set": upd})
    changed = {"new_events": len(new), "eta": eta, "status": None, "delivered": False}
    if status and ship["status"] != "delivered" and status != ship["status"]:
        if status == "delivered":
            last = events[-1]["at"] if events else t
            changed["delivered"] = await mark_delivered(ship, last.date().isoformat(),
                                                        result.get("signed_by") or "consignee", by, source)
            changed["status"] = "delivered" if changed["delivered"] else None
        else:
            claim = await db.shipments.update_one(
                {"_id": ship["_id"], "status": ship["status"]},
                {"$set": {"status": status},
                 "$push": {"status_history": {"at": t, "status": status, "note": f"Carrier update ({source})",
                                              "location": new[-1]["location"] if new else None, "by": by}}})
            if claim.modified_count:
                changed["status"] = status
                await add_event(ship["so_id"], "shipping", f"{ship['number']}: {status.replace('_', ' ')} "
                                f"(carrier {source})", by)
    if late:  # LOG-03: the order shows the carrier's later date as its predicted date
        so = await db.sales_orders.find_one({"_id": ship["so_id"]}, {"committed_date": 1, "predicted_date": 1})
        if so and eta > (so.get("committed_date") or "") and eta > (so.get("predicted_date") or ""):
            await db.sales_orders.update_one({"_id": so["_id"], "predicted_date": so.get("predicted_date")},
                                             {"$set": {"at_risk": True, "predicted_date": eta, "delayed": True}})
    if late and not ship.get("eta_late_alerted"):
        await db.shipments.update_one({"_id": ship["_id"]}, {"$set": {"eta_late_alerted": True}})
        await add_event(ship["so_id"], "delay", f"{ship['number']}: carrier ETA {eta} is after the committed "
                        f"{ship['committed_date']}", by)
    return changed


def view(ship: dict) -> dict:
    events = sorted(ship.get("tracking_events") or [], key=lambda e: e["at"], reverse=True)
    return {"shipment_id": ship["_id"], "number": ship.get("number"), "carrier": ship.get("carrier"),
            "carrier_key": couriers.carrier_key(ship.get("carrier")), "tracking_no": ship.get("tracking_no"),
            "status": ship.get("status"), "tracking_status": ship.get("tracking_status"), "eta": ship.get("eta"),
            "committed_date": ship.get("committed_date"), "delivered_date": ship.get("delivered_date"),
            "events": events, "refreshed_at": ship.get("tracking_refreshed_at"),
            "source": ship.get("tracking_source"), "trackable": bool(ship.get("tracking_no")),
            "delayed": bool(ship.get("delayed"))}


async def refresh(ship: dict, by: dict, source: str = "api") -> dict:
    if not ship.get("tracking_no"):
        raise HTTPException(409, "This shipment has no tracking number")
    courier = couriers.get_courier(ship.get("carrier"))
    created = _dt(ship.get("created_at"))  # dispatch creates the shipment, so this is the pickup time
    result = await courier.track(ship.get("carrier"), ship["tracking_no"], dispatched=ship.get("dispatched_date"),
                                 dispatched_at=created)
    return await apply(ship, result, by, f"{courier.name} {source}".strip())


# ---------- API ----------

@router.get("/shipments/{shid}/tracking")
async def get_tracking(shid: str, user: dict = Depends(require("logistics"))):
    return view(await get_scoped("shipments", shid, user, "Shipment"))


@router.post("/shipments/{shid}/tracking/refresh")
async def refresh_tracking(shid: str, user: dict = Depends(require("logistics", "edit"))):
    ship = await get_scoped("shipments", shid, user, "Shipment")
    changed = await refresh(ship, actor(user), "refresh")
    await audit.log(user, "shipment.tracking_refreshed", "shipment", shid, after=changed, company_id=ship["company_id"])
    return {**view(await db.shipments.find_one({"_id": shid})), "changed": changed}


# ---------- carrier emails ----------

async def read_email(from_email: str, subject: str, body: str, *, company_id: str | None, ref: str | None) -> dict | None:
    carrier = couriers.carrier_for_sender(from_email)
    prompt = (f"Carrier: {couriers.CARRIERS[carrier]['label'] if carrier else 'unknown'}\nSender: {from_email}\n"
              f"Subject: {subject}\nToday: {local_today().isoformat()}\n\n" + safety.untrusted(body, "carrier email"))
    return await llm.structured("carrier_email", EMAIL_SYSTEM, prompt, EMAIL_SCHEMA, fast=True,
                                company_id=company_id, ref=ref)


def _norm(tn: str | None) -> str:
    return re.sub(r"[^A-Z0-9]", "", (tn or "").upper())


async def process_email(ship: dict, from_email: str, subject: str, body: str, by: dict,
                        message_id: str | None = None) -> dict:
    """Read one carrier email for a shipment; apply it when the AI is confident, else queue it for logistics."""
    data = await read_email(from_email, subject, body, company_id=ship["company_id"], ref=ship["_id"])
    if data is None:
        return {"outcome": "failed", "reason": "The AI could not read this email"}
    own = _norm(ship.get("tracking_no"))
    if own and _norm(data.get("tracking_no")) != own and own in _norm(f"{subject}\n{body}"):
        # OPS-6: the email quotes this shipment's own number; the reader just picked another token (a reference, a word)
        data["tracking_no"] = ship["tracking_no"]
    if ship.get("tracking_no") and _norm(data.get("tracking_no")) != own:
        return {"outcome": "mismatch", "parsed": data,
                "reason": f"The email is about {data.get('tracking_no') or 'another shipment'}, "
                          f"not {ship['tracking_no']}"}
    if not data.get("signed_by"):
        m = SIGNED_RX.search(f"{subject}\n{body}")
        data["signed_by"] = m.group(1).strip(" .,") if m else None
    known = couriers.carrier_for_sender(from_email) is not None
    # a delivered status closes the order and invoices the customer, so a person confirms it (sender domains can be
    # spoofed); scan events and ETAs from known carriers apply on their own
    force = ("A carrier delivery confirmation marks the order delivered and invoices the customer, so a person "
             "checks it first") if data["status"] == "delivered" else None
    dec = await gateway.decide("carrier_tracking", confidence=data.get("confidence"), within_rulebook=known,
                               require_review=force,
                               proposed={"shipment_id": ship["_id"], "status": data["status"], "eta": data.get("eta"),
                                         "signed_by": data.get("signed_by")},
                               context={"kind": "carrier_email", "shipment_id": ship["_id"], "message_id": message_id,
                                        "from": from_email, "subject": subject[:200], "body_preview": body[:800],
                                        "shipment": ship["number"], "link": f"/logistics/orders/{ship['so_id']}",
                                        "parsed": data},
                               summary=f"{from_email or 'Unknown sender'} on {ship['number']}: "
                                       f"{data['status'].replace('_', ' ')}"
                                       f"{' (signed by ' + data['signed_by'] + ')' if data.get('signed_by') else ''}. "
                                       f"{subject[:120]}",
                               company_id=ship["company_id"], route_to_role="logistics_manager")
    if dec["outcome"] != "auto":
        return {"outcome": "review", "review_id": dec.get("review_id"), "reason": dec["reason"], "parsed": data}
    changed = await apply(ship, data, by, "carrier email")
    return {"outcome": "applied", "parsed": data, "changed": changed}


@gateway.on_resolved("carrier_tracking")
async def _carrier_email_resolved(review: dict, approved: bool, final, user: dict):
    ctx = review.get("context") or {}
    if ctx.get("kind") != "carrier_email" or not approved:
        return None  # customer updates use the same action and need nothing on approval
    ship = await db.shipments.find_one({"_id": ctx.get("shipment_id")})
    if not ship:
        return None
    data = final if isinstance(final, dict) and final.get("status") else ctx.get("parsed") or {}
    return await apply(ship, data, actor(user), "carrier email (reviewed)")


@gateway.on_resolved("status_update")
async def _legacy_carrier_review(review: dict, approved: bool, final, user: dict):
    """Carrier reviews queued before carrier emails got their own action."""
    return await _carrier_email_resolved(review, approved, final, user)


async def from_message(msg: dict) -> dict | None:
    """Seam for the comms pipeline: an inbound message from a known carrier that names one of our open shipments'
    tracking numbers is read and applied. Returns None when the message is not a carrier notice."""
    if not couriers.carrier_for_sender(msg.get("from_email")):
        return None
    text = _norm(f"{msg.get('subject', '')} {msg.get('body', '')}")
    async for ship in db.shipments.find({"status": {"$nin": ["delivered", "cancelled"]}, "tracking_no": {"$nin": [None, ""]},
                                         "dispatched_date": {"$gte": (local_today() - timedelta(days=SWEEP_DAYS)).isoformat()}},
                                        {"tracking_no": 1}).limit(2000):
        tn = _norm(ship["tracking_no"])
        if len(tn) >= 5 and tn in text:
            full = await db.shipments.find_one({"_id": ship["_id"]})
            await db.messages.update_one({"_id": msg["_id"]}, {"$set": {"links.shipment_id": ship["_id"]}})
            try:
                res = await process_email(full, msg["from_email"], msg.get("subject") or "", msg.get("body") or "",
                                          actor(AI_USER), message_id=msg.get("_id"))
            except Exception as e:  # keep the message's link and record the failure on its log
                res = {"outcome": "failed", "reason": str(e)[:200]}
            await db.messages.update_one({"_id": msg["_id"]}, {"$push": {"actions": {
                "at": now(), "kind": "carrier_tracking", "outcome": res["outcome"], "shipment_id": ship["_id"]}}})
            return res
    return None


class EmailIn(BaseModel):
    message_id: str | None = None
    from_email: str | None = Field(None, max_length=200)
    subject: str = Field("", max_length=500)
    body: str = Field("", max_length=20000)


@router.post("/shipments/{shid}/tracking/parse-email")
async def parse_email(shid: str, body: EmailIn, user: dict = Depends(require("logistics", "edit"))):
    ship = await get_scoped("shipments", shid, user, "Shipment")
    sender, subject, text = body.from_email, body.subject, body.body
    if body.message_id:
        msg = await db.messages.find_one({"_id": body.message_id, **scope_filter(user)})
        if not msg:
            raise HTTPException(404, "Message not found")
        sender, subject, text = msg.get("from_email"), msg.get("subject") or "", msg.get("body") or ""
    if not sender or not (text.strip() or subject.strip()):
        raise HTTPException(400, "Give the carrier email (sender and text) or a message_id")
    res = await process_email(ship, sender, subject, text, actor(user), message_id=body.message_id)
    await audit.log(user, "shipment.carrier_email", "shipment", shid,
                    after={"outcome": res["outcome"], "from": sender}, company_id=ship["company_id"])
    return {**res, "tracking": view(await db.shipments.find_one({"_id": shid}))}


# ---------- job ----------

async def sweep() -> dict:
    """Poll the courier for every open shipment with a tracking number dispatched in the last SWEEP_DAYS."""
    since = (local_today() - timedelta(days=SWEEP_DAYS)).isoformat()
    n = moved = delivered = 0
    async for ship in db.shipments.find({"status": {"$nin": ["delivered", "cancelled"]}, "tracking_no": {"$nin": [None, ""]},
                                         "dispatched_date": {"$gte": since}}).sort("dispatched_date", 1).limit(SWEEP_LIMIT):
        try:
            changed = await refresh(ship, actor(AI_USER), "sweep")
        except NotImplementedError:
            continue
        n += 1
        moved += 1 if changed["status"] else 0
        delivered += 1 if changed["delivered"] else 0
    return {"checked": n, "status_changes": moved, "delivered": delivered}


jobs.register("courier_tracking_sweep", sweep, description="Courier tracking for open shipments (INT-07)", minute=20)
