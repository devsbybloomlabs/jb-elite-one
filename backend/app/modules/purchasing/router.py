"""Purchasing (PUR-01/02/05): requests, supplier RFQs with price comparison, purchase orders and approvals."""

import re
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import approvals, audit, fx, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES, from_minor
from app.core.rbac import can, require, scope_filter
from app.integrations.messaging import send_email
from app.modules.common import actor, ensure_company, get_scoped, narrow_company, out, search
from app.modules.purchasing.service import PO_OPEN as PO_OPEN_STATUSES, SupplierUpdateIn, apply_supplier_update, raise_request, steps

register(Dataset("purchase_requests", "Purchase requests", "purchase_requests", "purchasing",
                 [("number", "No."), ("company_id", "Company"), ("source", "Source"), ("status", "Status"),
                  ("needed_by", "Needed by"), ("requested_by.name", "Requested by"), ("created_at", "Created", "date")],
                 scoped=True, sort=[("created_at", -1)]))
register(Dataset("purchase_orders", "Purchase orders", "purchase_orders", "purchasing",
                 [("number", "No."), ("supplier_name", "Supplier"), ("status", "Status"), ("currency", "Currency"),
                  ("total_minor", "Total", "money"), ("committed_date", "Committed delivery"),
                  ("received_date", "Received"), ("days_late", "Days late"), ("created_at", "Created", "date")],
                 scoped=True, sort=[("created_at", -1)]))
register(Dataset("suppliers", "Suppliers", "suppliers", "purchasing",
                 [("code", "Code"), ("name", "Name"), ("country", "Country"), ("email", "Email"),
                  ("lead_time_days", "Standard lead time (days)"), ("currency", "Currency")],
                 sort=[("name", 1)]))

router = APIRouter(prefix="/purchasing", tags=["purchasing"])
PO_OPEN = list(PO_OPEN_STATUSES)  # the one definition lives in purchasing/service.PO_OPEN


async def _supplier(code: str) -> dict:
    s = await db.suppliers.find_one({"code": code})
    if not s:
        raise HTTPException(404, f"Supplier {code} not found")
    return s


# ---------- suppliers ----------

@router.get("/suppliers")
async def suppliers(user: dict = Depends(require("purchasing")), q: str | None = None):
    items = [out(s) async for s in db.suppliers.find(search(q, "code", "name", "country")).sort("name", 1)]
    open_pos: dict[str, int] = {}
    async for r in db.purchase_orders.aggregate([{"$match": {**scope_filter(user), "status": {"$in": PO_OPEN}}},
                                                 {"$group": {"_id": "$supplier_code", "n": {"$sum": 1}}}]):
        open_pos[r["_id"]] = r["n"]
    for s in items:
        s["open_pos"] = open_pos.get(s["code"], 0)
    return {"items": items, "total": len(items)}


class SupplierIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    country: str | None = Field(None, max_length=2)
    email: str | None = None
    lead_time_days: int | None = Field(None, ge=0, le=730)
    currency: str = "USD"
    company_id: str = "JBE-PH"


@router.post("/suppliers")
async def create_supplier(body: SupplierIn, user: dict = Depends(require("purchasing", "create"))):
    """OPS-9: add a supplier from the app (code is the next SUP-nnnn)."""
    ensure_company(user, body.company_id)
    if body.currency not in CURRENCIES:
        raise HTTPException(400, f"Unknown currency {body.currency}")
    if await db.suppliers.find_one({"name": {"$regex": f"^{re.escape(body.name.strip())}$", "$options": "i"}}):
        raise HTTPException(409, "A supplier with this name already exists")
    top = 0
    async for s in db.suppliers.find({"code": {"$regex": r"^SUP-\d+$"}}, {"code": 1}):
        top = max(top, int(s["code"][4:]))
    doc = {"_id": new_id("sup"), "code": f"SUP-{top + 1:04d}", "name": body.name.strip(), "country": (body.country or "").upper() or None,
           "email": body.email or None, "lead_time_days": body.lead_time_days, "currency": body.currency,
           "company_id": body.company_id, "created_at": now()}
    await db.suppliers.insert_one(doc)
    await audit.log(user, "supplier.created", "supplier", doc["_id"], after=doc, company_id=body.company_id)
    return out(doc)


