"""Quotations (SAL-04..06, INV-02/03): priced automatically, stock reserved live, approval for exceptions."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.ai import gateway
from app.core import approvals, audit, jobs, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES, from_minor
from app.core.rbac import require, scope_filter
from app.integrations.messaging import send_email
from app.modules.common import actor, ensure_company, get_scoped, narrow_company, out, search
from app.modules.inventory import stock
from app.modules.logistics.orders import create_from_quote
from app.modules.sales import pricing, quote_pdf, terms
from app.modules.sales.pipeline import loss_fields, set_stage
from app.rules import get

register(Dataset("quotations", "Quotations", "quotations", "sales",
                 [("number", "No."), ("customer_name", "Customer"), ("status", "Status"), ("currency", "Currency"),
                  ("total_minor", "Total", "money"), ("max_discount_pct", "Max discount %"), ("valid_until", "Valid until"),
                  ("sent_at", "Sent", "date"), ("created_by.name", "Prepared by"), ("created_at", "Created", "date")],
                 scoped=True, sort=[("created_at", -1)]))

router = APIRouter(tags=["sales"])
EDITABLE = ("draft", "rejected")
# Still live for the system: holds stock reservations and can be edited or cancelled (a rejected quote can be revised)
OPEN = ("draft", "pending_approval", "approved", "sent", "rejected")
# P21: what every count of "open quotations" means: the customer can still get this price. A rejected quote is not
# open until someone revises it, so it is left out (Command Deck, first screens and the lead studio all read this).
REPORT_OPEN = ("draft", "pending_approval", "approved", "sent")


class LineIn(BaseModel):
    sku: str
    qty: int = Field(..., gt=0, le=1_000_000)
    unit_price_minor: int | None = Field(None, ge=0, le=10 ** 13)
    discount_pct: float | None = Field(None, ge=0, le=100)
    description: str | None = None


class TermsIn(BaseModel):
    """Per-quote terms (SALES-4). An empty field uses the `quotation_terms` rule (validity: `quotation_validity_days`)."""
    terms: str | None = Field(None, max_length=4000)
    payment_terms: str | None = Field(None, max_length=500)
    vat_rate_pct: float | None = Field(None, ge=0, le=50)
    vat_inclusive: bool | None = None
    validity_days: int | None = Field(None, ge=1, le=365)

    def stored(self) -> dict:
        return {k: (v.strip() if isinstance(v, str) else v) for k, v in self.model_dump().items()
                if v is not None and not (isinstance(v, str) and not v.strip())}


class QuoteIn(BaseModel):
    customer_code: str
    currency: str | None = None
    opportunity_id: str | None = None
    contact_id: str | None = None
    lines: list[LineIn] = Field(..., min_length=1)
    notes: str | None = None
    terms: TermsIn | None = None


class QuoteUpdate(BaseModel):
    """Lines reprice and re-reserve the quotation (back to draft). Without lines, only the contact, notes or terms change."""
    lines: list[LineIn] | None = Field(None, min_length=1)
    contact_id: str | None = None
    notes: str | None = None
    terms: TermsIn | None = None  # replaces the whole override; send {} to go back to the rule


def _lead(days: int) -> str:
    return "ex-stock" if not days else f"about {days} days"


def _money(minor: int, cur: str) -> str:
    return f"{cur} {from_minor(minor, cur):,.2f}"


async def _build(quote: dict, lines_in: list[LineIn], by: dict) -> dict:
    skus = [ln.sku.strip() for ln in lines_in]
    if len(set(skus)) != len(skus):
        raise HTTPException(400, "Each SKU can appear once; combine the quantities")
    lines = await pricing.price_lines([ln.model_dump() for ln in lines_in], quote["currency"], quote["company_id"])
    await stock.release(quote["_id"], by=by, reason="requoted")
    for ln in lines:
        got = await stock.reserve(ln["sku"], ln["qty"], company_id=quote["company_id"], ref_type="quotation",
                                  ref_id=quote["_id"], by=by)
        ln["reserved"] = got
        ln["reserved_qty"] = sum(g["qty"] for g in got)
        ln["shortfall"] = ln["qty"] - ln["reserved_qty"]
        ln["lead_time_days"] = 0 if not ln["shortfall"] else await pricing.lead_time_days(
            ln["sku"], ln["category"], ln.get("supplier_code"))
        ln["eta"] = pricing.eta(ln["lead_time_days"])
    flag, top, reasons = await pricing.needs_approval(lines)
    subtotal_list = sum((ln["list_price_minor"] or ln["unit_price_minor"]) * ln["qty"] for ln in lines)
    total = sum(ln["line_total_minor"] for ln in lines)
    quote.update(lines=lines, total_minor=total, list_total_minor=subtotal_list, discount_minor=max(0, subtotal_list - total),
                 max_discount_pct=top, needs_approval=flag, approval_reasons=reasons,
                 lead_time_days=max(ln["lead_time_days"] for ln in lines),
                 placeholder_pricing=any(ln["price_placeholder"] for ln in lines), updated_at=now())
    return quote


async def _contact(customer_code: str, contact_id: str | None) -> dict | None:
    if contact_id:
        c = await db.contacts.find_one({"_id": contact_id, "customer_code": customer_code})
        if not c:
            raise HTTPException(400, "That contact doesn't belong to this customer")
        if c.get("active") is False:
            raise HTTPException(400, "That contact is inactive")
    else:
        live = {"customer_code": customer_code, "active": {"$ne": False}}
        c = await db.contacts.find_one({**live, "is_primary": True}) or await db.contacts.find_one(live)
    return {"id": c["_id"], "name": c["name"], "email": c.get("email")} if c else None


@router.get("/catalog")
async def catalog(user: dict = Depends(require("sales")), q: str | None = None, company_id: str | None = None,
                  currency: str = "PHP", limit: int = Query(25, le=100)):
    """SKU picker for the quotation builder, with live availability (INV-02) and list price."""
    f = search(q, "sku", "description")
    seen, items = set(), []
    async for r in db.inventory_items.find(f).sort("sku", 1):
        if r["sku"] in seen:
            continue
        seen.add(r["sku"])
        items.append({"sku": r["sku"], "description": r.get("description"), "category": r.get("category", "part")})
        if len(items) >= limit:
            break
    company = company_id or next((c for c in user.get("company_ids", []) if c != "*"), "JBE-PH")
    for it in items:
        av = await stock.availability(it["sku"], company)
        it["available"], it["group_available"] = av["available"], av["group_available"]
        lp = await pricing.list_price(it["sku"], currency, company)
        it["list_price_minor"] = lp["minor"] if lp else None
    return {"items": items}


@router.get("/quotations")
async def list_quotes(user: dict = Depends(require("sales")), q: str | None = None, status: str | None = None,
                      customer_code: str | None = None, mine: bool = False, open: bool | None = None,
                      company_id: str | None = None, po_received: bool = False, limit: int = Query(200, le=1000)):
    f = narrow_company(user, {**scope_filter(user), **search(q, "number", "customer_name")}, company_id)
    if po_received:  # P28 (FLOW4-7): the customer sent a PO from the portal and the rep has not recorded it yet
        f["status"], f["portal_po"] = "sent", {"$ne": None}
    elif status:
        f["status"] = {"$in": status.split(",")}
    elif open is not None:
        f["status"] = {"$in" if open else "$nin": list(REPORT_OPEN)}
    if mine:
        f["created_by.id"] = user["_id"]
    if customer_code:
        f["customer_code"] = customer_code
    items = [out(d) async for d in db.quotations.find(f, {"lines.reserved": 0}).sort("created_at", -1).limit(limit)]
    return {"items": items, "total": await db.quotations.count_documents(f)}


async def create_draft(user: dict, cust: dict, lines: list[LineIn], *, currency: str | None = None,
                       opportunity_id: str | None = None, contact_id: str | None = None, notes: str | None = None,
                       source: dict | None = None, terms_override: dict | None = None) -> dict:
    """Create a draft quotation with stock reserved. Shared by the quote builder and the AI (COM-03)."""
    cur = currency or cust.get("currency") or "PHP"
    if cur not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    if opportunity_id:
        opp = await db.opportunities.find_one({"_id": opportunity_id, "customer_code": cust["code"]})
        if not opp:
            raise HTTPException(400, "Opportunity doesn't belong to this customer")
    t = now()
    quote = {"_id": new_id("qt"), "number": await seq.next_number("QT", cust["company_id"]),
             "company_id": cust["company_id"], "customer_code": cust["code"], "customer_name": cust["name"],
             "opportunity_id": opportunity_id, "contact": await _contact(cust["code"], contact_id),
             "currency": cur, "notes": notes, "status": "draft", "approval_id": None, "valid_until": None,
             "sent_at": None, "follow_ups": [], "sales_order_id": None, "created_by": actor(user), "created_at": t,
             "source": source, "terms_override": terms_override or {}}
    await _build(quote, lines, actor(user))
    await db.quotations.insert_one(quote)
    if opportunity_id:
        await db.opportunities.update_one({"_id": opportunity_id},
                                          {"$push": {"quotation_ids": quote["_id"]},
                                           "$set": {"value_minor": quote["total_minor"], "currency": cur, "updated_at": t}})
    await audit.log(user, "quotation.created", "quotation", quote["_id"],
                    after={"number": quote["number"], "total_minor": quote["total_minor"], "lines": len(quote["lines"])},
                    company_id=quote["company_id"])
    return quote


@router.post("/quotations")
async def create_quote(body: QuoteIn, user: dict = Depends(require("sales", "create"))):
    cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    ensure_company(user, cust["company_id"])
    quote = await create_draft(user, cust, body.lines, currency=body.currency, opportunity_id=body.opportunity_id,
                               contact_id=body.contact_id, notes=body.notes,
                               terms_override=body.terms.stored() if body.terms else None)
    return out(quote)


@router.get("/quotations/{qid}")
async def get_quote(qid: str, user: dict = Depends(require("sales"))):
    qt = await get_scoped("quotations", qid, user, "Quotation")
    if qt["status"] in OPEN:  # show what is still held for this quotation (reservations can expire)
        held = await stock.reserved_for(qid)
        for ln in qt["lines"]:
            ln["reserved_now"] = held.get(ln["sku"], 0)
    approval = await db.approvals.find_one({"_id": qt["approval_id"]}) if qt.get("approval_id") else None
    return {**out(qt), "approval": out(approval), "document": await terms.document(qt)}


@router.get("/quotations/{qid}/pdf")
async def quote_pdf_download(qid: str, user: dict = Depends(require("sales"))):
    """SALES-4: the quotation as a PDF for the customer (logo, lines, totals with VAT, terms, validity, signatures)."""
    qt = await get_scoped("quotations", qid, user, "Quotation")
    body = quote_pdf.render(qt, await terms.document(qt))
    return Response(body, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="quotation-{qt["number"]}.pdf"'})


def _line_sig(qt: dict) -> list:
    return [(ln["sku"], ln["qty"], ln["unit_price_minor"]) for ln in qt["lines"]]


@router.put("/quotations/{qid}")
async def update_quote(qid: str, body: QuoteUpdate, user: dict = Depends(require("sales", "edit"))):
    qt = await get_scoped("quotations", qid, user, "Quotation")
    if qt["status"] not in EDITABLE:
        raise HTTPException(409, f"A {qt['status'].replace('_', ' ')} quotation can't be edited")
    if body.lines is None and body.contact_id is None and body.notes is None and body.terms is None:
        raise HTTPException(400, "Nothing to change")
    before = {"total_minor": qt["total_minor"], "lines": _line_sig(qt), "terms_override": qt.get("terms_override") or {}}
    if body.lines is not None:  # new lines reprice and re-reserve; the quotation goes back to draft
        await _build(qt, body.lines, actor(user))
        qt["status"], qt["approval_id"] = "draft", None
    elif qt["status"] == "rejected":  # P28 (FLOW4-8): any edit answers the approver's note; back to draft, resubmittable
        qt["status"], qt["approval_id"] = "draft", None
    if qt["status"] == "draft":
        qt.pop("approval_note", None)
    if body.contact_id:
        qt["contact"] = await _contact(qt["customer_code"], body.contact_id)
    if body.notes is not None:
        qt["notes"] = body.notes
    if body.terms is not None:
        qt["terms_override"] = body.terms.stored()
    qt["updated_at"] = now()
    await db.quotations.replace_one({"_id": qid}, qt)
    await audit.log(user, "quotation.updated", "quotation", qid, before=before,
                    after={"total_minor": qt["total_minor"], "lines": _line_sig(qt), "terms_override": qt.get("terms_override") or {}},
                    company_id=qt["company_id"])
    return out(qt)


@router.post("/quotations/{qid}/request-approval")
async def request_approval(qid: str, user: dict = Depends(require("sales", "edit"))):
    """SAL-05: discounts above the limit and pricing exceptions go to an approver before sending."""
    qt = await get_scoped("quotations", qid, user, "Quotation")
    if qt["status"] == "rejected":
        raise HTTPException(409, "The approver rejected these terms; edit the quotation first")
    if qt["status"] != "draft":
        raise HTTPException(409, f"Quotation is {qt['status'].replace('_', ' ')}")
    if not qt["needs_approval"]:
        raise HTTPException(400, "This quotation is within the price list; send it directly")
    apr = await approvals.request(doc_type="discount", doc_id=qid, pct=qt["max_discount_pct"], requester=user,
                                  title=f"{qt['number']} {qt['customer_name']}: {qt['max_discount_pct']:g}% below list",
                                  reason="; ".join(qt["approval_reasons"]), company_id=qt["company_id"],
                                  link=f"/sales/quotations/{qid}")
    status = "pending_approval" if apr["status"] == "pending" else apr["status"]
    await db.quotations.update_one({"_id": qid}, {"$set": {"status": status, "approval_id": apr["_id"], "updated_at": now()}})
    await audit.log(user, "quotation.approval_requested", "quotation", qid, after={"approval_id": apr["_id"]},
                    company_id=qt["company_id"])
    return out(await db.quotations.find_one({"_id": qid}))


@approvals.on_decided("discount")
async def _on_discount(apr: dict):
    qt = await db.quotations.find_one({"_id": apr["doc_id"]})
    if not qt or qt["status"] != "pending_approval":
        return
    status = "approved" if apr["status"] == "approved" else "rejected"
    note = next((s.get("comment") for s in reversed(apr["steps"]) if s.get("comment")), None)
    await db.quotations.update_one({"_id": qt["_id"]}, {"$set": {"status": status, "approval_note": note, "updated_at": now()}})


@router.post("/quotations/{qid}/send")
async def send_quote(qid: str, user: dict = Depends(require("sales", "edit"))):
    qt = await get_scoped("quotations", qid, user, "Quotation")
    if qt["status"] == "pending_approval":
        raise HTTPException(409, "Waiting for approval")
    if qt["needs_approval"] and qt["status"] != "approved":
        raise HTTPException(409, "Discount or pricing exception needs approval before sending")
    if qt["status"] not in ("draft", "approved"):
        raise HTTPException(409, f"Quotation is {qt['status'].replace('_', ' ')}")
    days = await terms.validity_days(qt)  # the quote's own validity, else the rule
    valid = (local_today() + timedelta(days=days)).isoformat()
    to = (qt.get("contact") or {}).get("email")
    if to:
        lines = "\n".join(f"- {ln['qty']} x {ln['sku']} {ln['description']}: {_money(ln['line_total_minor'], qt['currency'])}"
                          f" ({_lead(ln['lead_time_days'])})"
                          for ln in qt["lines"])
        await send_email(to, f"JB Elite quotation {qt['number']}",
                         f"Dear {qt['contact']['name']},\n\nPlease find our quotation {qt['number']}:\n{lines}\n\n"
                         f"Total: {_money(qt['total_minor'], qt['currency'])}\nValid until {valid}.\n",
                         {"quotation_id": qid})
    await db.quotations.update_one({"_id": qid}, {"$set": {"status": "sent", "sent_at": now(), "valid_until": valid,
                                                           "sent_to": to, "updated_at": now()}})
    await set_stage(qt.get("opportunity_id"), "quoted", user)
    await audit.log(user, "quotation.sent", "quotation", qid, after={"to": to, "valid_until": valid}, company_id=qt["company_id"])
    return out(await db.quotations.find_one({"_id": qid}))


class AcceptIn(BaseModel):
    customer_po: str = Field(..., min_length=2)
    po_date: date | None = None


@router.post("/quotations/{qid}/accept")
async def accept_quote(qid: str, body: AcceptIn, user: dict = Depends(require("sales", "edit"))):
    """Customer PO received: creates the sales order; shortfalls raise a purchase request (INV-06)."""
    qt = await get_scoped("quotations", qid, user, "Quotation")
    if qt["status"] != "sent":
        raise HTTPException(409, "Only a sent quotation can be accepted")
    so = await create_from_quote(qt, customer_po=body.customer_po,
                                 po_date=body.po_date.isoformat() if body.po_date else None, by=actor(user))
    await db.quotations.update_one({"_id": qid}, {"$set": {"status": "accepted", "customer_po": body.customer_po,
                                                           "sales_order_id": so["_id"], "accepted_at": now()}})
    await set_stage(qt.get("opportunity_id"), "won", user, sales_order_id=so["_id"])
    from app.modules.field.matching import classify_quietly  # SAL-10 (late import: field imports sales)
    await classify_quietly(so)
    so = await db.sales_orders.find_one({"_id": so["_id"]}) or so  # include the deal just matched
    await audit.log(user, "quotation.accepted", "quotation", qid, after={"customer_po": body.customer_po, "sales_order": so["number"]},
                    company_id=qt["company_id"])
    return {"quotation": out(await db.quotations.find_one({"_id": qid})), "sales_order": out(so)}


class LostIn(BaseModel):
    reason: str = Field(..., min_length=3)


@router.post("/quotations/{qid}/lost")
async def lose_quote(qid: str, body: LostIn, user: dict = Depends(require("sales", "edit"))):
    qt = await get_scoped("quotations", qid, user, "Quotation")
    if qt["status"] not in OPEN:
        raise HTTPException(409, f"Quotation is {qt['status']}")
    lf = await loss_fields(body.reason)  # FLOW3-1: the same reason shape as the deal's
    if not await close_quote(qt, "lost", user, **lf):
        raise HTTPException(409, "The quotation changed meanwhile; reload it")
    await audit.log(user, "quotation.lost", "quotation", qid, reason=lf["lost_reason"], company_id=qt["company_id"])
    await _close_deal_if_lost(qt.get("opportunity_id"), lf["lost_reason"], user)
    return out(await db.quotations.find_one({"_id": qid}))


@router.post("/quotations/{qid}/reopen")
async def reopen_quote(qid: str, user: dict = Depends(require("sales", "edit"))):
    """FLOW3-13: a quotation marked lost by mistake (or a customer who came back) goes back to a draft: its lines are priced
    and reserved again (what stock cannot cover shows as a shortfall, as on any new quotation), the loss reason is
    cleared, and a deal that was closed with it moves back to Quoted. A deal that already has the customer's PO stays won."""
    qt = await get_scoped("quotations", qid, user, "Quotation")
    if qt["status"] not in ("lost", "expired"):  # P28 (FLOW4-7, FLOW4-19): an expired quote can come back too
        raise HTTPException(409, f"Only a lost or expired quotation can be reopened (this one is {qt['status'].replace('_', ' ')})")
    opp = await db.opportunities.find_one({"_id": qt["opportunity_id"]}) if qt.get("opportunity_id") else None
    if opp and opp["stage"] == "won":
        raise HTTPException(409, "This deal already has the customer's PO; open a new quotation instead")
    lines = [LineIn(sku=ln["sku"], qty=ln["qty"], unit_price_minor=ln.get("unit_price_minor"), description=ln.get("description"))
             for ln in qt.get("lines", [])]
    if not lines:
        raise HTTPException(409, "This quotation has no lines to reopen")
    qt = await _build(qt, lines, actor(user))
    qt["status"], qt["approval_id"] = "draft", None
    for k in ("lost_reason", "lost_reason_code"):
        qt.pop(k, None)
    qt["updated_at"] = now()
    await db.quotations.replace_one({"_id": qid}, qt)
    if opp and opp["stage"] == "lost":
        await db.opportunities.update_one({"_id": opp["_id"]}, {"$set": {"stage": "quoted", "stage_changed_at": now(), "updated_at": now()},
                                                                 "$unset": {"lost_reason": "", "lost_reason_code": ""}})
        await audit.log(user, "opportunity.reopened", "opportunity", opp["_id"], before={"stage": "lost"}, after={"stage": "quoted"},
                        company_id=opp.get("company_id"))
        from app.modules.connect.sync import schedule_mirror
        schedule_mirror(opp["_id"])
    await audit.log(user, "quotation.reopened", "quotation", qid, company_id=qt["company_id"])
    return out(qt)


