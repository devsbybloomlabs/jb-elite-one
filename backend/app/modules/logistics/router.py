"""Logistics (LOG-02..08): order tracking, shipments, shipping status, proof of delivery, payments, updates and delays."""

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.core import audit, files, fx, jobs, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES, from_minor, to_minor
from app.core.notifications import notify
from app.core.rbac import can, require, scope_filter
from app.core.auth import current_user
from app.modules.common import actor, get_scoped, narrow_company, out, search
from app.modules.inventory import stock
from app.modules.logistics.orders import (DONE_SO, FULFILLED_SO, add_event, close_if_settled, order_payments, assess_risk, change_committed_date, customer_update,
                                          refresh_allocation, set_status)
from app.rules import get

register(Dataset("sales_orders", "Sales orders", "sales_orders", "logistics",
                 [("number", "No."), ("customer_name", "Customer"), ("customer_po", "Customer PO"), ("status", "Status"),
                  ("currency", "Currency"), ("total_minor", "Total", "money"), ("committed_date", "Committed delivery"),
                  ("delivered_date", "Delivered"), ("delayed", "Delayed"), ("created_at", "Created", "date")],
                 scoped=True, sort=[("created_at", -1)]))
register(Dataset("shipments", "Shipments", "shipments", "logistics",
                 [("number", "No."), ("so_number", "Order"), ("customer_name", "Customer"), ("carrier", "Carrier"),
                  ("mode", "Mode"), ("tracking_no", "Tracking"), ("status", "Status"), ("committed_date", "Committed"),
                  ("dispatched_date", "Dispatched"), ("delivered_date", "Delivered")],
                 scoped=True, sort=[("created_at", -1)]))
register(Dataset("payments", "Payments received", "payments", "logistics",
                 [("received_date", "Received"), ("so_number", "Order"), ("customer_name", "Customer"), ("invoice_no", "Invoice"),
                  ("method", "Method"), ("currency", "Currency"), ("amount_minor", "Amount", "money"),
                  ("php_equivalent_minor", "PHP equivalent"), ("bank_reference", "Bank reference")],
                 scoped=True, sort=[("received_date", -1)]))

router = APIRouter(prefix="/logistics", tags=["logistics"])
SHIP_STATUSES = ["booked", "in_transit", "at_port", "customs", "out_for_delivery", "delivered", "exception"]
DONE = DONE_SO



def _iso_date(v: str | None, field: str) -> str:
    if not v:
        return local_today().isoformat()
    try:
        d = date.fromisoformat(v)
    except ValueError:
        raise HTTPException(400, f"{field} must be a date like 2026-12-31")
    if d > local_today():
        raise HTTPException(400, f"{field} can't be in the future")
    return d.isoformat()


# ---------- orders (LOG-02/03) ----------

@router.get("/orders")
async def list_orders(user: dict = Depends(require("logistics")), q: str | None = None, status: str | None = None,
                      delayed: bool | None = None, created_from: date | None = None, late: bool = False,
                      booked: bool = False, po_from: date | None = None, po_to: date | None = None,
                      company_id: str | None = None, limit: int = Query(300, le=1000)):
    """Command Deck tiles open this list filtered to exactly what they count (SVC-02, P21 D): `created_from` (bookings
    this month by entry date), `late` (committed date passed), `booked` with `po_from`/`po_to` (bookings: customer POs
    dated in the period, cancelled left out) and `company_id`. `total` counts every match, not just the rows returned."""
    f = narrow_company(user, {**scope_filter(user), **search(q, "number", "customer_name", "customer_po")}, company_id)
    if created_from:  # Command Deck's "Sales this month" opens the orders it counted (SVC-02)
        from app.core.dates import utc_midnight
        f["created_at"] = {"$gte": utc_midnight(created_from)}
    if status:
        f["status"] = {"$in": status.split(",")}
    if booked:
        f.setdefault("status", {})["$ne"] = "cancelled"
    if po_from or po_to:
        f["po_date"] = {**({"$gte": po_from.isoformat()} if po_from else {}), **({"$lte": po_to.isoformat()} if po_to else {})}
    if delayed is not None:
        f["delayed"] = delayed
    if late:
        f["committed_date"] = {"$lt": local_today().isoformat()}
    items = [out(d) async for d in db.sales_orders.find(f, {"events": 0}).sort("created_at", -1).limit(limit)]
    return {"items": items, "total": await db.sales_orders.count_documents(f)}