@router.get("/suppliers/{code}")
async def get_supplier(code: str, user: dict = Depends(require("purchasing"))):
    s = out(await _supplier(code))
    pos = [out(p) async for p in db.purchase_orders.find({**scope_filter(user), "supplier_code": code}).sort("created_at", -1).limit(50)]
    return {**s, "purchase_orders": [{k: p[k] for k in ("id", "number", "status", "total_minor", "currency", "committed_date")} for p in pos]}


# ---------- purchase requests (PUR-01) ----------

class PrLine(BaseModel):
    sku: str
    qty: int = Field(..., gt=0, le=1_000_000)
    description: str | None = None
    location: str | None = None


class PrIn(BaseModel):
    company_id: str
    lines: list[PrLine] = Field(..., min_length=1)
    needed_by: date | None = None
    note: str | None = None


@router.get("/requests")
async def list_requests(user: dict = Depends(require("purchasing")), status: str | None = None,
                        limit: int = Query(200, le=1000)):
    f = {**scope_filter(user), **({"status": {"$in": status.split(",")}} if status else {})}
    items = [out(d) async for d in db.purchase_requests.find(f).sort("created_at", -1).limit(limit)]
    return {"items": items, "total": len(items)}


@router.post("/requests")
async def create_request(body: PrIn, user: dict = Depends(require("purchasing", "create"))):
    ensure_company(user, body.company_id)
    pr = await raise_request(company_id=body.company_id, lines=[ln.model_dump() for ln in body.lines], source="manual",
                             by=actor(user), note=body.note, requester=user,
                             needed_by=body.needed_by.isoformat() if body.needed_by else None)
    return out(pr)


@router.get("/requests/{rid}")
async def get_request(rid: str, user: dict = Depends(require("purchasing"))):
    pr = await get_scoped("purchase_requests", rid, user, "Purchase request")
    rfq = await db.supplier_rfqs.find_one({"_id": pr["rfq_id"]}) if pr.get("rfq_id") else None
    pos = [out(p) async for p in db.purchase_orders.find({"_id": {"$in": pr.get("po_ids", [])}})]
    so = await db.sales_orders.find_one({"_id": pr["source_id"]}, {"number": 1, "customer_name": 1}) \
        if pr["source"] == "sales_order" else None
    apr = await db.approvals.find_one({"_id": pr["approval_id"]}, {"status": 1, "steps": 1, "current": 1, "requester": 1}) \
        if pr.get("approval_id") else None
    # P24 (FLOW-3): Approve/Reject only for whoever the approval's current step accepts
    decide_ok = approvals.can_decide(apr, user) if apr else (pr["status"] == "submitted" and await can(user, "purchasing", "approve"))
    return {**out(pr), "rfq": out(rfq), "purchase_orders": pos, "sales_order": out(so), "approval": out(apr),
            "can_decide": pr["status"] == "submitted" and decide_ok}


class ReasonIn(BaseModel):
    comment: str = Field("", max_length=500)


class DecisionIn(BaseModel):
    approve: bool
    comment: str | None = None


@router.post("/requests/{rid}/decide")
async def decide_request(rid: str, body: DecisionIn, user: dict = Depends(require("purchasing", "approve"))):
    """PUR-05: manual request approval step (skipped when set to automatic)."""
    pr = await get_scoped("purchase_requests", rid, user, "Purchase request")
    if pr["status"] != "submitted":
        raise HTTPException(409, f"Request is {pr['status']}")
    if not body.approve and not body.comment:
        raise HTTPException(400, "Give a reason when rejecting")
    if pr.get("approval_id"):
        # OPS-19: the request page decides the same Sign-off Desk approval (one decision, never two)
        await approvals.decide(pr["approval_id"], user, body.approve, body.comment)
        return out(await db.purchase_requests.find_one({"_id": rid}))
    status = "approved" if body.approve else "rejected"  # requests raised before OPS-19 have no approval
    await db.purchase_requests.update_one({"_id": rid}, {"$set": {"status": status, "decided_by": actor(user),
                                                                  "decision_comment": body.comment, "updated_at": now()}})
    await audit.log(user, f"purchase_request.{status}", "purchase_request", rid, reason=body.comment, company_id=pr["company_id"])
    return out(await db.purchase_requests.find_one({"_id": rid}))