async def close_quote(qt: dict, status: str, user: dict | None, **extra) -> bool:
    """Lost or expired: one conditional status change, then its stock goes back and the lines stop
    claiming reserved units (SAL-05, INV-03). False when someone else changed the quotation first."""
    lines = [{**ln, "reserved": [], "reserved_qty": 0} for ln in qt.get("lines", [])]
    res = await db.quotations.update_one({"_id": qt["_id"], "status": qt["status"]},
                                         {"$set": {"status": status, "lines": lines, "updated_at": now(), **extra}})
    if not res.modified_count:
        return False
    await stock.release(qt["_id"], by=actor(user) if user else None, reason=status)
    if qt["status"] == "pending_approval":  # a discount waiting for sign-off no longer needs one
        await approvals.withdraw(qt["_id"], user, f"quotation {status}")
    return True


async def lose_open_for_deal(opp_id: str, reason: str, user: dict) -> int:
    """SAL-03: a deal marked Lost takes its open quotations with it (stock released, no more follow-ups).
    The reverse of _close_deal_if_lost; it never touches the deal, so the two can't call each other."""
    n = 0
    async for qt in db.quotations.find({"opportunity_id": opp_id, "status": {"$in": list(OPEN)}}):
        if await close_quote(qt, "lost", user, **(await loss_fields(reason))):
            await audit.log(user, "quotation.lost", "quotation", qt["_id"], reason=reason, company_id=qt["company_id"],
                            meta={"via": "deal lost", "opportunity_id": opp_id})
            n += 1
    return n