@router.get("/orders/{sid}")
async def get_order(sid: str, user: dict = Depends(require("logistics"))):
    """End-to-end view: quotation, customer PO, procurement, receipts, shipments, delivery and payment."""
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    if so["status"] not in DONE:
        so = await refresh_allocation(so)
    prs = [out(p) async for p in db.purchase_requests.find({"_id": {"$in": so.get("purchase_request_ids", [])}})]
    pos = [out(p) async for p in db.purchase_orders.find({"sales_order_ids": sid}, {"supplier_email": 0})]
    ships = [out(s) async for s in db.shipments.find({"so_id": sid}).sort("created_at", 1)]
    pays, paid = await order_payments(so)  # P28 (FLOW4-4): wires logged here plus Treasury receipts on its invoices
    shipped_all = all(ln.get("shipped_qty", 0) >= ln["qty"] for ln in so["lines"])
    is_paid = paid >= so["total_minor"]
    milestones = [
        {"key": "po", "label": "Customer PO", "done": True, "date": so["po_date"]},
        {"key": "stock", "label": "Stock reserved", "done": not any(ln["shortfall"] for ln in so["lines"]), "date": None},
        {"key": "shipped", "label": "Shipped", "done": shipped_all,
         "date": ships[-1].get("dispatched_date") if shipped_all and ships else None},
        {"key": "delivered", "label": "Delivered", "done": so["status"] in FULFILLED_SO, "date": so.get("delivered_date")},
        {"key": "paid", "label": "Paid", "done": is_paid, "date": pays[-1]["received_date"] if is_paid and pays else None},
    ]
    return {**out(so), "purchase_requests": prs, "purchase_orders": pos, "shipments": ships, "payments": pays,
            "paid_minor": paid, "milestones": milestones,
            "events": sorted(so.get("events", []), key=lambda e: e["at"], reverse=True)}


class CommitIn(BaseModel):
    committed_date: date
    reason: str = Field(..., min_length=3)


@router.post("/orders/{sid}/commit-date")
async def change_commit(sid: str, body: CommitIn, user: dict = Depends(require("logistics", "edit"))):
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    return out(await change_committed_date(so, body.committed_date, reason=body.reason, by=actor(user), audit_by=user))


class CancelOrderIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/orders/{sid}/cancel")
async def cancel_order(sid: str, body: CancelOrderIn, user: dict = Depends(require("logistics", "approve"))):
    """P25 (FLOW2-2): cancel an order before anything shipped or was billed (a wrong PO number, a cancelled customer
    order). Its stock goes back, open purchase requests raised for it are cancelled, and sales is told."""
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    if so["status"] in DONE_SO:
        raise HTTPException(409, f"Order is {so['status']}")
    if await db.shipments.find_one({"so_id": sid, "status": {"$ne": "cancelled"}}, {"_id": 1}) or so.get("payment_ids"):
        raise HTTPException(409, "Something already shipped or was paid on this order. Close those first.")
    if await db.invoices.find_one({"so_id": sid, "status": {"$nin": ["void", "cancelled", "draft"]}}, {"_id": 1}):
        raise HTTPException(409, "Treasury has invoiced this order. Ask them to void the invoice first.")
    res = await db.sales_orders.update_one({"_id": sid, "status": so["status"]},
                                           {"$set": {"status": "cancelled", "cancel_reason": body.reason.strip(),
                                                     "cancelled_at": now(), "cancelled_by": actor(user), "updated_at": now()}})
    if not res.modified_count:
        raise HTTPException(409, "The order changed meanwhile; reload it")
    released = await stock.release(so.get("reservation_ref") or so.get("quotation_id") or sid, by=actor(user), reason="order_cancelled")
    from app.core import approvals
    for pr_id in so.get("purchase_request_ids") or []:
        r = await db.purchase_requests.update_one({"_id": pr_id, "status": {"$in": ["submitted", "approved", "rfq"]}},
                                                  {"$set": {"status": "cancelled", "updated_at": now(),
                                                            "cancel_reason": f"Order {so['number']} cancelled"}})
        if r.modified_count:
            await approvals.withdraw(pr_id, user, "sales order cancelled")
    await db.invoices.update_many({"so_id": sid, "status": "draft"}, {"$set": {"status": "void", "balance_minor": 0}})
    await add_event(sid, "status", f"Cancelled: {body.reason.strip()}", actor(user))
    await audit.log(user, "sales_order.cancelled", "sales_order", sid, before={"status": so["status"]},
                    after={"status": "cancelled", "released_units": released}, reason=body.reason, company_id=so["company_id"])
    owner = await db.quotations.find_one({"_id": so.get("quotation_id")}, {"created_by": 1}) or {}
    await notify(title=f"Sales order {so['number']} cancelled", body=f"{so['customer_name']}: {body.reason.strip()}",
                 user_ids=[(owner.get("created_by") or {}).get("id")] if (owner.get("created_by") or {}).get("id") else None,
                 roles=["purchasing_manager"] if so.get("purchase_request_ids") else None,
                 link=f"/logistics/orders/{sid}", entity="sales_order", entity_id=sid)
    return out(await db.sales_orders.find_one({"_id": sid}))


# ---------- customer updates (LOG-04) ----------




@router.post("/orders/{sid}/customer-update")
async def send_update_now(sid: str, user: dict = Depends(require("logistics", "edit"))):
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    return await customer_update(so, "sent manually", actor(user))





async def customer_updates_job() -> dict:
    days = await get("customer_update_interval_days", 5)
    cutoff = now() - timedelta(days=days)
    n = 0
    async for so in db.sales_orders.find({"status": {"$nin": list(DONE)}}):
        last = so.get("last_customer_update_at") or so["created_at"]
        if last <= cutoff:
            await customer_update(so, f"{days}-day update")
            n += 1
    return {"updates": n}


# ---------- delays (LOG-03/05) ----------

async def delay_check() -> dict:
    today = local_today().isoformat()
    late_orders = late_pos = at_risk = 0
    async for po in db.purchase_orders.find({"status": {"$in": ["approved", "sent", "partially_received"]},
                                             "committed_date": {"$lt": today}, "delay_alerted": {"$ne": True}}):
        late_pos += 1
        await notify(title=f"Supplier missed {po['number']} commitment ({po['committed_date']})",
                     body=f"{po['supplier_name']} has not delivered everything", tier="urgent",
                     roles=["purchasing_manager", "logistics_manager"], link=f"/purchasing/orders/{po['_id']}",
                     entity="purchase_order", entity_id=po["_id"])
        await db.purchase_orders.update_one({"_id": po["_id"]}, {"$set": {"delay_alerted": True}})
        for so_id in po.get("sales_order_ids", []):
            await add_event(so_id, "delay", f"Supplier missed its {po['committed_date']} commitment on {po['number']}")
    # orders with items still short whose supplier date now lands after the date promised to the customer
    async for so in db.sales_orders.find({"status": {"$nin": list(DONE)}}, {"_id": 1}):
        at_risk += await assess_risk(so["_id"])
    async for so in db.sales_orders.find({"status": {"$nin": list(DONE)}, "committed_date": {"$lt": today},
                                          "delay_alerted": {"$ne": True}}):
        late_orders += 1
        await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"delayed": True, "delay_alerted": True}})
        await notify(title=f"Order {so['number']} is past its committed date", body=f"{so['customer_name']}, due {so['committed_date']}",
                     tier="urgent", roles=["logistics_manager", "sales_manager"], link=f"/logistics/orders/{so['_id']}",
                     entity="sales_order", entity_id=so["_id"])
        await add_event(so["_id"], "delay", f"Past committed date {so['committed_date']}")
    await db.shipments.update_many({"status": {"$ne": "delivered"}, "committed_date": {"$lt": today}}, {"$set": {"delayed": True}})
    return {"late_orders": late_orders, "missed_supplier_commitments": late_pos, "at_risk": at_risk}