# ---------- supplier RFQs (PUR-02) ----------

class RfqIn(BaseModel):
    purchase_request_id: str
    supplier_codes: list[str] = Field(..., min_length=1)
    due_date: date | None = None


@router.post("/rfqs")
async def create_rfq(body: RfqIn, user: dict = Depends(require("purchasing", "create"))):
    pr = await get_scoped("purchase_requests", body.purchase_request_id, user, "Purchase request")
    if pr["status"] != "approved":
        raise HTTPException(409, "The request must be approved first")
    sups = [await _supplier(c) for c in dict.fromkeys(body.supplier_codes)]
    t = now()
    rfq = {"_id": new_id("rfq"), "number": await seq.next_number("RFQ", pr["company_id"]), "company_id": pr["company_id"],
           "purchase_request_id": pr["_id"], "lines": [{"sku": ln["sku"], "qty": ln["qty"], "description": ln["description"]}
                                                      for ln in pr["lines"]],
           "due_date": (body.due_date or local_today() + timedelta(days=5)).isoformat(),
           "suppliers": [{"supplier_code": s["code"], "name": s["name"], "email": s.get("email"),
                          "currency": s.get("currency", "USD"), "status": "requested", "quotes": [], "quoted_at": None}
                         for s in sups],
           "status": "open", "awarded_supplier": None, "created_by": actor(user), "created_at": t}
    await db.supplier_rfqs.insert_one(rfq)
    await db.purchase_requests.update_one({"_id": pr["_id"]}, {"$set": {"status": "rfq", "rfq_id": rfq["_id"], "updated_at": t}})
    items = "\n".join(f"- {ln['qty']} x {ln['sku']} {ln['description']}" for ln in rfq["lines"])
    for s in rfq["suppliers"]:
        if s["email"]:  # CSX-06: suppliers stay on email
            await send_email(s["email"], f"Request for quotation {rfq['number']}",
                             f"Please quote price and committed lead time by {rfq['due_date']}:\n{items}\n", {"rfq_id": rfq["_id"]})
    await audit.log(user, "rfq.created", "supplier_rfq", rfq["_id"], after={"suppliers": [s["supplier_code"] for s in rfq["suppliers"]]},
                    company_id=rfq["company_id"])
    return out(rfq)


@router.get("/rfqs")
async def list_rfqs(user: dict = Depends(require("purchasing")), status: str | None = None):
    f = {**scope_filter(user), **({"status": status} if status else {})}
    return {"items": [out(r) async for r in db.supplier_rfqs.find(f).sort("created_at", -1).limit(500)]}


class QuoteLine(BaseModel):
    sku: str
    unit_price_minor: int = Field(..., ge=0, le=10 ** 13)
    lead_time_days: int = Field(..., ge=0)


class SupplierQuoteIn(BaseModel):
    currency: str
    lines: list[QuoteLine] = []
    declined: bool = False
    note: str | None = None


@router.post("/rfqs/{rid}/quotes/{supplier_code}")
async def record_quote(rid: str, supplier_code: str, body: SupplierQuoteIn, user: dict = Depends(require("purchasing", "edit"))):
    """Enter a supplier's reply (from their email) so offers can be compared side by side."""
    rfq = await get_scoped("supplier_rfqs", rid, user, "RFQ")
    if rfq["status"] != "open":
        raise HTTPException(409, "RFQ is closed")
    if body.currency not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    sup = next((s for s in rfq["suppliers"] if s["supplier_code"] == supplier_code), None)
    if not sup:
        raise HTTPException(404, "Supplier is not on this RFQ")
    skus = {ln["sku"] for ln in rfq["lines"]}
    if not body.declined and {ln.sku for ln in body.lines} - skus:
        raise HTTPException(400, "Quote includes SKUs that aren't on the RFQ")
    sup.update(status="declined" if body.declined else "quoted", currency=body.currency, note=body.note,
               quotes=[ln.model_dump() for ln in body.lines], quoted_at=now(), entered_by=actor(user))
    await db.supplier_rfqs.replace_one({"_id": rid}, rfq)
    await audit.log(user, "rfq.quote_recorded", "supplier_rfq", rid, after={"supplier": supplier_code, "lines": sup["quotes"]},
                    company_id=rfq["company_id"])
    return out(rfq)