async def _close_deal_if_lost(opp_id: str | None, reason: str, user: dict):
    """The deal goes to Lost with its last open quotation; another open quotation keeps it alive."""
    if not opp_id:
        return
    opp = await db.opportunities.find_one({"_id": opp_id})
    if not opp or opp["stage"] in ("won", "lost"):
        return
    if await db.quotations.find_one({"opportunity_id": opp_id, "status": {"$in": list(OPEN)}}):
        return
    await set_stage(opp_id, "lost", user, lost_reason=reason, updated_at=now())


async def follow_ups() -> dict:
    """SAL-06: remind customers about open quotations on the configured days; expire old ones."""
    schedule = sorted(await get("quote_follow_up_days", [3, 7, 14]))
    today = local_today()
    sent = queued = expired = 0
    async for qt in db.quotations.find({"status": "sent"}):
        if qt.get("portal_po"):  # P28 (FLOW4-7): the customer answered with a PO; it waits for the rep, not the clock
            continue
        if qt.get("valid_until") and qt["valid_until"] < today.isoformat():
            expired += await close_quote(qt, "expired", None)
            continue
        age = (today - qt["sent_at"].date()).days
        done = {f["day"] for f in qt.get("follow_ups", [])}
        due = [d for d in schedule if d <= age and d not in done]
        if not due:
            continue
        day = max(due)
        to = (qt.get("contact") or {}).get("email")
        body = (f"Dear {(qt.get('contact') or {}).get('name', 'customer')},\n\nFollowing up on quotation {qt['number']} "
                f"({_money(qt['total_minor'], qt['currency'])}), valid until {qt.get('valid_until')}. "
                "Stock is reserved for you until then. Is there anything we can clarify?\n")
        decision = await gateway.decide("send_reminder", confidence=0.95, proposed={"to": to, "body": body},
                                        summary=f"Follow-up on {qt['number']} for {qt['customer_name']}",
                                        context={"quotation_id": qt["_id"]}, company_id=qt["company_id"])
        entry = {"day": day, "at": now(), "outcome": decision["outcome"], "to": to}
        if decision["outcome"] == "auto" and to:
            await send_email(to, f"Following up: quotation {qt['number']}", body, {"quotation_id": qt["_id"]})
            sent += 1
        else:
            entry["review_id"] = decision.get("review_id")
            queued += 1
        # mark every due day done so a late run doesn't send a burst of reminders
        await db.quotations.update_one({"_id": qt["_id"]},
                                       {"$push": {"follow_ups": {"$each": [entry] + [{"day": d, "at": now(), "outcome": "skipped"} for d in due if d != day]}}})
    return {"sent": sent, "queued_for_review": queued, "expired": expired}


jobs.register("quote_follow_ups", follow_ups, description="Customer follow-ups on open quotations (SAL-06)", hour=9, minute=0)