jobs.register("customer_updates", customer_updates_job, description="Customer order updates every 5 days (LOG-04)", hour=10, minute=0)
jobs.register("delay_check", delay_check, description="Delayed orders and missed supplier commitments (LOG-03/05)", minute=45)


# ---------- shipments (LOG-06/08) ----------

class ShipLine(BaseModel):
    sku: str
    qty: int = Field(..., gt=0)


class ShipmentIn(BaseModel):
    carrier: str | None = None
    mode: str = "courier"
    tracking_no: str | None = None
    committed_date: date | None = None
    lines: list[ShipLine] | None = None


@router.post("/orders/{sid}/shipments")
async def dispatch(sid: str, body: ShipmentIn, user: dict = Depends(require("logistics", "edit"))):
    """Dispatch reserved stock to the customer. Stock leaves the warehouse here."""
    so = await refresh_allocation(await get_scoped("sales_orders", sid, user, "Sales order"))
    if so["status"] in DONE:
        raise HTTPException(409, f"Order is {so['status']}")
    want = {ln.sku: ln.qty for ln in body.lines} if body.lines else {ln["sku"]: ln["reserved_qty"] for ln in so["lines"]}
    by = actor(user)
    ship_id = new_id("shp")
    lines = []
    for ln in so["lines"]:
        qty = want.get(ln["sku"], 0)
        if not qty:
            continue
        if qty > ln["reserved_qty"]:
            raise HTTPException(409, f"{ln['sku']}: only {ln['reserved_qty']} reserved for this order")
        issued = await stock.consume(so["reservation_ref"], ln["sku"], qty, by=by, ref_type="shipment", ship_ref=ship_id)
        ln["shipped_qty"] = ln.get("shipped_qty", 0) + issued
        lines.append({"sku": ln["sku"], "description": ln["description"], "qty": issued})
    if not lines:
        raise HTTPException(409, "Nothing reserved to ship yet")
    t = now()
    ship = {"_id": ship_id, "number": await seq.next_number("SHP", so["company_id"]), "so_id": sid, "so_number": so["number"],
            "company_id": so["company_id"], "customer_name": so["customer_name"], "carrier": body.carrier, "mode": body.mode,
            "tracking_no": body.tracking_no, "lines": lines,
            "committed_date": (body.committed_date.isoformat() if body.committed_date else so["committed_date"]),
            "dispatched_date": local_today().isoformat(), "delivered_date": None, "status": "in_transit",
            "status_history": [{"at": t, "status": "in_transit", "note": "Dispatched", "by": by}], "documents": [], "pod": None,
            "delayed": False, "created_by": by, "created_at": t}
    await db.shipments.insert_one(ship)
    all_shipped = all(ln.get("shipped_qty", 0) >= ln["qty"] for ln in so["lines"])
    await db.sales_orders.update_one({"_id": sid}, {"$set": {"lines": so["lines"]}, "$push": {"shipment_ids": ship_id}})
    await audit.log(user, "shipment.dispatched", "sales_order", sid, after={"shipment": ship["number"], "lines": lines},
                    company_id=so["company_id"])
    await set_status(sid, "shipped" if all_shipped else "partially_shipped",
                      f"{ship['number']} dispatched via {body.carrier or body.mode}", by)
    return out(ship)


class StatusIn(BaseModel):
    status: str
    note: str | None = None
    location: str | None = None