@router.get("/rfqs/{rid}")
async def get_rfq(rid: str, user: dict = Depends(require("purchasing"))):
    """Side-by-side comparison: each supplier's price per line, converted to PHP at the BSP rate."""
    rfq = await get_scoped("supplier_rfqs", rid, user, "RFQ")
    qty = {ln["sku"]: ln["qty"] for ln in rfq["lines"]}
    rows = {ln["sku"]: {"sku": ln["sku"], "description": ln["description"], "qty": ln["qty"], "offers": {}} for ln in rfq["lines"]}
    totals = []
    for s in rfq["suppliers"]:
        if s["status"] != "quoted":
            continue
        total_php = 0
        complete = True
        for sku in qty:
            q = next((x for x in s["quotes"] if x["sku"] == sku), None)
            if not q:
                complete = False
                continue
            php = (await fx.convert(q["unit_price_minor"], s["currency"], "PHP"))["amount_minor"]
            rows[sku]["offers"][s["supplier_code"]] = {**q, "currency": s["currency"], "unit_price_php_minor": php}
            total_php += php * qty[sku]
        totals.append({"supplier_code": s["supplier_code"], "name": s["name"], "total_php_minor": total_php,
                       "complete": complete,
                       "max_lead_time_days": max([x["lead_time_days"] for x in s["quotes"]] or [0])})
    for r in rows.values():
        if r["offers"]:
            best = min(r["offers"].items(), key=lambda kv: kv[1]["unit_price_php_minor"])[0]
            fastest = min(r["offers"].items(), key=lambda kv: kv[1]["lead_time_days"])[0]
            r["best_price"], r["fastest"] = best, fastest
    complete = [t for t in totals if t["complete"]]
    rec = min(complete, key=lambda t: t["total_php_minor"])["supplier_code"] if complete else None
    pr = await db.purchase_requests.find_one({"_id": rfq.get("purchase_request_id")}, {"source": 1, "source_id": 1, "number": 1})
    so = await db.sales_orders.find_one({"_id": pr["source_id"]}, {"number": 1}) if pr and pr.get("source") == "sales_order" else None
    return {**out(rfq), "comparison": list(rows.values()), "totals": totals, "recommended": rec, "sales_order": out(so),
            "purchase_request_number": (pr or {}).get("number")}  # OPS-26: the subtitle names the request


class AwardIn(BaseModel):
    supplier_code: str
    location: str | None = None
    reason: str | None = None


@router.post("/rfqs/{rid}/cancel")
async def cancel_rfq(rid: str, body: ReasonIn, user: dict = Depends(require("purchasing", "create"))):
    """P25 (FLOW2-3): close an open RFQ (every supplier declined, the need changed); its request goes back to approved."""
    rfq = await get_scoped("supplier_rfqs", rid, user, "RFQ")
    if not (body.comment or "").strip():
        raise HTTPException(400, "Give a reason")
    res = await db.supplier_rfqs.update_one({"_id": rid, "status": "open"},
                                            {"$set": {"status": "cancelled", "cancel_reason": body.comment.strip(), "updated_at": now()}})
    if not res.modified_count:
        raise HTTPException(409, f"RFQ is {rfq['status']}")
    await db.purchase_requests.update_one({"_id": rfq["purchase_request_id"], "status": "rfq"},
                                          {"$set": {"status": "approved", "updated_at": now()}, "$unset": {"rfq_id": ""}})
    await audit.log(user, "rfq.cancelled", "supplier_rfq", rid, reason=body.comment, company_id=rfq["company_id"])
    return out(await db.supplier_rfqs.find_one({"_id": rid}))