@router.post("/shipments/{shid}/status")
async def shipping_status(shid: str, body: StatusIn, user: dict = Depends(require("logistics", "edit"))):
    """LOG-08: shipping-line status entered by hand."""
    ship = await get_scoped("shipments", shid, user, "Shipment")
    if body.status not in SHIP_STATUSES:
        raise HTTPException(400, f"status must be one of {SHIP_STATUSES}")
    if body.status == "delivered":
        raise HTTPException(400, "Upload the proof of delivery to mark it delivered")
    if ship["status"] in ("delivered", "cancelled"):
        raise HTTPException(409, f"Already {ship['status']}")
    entry = {"at": now(), "status": body.status, "note": body.note, "location": body.location, "by": actor(user)}
    await db.shipments.update_one({"_id": shid}, {"$set": {"status": body.status}, "$push": {"status_history": entry}})
    await add_event(ship["so_id"], "shipping", f"{ship['number']}: {body.status.replace('_', ' ')}"
                    + (f" ({body.note})" if body.note else ""), actor(user))
    so = await db.sales_orders.find_one({"_id": ship["so_id"]})
    await customer_update(so, "shipping status change", actor(user))
    await audit.log(user, "shipment.status", "shipment", shid, before={"status": ship["status"]}, after=entry,
                    company_id=ship["company_id"])
    return out(await db.shipments.find_one({"_id": shid}))


@router.post("/shipments/{shid}/pod")
async def proof_of_delivery(shid: str, file: UploadFile = File(...), received_by: str = Form(...),
                            delivered_date: str | None = Form(None), user: dict = Depends(require("logistics", "edit"))):
    """LOG-06: proof of delivery stored with the order; marks the shipment delivered."""
    ship = await get_scoped("shipments", shid, user, "Shipment")
    if ship["status"] in ("delivered", "cancelled"):
        raise HTTPException(409, f"Already {ship['status']}")
    ddate = _iso_date(delivered_date, "Delivered on")
    ref = await files.save(file, user=user, module="logistics", entity="shipment", entity_id=shid, kind="pod",
                           company_id=ship["company_id"])
    entry = {"at": now(), "status": "delivered", "note": f"Received by {received_by}", "by": actor(user)}
    await db.shipments.update_one({"_id": shid}, {"$set": {"status": "delivered", "delivered_date": ddate, "delayed": False,
                                                           "pod": {**ref, "received_by": received_by}},
                                                  "$push": {"status_history": entry}})
    so = await db.sales_orders.find_one({"_id": ship["so_id"]})
    others = await db.shipments.count_documents({"so_id": so["_id"], "status": {"$nin": ["delivered", "cancelled"]}})
    if not others and all(ln.get("shipped_qty", 0) >= ln["qty"] for ln in so["lines"]):
        await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"delivered_date": ddate, "delayed": False}})
        await set_status(so["_id"], "delivered", f"Delivered, received by {received_by} (POD on file)", actor(user))
        from app.modules.finance import hooks  # FIN-01 delivery milestone + cost of sales
        await hooks.so_delivered(so["_id"], actor(user), ddate)
        if so.get("opportunity_id"):
            await db.opportunities.update_one({"_id": so["opportunity_id"]}, {"$set": {"delivered": True}})
    else:
        await add_event(so["_id"], "delivery", f"{ship['number']} delivered, received by {received_by}", actor(user))
    await audit.log(user, "shipment.delivered", "shipment", shid, after={"pod": ref["id"], "received_by": received_by},
                    company_id=ship["company_id"])
    return out(await db.shipments.find_one({"_id": shid}))


class CancelShipmentIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=300)