@router.post("/rfqs/{rid}/award")
async def award(rid: str, body: AwardIn, user: dict = Depends(require("purchasing", "create"))):
    rfq = await get_scoped("supplier_rfqs", rid, user, "RFQ")
    if rfq["status"] != "open":
        raise HTTPException(409, "RFQ already awarded")
    sup = next((s for s in rfq["suppliers"] if s["supplier_code"] == body.supplier_code and s["status"] == "quoted"), None)
    if not sup:
        raise HTTPException(400, "That supplier hasn't quoted")
    missing = {ln["sku"] for ln in rfq["lines"]} - {q["sku"] for q in sup["quotes"]}
    if missing:
        raise HTTPException(400, f"Supplier didn't quote {', '.join(sorted(missing))}")
    by_sku = {q["sku"]: q for q in sup["quotes"]}
    lines = [{"sku": ln["sku"], "description": ln["description"], "qty": ln["qty"],
              "unit_price_minor": by_sku[ln["sku"]]["unit_price_minor"], "lead_time_days": by_sku[ln["sku"]]["lead_time_days"]}
             for ln in rfq["lines"]]
    pr = await db.purchase_requests.find_one({"_id": rfq["purchase_request_id"]})
    po = await _create_po(company_id=rfq["company_id"], supplier=await _supplier(body.supplier_code), currency=sup["currency"],
                          lines=lines, pr=pr, rfq_id=rid, location=body.location, user=user)
    await db.supplier_rfqs.update_one({"_id": rid}, {"$set": {"status": "awarded", "awarded_supplier": body.supplier_code,
                                                              "award_reason": body.reason, "po_id": po["_id"]}})
    await audit.log(user, "rfq.awarded", "supplier_rfq", rid, after={"supplier": body.supplier_code, "po": po["number"]},
                    reason=body.reason, company_id=rfq["company_id"])
    return out(po)


# ---------- purchase orders (PUR-01/03/05) ----------

async def _default_location(company_id: str) -> str | None:
    loc = await db.locations.find_one({"company_id": company_id}, sort=[("_id", 1)])
    return loc["_id"] if loc else None


async def _create_po(*, company_id: str, supplier: dict, currency: str, lines: list[dict], pr: dict | None,
                     rfq_id: str | None, location: str | None, user: dict) -> dict:
    loc = location or await _default_location(company_id)
    t = now()
    for ln in lines:
        ln["line_total_minor"] = ln["unit_price_minor"] * ln["qty"]
        ln["received_qty"] = 0
        ln["location"] = ln.get("location") or loc
        lt = ln.get("lead_time_days") or supplier.get("lead_time_days") or 30
        ln["lead_time_days"] = lt
        ln["committed_date"] = (local_today() + timedelta(days=lt)).isoformat()
    so_ids = [pr["source_id"]] if pr and pr.get("source") == "sales_order" else []
    po = {"_id": new_id("po"), "number": await seq.next_number("PO", company_id), "company_id": company_id,
          "supplier_code": supplier["code"], "supplier_name": supplier["name"], "supplier_email": supplier.get("email"),
          "currency": currency, "lines": lines, "total_minor": sum(ln["line_total_minor"] for ln in lines),
          "committed_date": max(ln["committed_date"] for ln in lines), "original_committed_date": None,
          "status": "draft", "approval_id": None, "purchase_request_id": pr["_id"] if pr else None, "rfq_id": rfq_id,
          "sales_order_ids": so_ids, "supplier_updates": [], "receipt_ids": [], "invoice_ids": [],
          "received_date": None, "days_late": None, "created_by": actor(user), "created_at": t, "updated_at": t}
    po["original_committed_date"] = po["committed_date"]
    await db.purchase_orders.insert_one(po)
    if pr:
        await db.purchase_requests.update_one({"_id": pr["_id"]}, {"$set": {"status": "ordered", "updated_at": t},
                                                                   "$push": {"po_ids": po["_id"]}})
        if pr.get("source") == "sales_order":
            from app.modules.logistics.orders import add_event
            await add_event(pr["source_id"], "procurement", f"{po['number']} raised with {supplier['name']}, due {po['committed_date']}")
    await audit.log(user, "purchase_order.created", "purchase_order", po["_id"],
                    after={"number": po["number"], "supplier": supplier["code"], "total_minor": po["total_minor"]}, company_id=company_id)
    return po


class PoLine(BaseModel):
    sku: str
    qty: int = Field(..., gt=0, le=1_000_000)
    unit_price_minor: int = Field(..., ge=0, le=10 ** 13)
    description: str | None = None
    lead_time_days: int | None = None
    location: str | None = None