@router.post("/shipments/{shid}/cancel")
async def cancel_shipment(shid: str, body: CancelShipmentIn, user: dict = Depends(require("logistics", "approve"))):
    """P28 (FLOW4-12): a dispatch made in error (wrong quantity or order) is cancelled before its proof of delivery: the
    units go back on the shelf and are reserved for the order again, the order's shipped quantities and status follow."""
    ship = await get_scoped("shipments", shid, user, "Shipment")
    res = await db.shipments.update_one({"_id": shid, "status": {"$nin": ["delivered", "cancelled"]}}, {
        "$set": {"status": "cancelled", "cancelled_at": now(), "cancel_reason": body.reason.strip()},
        "$push": {"status_history": {"at": now(), "status": "cancelled", "note": body.reason.strip(), "by": actor(user)}}})
    if not res.modified_count:
        raise HTTPException(409, f"A {ship['status'].replace('_', ' ')} shipment can't be cancelled; record a return instead")
    by = actor(user)
    so = await db.sales_orders.find_one({"_id": ship["so_id"]})
    for ln in ship["lines"]:
        back = {}
        async for mv in db.stock_movements.find({"ref_id": shid, "kind": "issue", "sku": ln["sku"]}):
            back[mv["location"]] = back.get(mv["location"], 0) + abs(mv["qty"])
        for loc, qty in back.items():
            await stock.move("adjustment", ln["sku"], loc, qty, by=by, ref_type="shipment_cancelled", ref_id=shid,
                             note=f"{ship['number']} cancelled")
        if back:
            await stock.reserve(ln["sku"], sum(back.values()), company_id=so["company_id"], ref_type="sales_order",
                                ref_id=so["reservation_ref"], by=by, hold_days=0)
        for sl in so["lines"]:
            if sl["sku"] == ln["sku"]:
                sl["shipped_qty"] = max(0, sl.get("shipped_qty", 0) - ln["qty"])
    remaining = await db.shipments.count_documents({"so_id": so["_id"], "status": {"$ne": "cancelled"}})
    await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"lines": so["lines"]}})
    so = await refresh_allocation(await db.sales_orders.find_one({"_id": so["_id"]}))
    any_shipped = any(ln.get("shipped_qty", 0) for ln in so["lines"])
    status = ("partially_shipped" if remaining and any_shipped else "ready" if not any(ln["shortfall"] for ln in so["lines"])
              else "awaiting_stock")
    if so["status"] in ("shipped", "partially_shipped", "ready", "awaiting_stock"):
        await set_status(so["_id"], status, f"{ship['number']} cancelled ({body.reason.strip()}); stock back on the order", by)
    await audit.log(user, "shipment.cancelled", "shipment", shid, before={"status": ship["status"]}, reason=body.reason,
                    company_id=ship["company_id"])
    return out(await db.shipments.find_one({"_id": shid}))


@router.post("/shipments/{shid}/documents")
async def shipment_document(shid: str, file: UploadFile = File(...), kind: str = Form("delivery_document"),
                            user: dict = Depends(require("logistics", "edit"))):
    ship = await get_scoped("shipments", shid, user, "Shipment")
    ref = await files.save(file, user=user, module="logistics", entity="shipment", entity_id=shid, kind=kind,
                           company_id=ship["company_id"])
    await db.shipments.update_one({"_id": shid}, {"$push": {"documents": ref}})
    return out(await db.shipments.find_one({"_id": shid}))


@router.get("/shipments")
async def list_shipments(user: dict = Depends(require("logistics")), status: str | None = None):
    f = {**scope_filter(user), **({"status": {"$in": status.split(",")}} if status else {})}
    return {"items": [out(s) async for s in db.shipments.find(f).sort("created_at", -1).limit(500)]}


# ---------- payments (LOG-07) ----------

MAX_PAYMENT = Decimal("1000000000000")
PAYMENT_METHODS = ("bank_transfer", "usd_wire", "check", "cash", "card")  # same set as finance receipts

async def payment_editor(user: dict = Depends(current_user)) -> dict:
    if not (await can(user, "logistics", "edit") or await can(user, "finance", "edit")):
        raise HTTPException(403, "You don't have access to record payments")
    return user