class PoIn(BaseModel):
    supplier_code: str
    company_id: str
    currency: str
    lines: list[PoLine] = Field(..., min_length=1)
    purchase_request_id: str | None = None
    location: str | None = None


@router.post("/orders")
async def create_po(body: PoIn, user: dict = Depends(require("purchasing", "create"))):
    """Direct PO (no RFQ). Above the configured amount an RFQ is required first (PUR-05)."""
    ensure_company(user, body.company_id)
    if body.currency not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    pr = None
    if body.purchase_request_id:
        pr = await get_scoped("purchase_requests", body.purchase_request_id, user, "Purchase request")
        if pr["status"] != "approved":
            raise HTTPException(409, "The request must be approved (and not already ordered)")
    total = sum(ln.unit_price_minor * ln.qty for ln in body.lines)
    php = (await fx.convert(total, body.currency, "PHP"))["amount_minor"]
    limit = (await steps()).get("rfq_required_above_php")
    if limit and php > limit * 100:
        raise HTTPException(409, f"Orders above PHP {limit:,} need a supplier RFQ first")
    lines = []
    for ln in body.lines:
        d = ln.model_dump()
        if not d["description"]:
            item = await db.inventory_items.find_one({"sku": ln.sku}, {"description": 1})
            d["description"] = (item or {}).get("description") or ln.sku
        lines.append(d)
    po = await _create_po(company_id=body.company_id, supplier=await _supplier(body.supplier_code), currency=body.currency,
                          lines=lines, pr=pr, rfq_id=None, location=body.location, user=user)
    return out(po)


@router.get("/orders")
async def list_pos(user: dict = Depends(require("purchasing")), status: str | None = None, q: str | None = None,
                   supplier_code: str | None = None, late: bool = False, company_id: str | None = None,
                   limit: int = Query(200, le=1000)):
    """`late` (past the supplier's committed date) and `company_id` let Command Deck tiles open exactly what they
    count (P21 D). `total` counts every match."""
    f = narrow_company(user, {**scope_filter(user), **search(q, "number", "supplier_name")}, company_id)
    if status:
        f["status"] = {"$in": status.split(",")}
    if supplier_code:
        f["supplier_code"] = supplier_code
    if late:
        f["committed_date"] = {"$lt": local_today().isoformat()}
    items = [out(d) async for d in db.purchase_orders.find(f).sort("created_at", -1).limit(limit)]
    today = local_today()
    for it in items:  # P28 (FLOW4-11): days_late is set at receipt; an open PO past its committed date shows it now
        if it.get("days_late") is None and it.get("status") in PO_OPEN_STATUSES and it.get("committed_date"):
            it["days_late"] = max((today - date.fromisoformat(it["committed_date"])).days, 0)
    return {"items": items, "total": await db.purchase_orders.count_documents(f)}


@router.get("/orders/{pid}")
async def get_po(pid: str, user: dict = Depends(require("purchasing"))):
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    receipts = [out(r) async for r in db.goods_receipts.find({"po_id": pid}).sort("received_at", 1)]
    invoices = [out(i) async for i in db.supplier_invoices.find({"po_id": pid}).sort("created_at", 1)]
    approval = await db.approvals.find_one({"_id": po["approval_id"]}) if po.get("approval_id") else None
    pr = await db.purchase_requests.find_one({"_id": po["purchase_request_id"]}, {"number": 1}) if po.get("purchase_request_id") else None
    return {**out(po), "receipts": receipts, "invoices": invoices, "approval": out(approval),
            "purchase_request_number": (pr or {}).get("number")}


async def _send_po(po: dict, by: dict | None):
    if po.get("supplier_email"):
        items = "\n".join(f"- {ln['qty']} x {ln['sku']} {ln['description']} by {ln['committed_date']}" for ln in po["lines"])
        await send_email(po["supplier_email"], f"Purchase order {po['number']}",
                         f"Please confirm purchase order {po['number']}:\n{items}\n"
                         f"Total {po['currency']} {from_minor(po['total_minor'], po['currency']):,.2f}\n", {"po_id": po["_id"]})
    await db.purchase_orders.update_one({"_id": po["_id"]}, {"$set": {"status": "sent", "sent_at": now(), "updated_at": now()}})
    await audit.log(by, "purchase_order.sent", "purchase_order", po["_id"], company_id=po["company_id"],
                    actor_type="user" if by else "system")