@router.post("/orders/{sid}/payments")
async def record_payment(sid: str, file: UploadFile = File(...), amount: str = Form(...), currency: str = Form("USD"),
                         bank_reference: str = Form(...), invoice_no: str = Form(...), received_date: str | None = Form(None),
                         method: str | None = Form(None), user: dict = Depends(payment_editor)):
    """Customer payment recorded with the invoice number and proof (transfer slip, check or receipt) attached.
    Methods match finance receipts; with no method a USD payment is a USD wire, any other currency a bank transfer."""
    so = await db.sales_orders.find_one({"_id": sid, **scope_filter(user)})
    if not so:
        raise HTTPException(404, "Sales order not found")
    if currency not in CURRENCIES:
        raise HTTPException(400, "Unknown currency")
    method = method or ("usd_wire" if currency == "USD" else "bank_transfer")
    if method not in PAYMENT_METHODS:
        raise HTTPException(400, f"Payment method must be one of {', '.join(PAYMENT_METHODS)}")
    if method == "usd_wire" and currency != "USD":
        raise HTTPException(400, "A USD wire must be in USD; use bank transfer for other currencies")
    try:
        dec = Decimal(amount.replace(",", ""))
        if not dec.is_finite() or abs(dec) > MAX_PAYMENT:  # P28 (SEC4-15): 1e30 used to fail at BSON after the proof was stored
            raise ValueError
        minor = to_minor(dec, currency)
    except (InvalidOperation, ValueError, OverflowError):
        raise HTTPException(400, "Amount must be a number below 1 trillion")
    if minor <= 0:
        raise HTTPException(400, "Amount must be positive")
    rdate = _iso_date(received_date, "Received on")
    ref_q = {"$regex": f"^{re.escape(bank_reference.strip())}$", "$options": "i"}
    inv_ids = [i["_id"] async for i in db.invoices.find({"so_id": sid}, {"_id": 1})]
    if inv_ids and await db.receipts.find_one({"invoice_id": {"$in": inv_ids}, "reference": ref_q, "payment_id": None},
                                              {"_id": 1}):
        # P28 (FLOW4-4): the same wire already entered as a Treasury receipt would post a second receipt
        raise HTTPException(409, f"A payment with reference {bank_reference.strip()} is already recorded on this order")
    pay_id = new_id("pay")
    ref = await files.save(file, user=user, module="logistics", entity="payment", entity_id=pay_id, kind="proof_of_transfer",
                           company_id=so["company_id"])
    # finance owns payments: it stores this one and applies it to the order's invoice (FIN-02)
    from app.modules.finance import hooks
    pay = await hooks.record_customer_payment(
        pay_id, so, invoice_no=invoice_no, method=method, currency=currency, amount_minor=minor,
        bank_reference=bank_reference, received_date=rdate, proof=ref, by=actor(user))
    await db.sales_orders.update_one({"_id": sid}, {"$push": {"payment_ids": pay_id}})
    if not await can(user, "finance", "edit"):
        # P28 (SEC4-12): a payment typed in by logistics is not matched to a bank line yet: flag it and tell finance
        await db.payments.update_one({"_id": pay_id}, {"$set": {"unverified": True, "recorded_via": "logistics"}})
        await notify(title=f"Payment on {so['number']} recorded by logistics: please check it",
                     body=f"{currency} {from_minor(minor, currency):,.2f}, reference {bank_reference.strip()}. Match it to a bank line.",
                     roles=["finance_manager", "accountant"], link=f"/logistics/orders/{sid}", entity="payment", entity_id=pay_id,
                     company_id=so["company_id"])
    await close_if_settled(sid, actor(user))
    await add_event(sid, "payment", f"Payment {currency} {from_minor(minor, currency):,.2f} received ({bank_reference})", actor(user))
    await audit.log(user, "payment.recorded", "sales_order", sid, after={k: pay[k] for k in ("amount_minor", "currency", "method", "invoice_no",
                                                                                              "bank_reference", "received_date")},
                    meta={"recorded_by_logistics_only": not await can(user, "finance", "edit")}, company_id=so["company_id"])
    return out(await db.payments.find_one({"_id": pay_id}))


@router.get("/payments")
async def list_payments(user: dict = Depends(require("logistics"))):
    return {"items": [out(p) async for p in db.payments.find(scope_filter(user)).sort("received_date", -1).limit(500)]}