async def _after_approved(po: dict, by: dict | None):
    await db.purchase_orders.update_one({"_id": po["_id"]}, {"$set": {"status": "approved", "approved_at": now()}})
    if (await steps()).get("send_po") == "auto":
        await _send_po(po, by)


@router.post("/orders/{pid}/submit")
async def submit_po(pid: str, user: dict = Depends(require("purchasing", "edit"))):
    """PUR-05: goes through the authority matrix unless PO approval is set to automatic."""
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    if po["status"] != "draft":
        raise HTTPException(409, f"PO is {po['status']}")
    if (await steps()).get("po_approval") == "auto":
        await audit.log(user, "purchase_order.auto_approved", "purchase_order", pid, company_id=po["company_id"])
        await _after_approved(po, user)
    else:
        apr = await approvals.request(doc_type="purchase", doc_id=pid, amount_minor=po["total_minor"], currency=po["currency"],
                                      requester=user, title=f"{po['number']} {po['supplier_name']}", company_id=po["company_id"],
                                      link=f"/purchasing/orders/{pid}")
        await db.purchase_orders.update_one({"_id": pid}, {"$set": {"status": "pending_approval", "approval_id": apr["_id"],
                                                                    "updated_at": now()}})
        if apr["status"] == "approved":
            await _after_approved(po, user)
    return out(await db.purchase_orders.find_one({"_id": pid}))


@approvals.on_decided("purchase")
async def _on_purchase(apr: dict):
    po = await db.purchase_orders.find_one({"_id": apr["doc_id"]})
    if not po or po["status"] != "pending_approval":
        return
    if apr["status"] == "approved":
        await _after_approved(po, None)
    else:
        await db.purchase_orders.update_one({"_id": po["_id"]}, {"$set": {"status": "draft", "approval_id": None,
                                                                          "rejected_note": apr["steps"][apr["current"]].get("comment")}})


@router.post("/orders/{pid}/send")
async def send_po(pid: str, user: dict = Depends(require("purchasing", "edit"))):
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    if po["status"] != "approved":
        raise HTTPException(409, "Only an approved PO can be sent")
    await _send_po(po, user)
    return out(await db.purchase_orders.find_one({"_id": pid}))





@router.post("/orders/{pid}/supplier-update")
async def supplier_update(pid: str, body: SupplierUpdateIn, user: dict = Depends(require("purchasing", "edit"))):
    """Record a supplier commitment from their email (CSX-06 reads these automatically in a later phase).
    A new committed date moves the customer's ETA and releases the LOG-04 status hold."""
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    return out(await apply_supplier_update(po, body, user))





@router.post("/orders/{pid}/cancel")
async def cancel_po(pid: str, body: DecisionIn, user: dict = Depends(require("purchasing", "approve"))):
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    if po["status"] not in ("draft", "pending_approval", "approved", "sent"):
        raise HTTPException(409, f"PO is {po['status']}")
    if not body.comment:
        raise HTTPException(400, "Give a reason")
    res = await db.purchase_orders.update_one({"_id": pid, "status": po["status"]},
                                              {"$set": {"status": "cancelled", "cancel_reason": body.comment}})
    if not res.modified_count:
        raise HTTPException(409, "The purchase order changed meanwhile; reload it")
    if po["status"] == "pending_approval":
        await approvals.withdraw(pid, user, "purchase order cancelled")
    # P25 (FLOW2-3): the request it came from can be ordered again when no other PO of it is still open
    if po.get("purchase_request_id") and not await db.purchase_orders.find_one(
            {"purchase_request_id": po["purchase_request_id"], "_id": {"$ne": pid}, "status": {"$in": list(PO_OPEN)}}, {"_id": 1}):
        await db.purchase_requests.update_one({"_id": po["purchase_request_id"], "status": "ordered"},
                                              {"$set": {"status": "approved", "updated_at": now()}, "$unset": {"rfq_id": ""}})
    await audit.log(user, "purchase_order.cancelled", "purchase_order", pid, reason=body.comment, company_id=po["company_id"])
    return out(await db.purchase_orders.find_one({"_id": pid}))
