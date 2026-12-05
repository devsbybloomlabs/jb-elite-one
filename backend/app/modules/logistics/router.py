"""Logistics (LOG-02..08): order tracking, shipments, shipping status, proof of delivery, payments, updates and delays."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from app.ai import gateway
from app.core import audit, files, fx, jobs, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES, from_minor, to_minor
from app.core.notifications import notify
from app.core.rbac import can, require, scope_filter
from app.integrations.messaging import send_email
from app.modules.auth.deps import current_user
from app.modules.common import actor, get_scoped, out, search
from app.modules.inventory import stock
from app.modules.logistics.orders import add_event, assess_risk, refresh_allocation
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
DONE = ("delivered", "closed", "cancelled")
STATUS_TEXT = {"awaiting_stock": "Waiting for stock from our supplier", "ready": "Packed and ready to ship",
               "partially_shipped": "Partly shipped", "shipped": "Shipped", "delivered": "Delivered"}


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
                      delayed: bool | None = None, limit: int = Query(300, le=1000)):
    f = {**scope_filter(user), **search(q, "number", "customer_name", "customer_po")}
    if status:
        f["status"] = {"$in": status.split(",")}
    if delayed is not None:
        f["delayed"] = delayed
    items = [out(d) async for d in db.sales_orders.find(f, {"events": 0}).sort("created_at", -1).limit(limit)]
    return {"items": items, "total": len(items)}


@router.get("/orders/{sid}")
async def get_order(sid: str, user: dict = Depends(require("logistics"))):
    """End-to-end view: quotation, customer PO, procurement, receipts, shipments, delivery and payment."""
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    if so["status"] not in DONE:
        so = await refresh_allocation(so)
    prs = [out(p) async for p in db.purchase_requests.find({"_id": {"$in": so.get("purchase_request_ids", [])}})]
    pos = [out(p) async for p in db.purchase_orders.find({"sales_order_ids": sid}, {"supplier_email": 0})]
    ships = [out(s) async for s in db.shipments.find({"so_id": sid}).sort("created_at", 1)]
    pays = [out(p) async for p in db.payments.find({"so_id": sid}).sort("received_date", 1)]
    paid = 0  # payments in other currencies count at the BSP rate of the day they were received (LOG-07)
    for p in pays:
        if p["currency"] == so["currency"]:
            paid += p["amount_minor"]
        else:
            try:
                paid += (await fx.convert(p["amount_minor"], p["currency"], so["currency"],
                                          date.fromisoformat(p["received_date"])))["amount_minor"]
            except LookupError:
                pass
    shipped_all = all(ln.get("shipped_qty", 0) >= ln["qty"] for ln in so["lines"])
    is_paid = paid >= so["total_minor"]
    milestones = [
        {"key": "po", "label": "Customer PO", "done": True, "date": so["po_date"]},
        {"key": "stock", "label": "Stock reserved", "done": not any(ln["shortfall"] for ln in so["lines"]), "date": None},
        {"key": "shipped", "label": "Shipped", "done": shipped_all,
         "date": ships[-1].get("dispatched_date") if shipped_all and ships else None},
        {"key": "delivered", "label": "Delivered", "done": so["status"] in ("delivered", "closed"), "date": so.get("delivered_date")},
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
    await db.sales_orders.update_one({"_id": sid}, {"$set": {"committed_date": body.committed_date.isoformat(),
                                                             "delayed": body.committed_date < local_today(), "delay_alerted": False}})
    await add_event(sid, "commit_date", f"Committed date {so['committed_date']} -> {body.committed_date}: {body.reason}", actor(user))
    await audit.log(user, "sales_order.commit_changed", "sales_order", sid, before={"committed_date": so["committed_date"]},
                    after={"committed_date": body.committed_date.isoformat()}, reason=body.reason, company_id=so["company_id"])
    return out(await db.sales_orders.find_one({"_id": sid}))


# ---------- customer updates (LOG-04) ----------

async def customer_update(so: dict, reason: str, by: dict | None = None) -> dict:
    """Send the customer an order update. While waiting on a supplier the status holds until a new
    supplier update arrives (from email; CSX-06 automates the reading later)."""
    held = so["status"] == "awaiting_stock" and not so.get("supplier_update_pending") and so.get("last_customer_status")
    status_line = so.get("last_customer_status") if held else STATUS_TEXT.get(so["status"], so["status"])
    eta = so["predicted_date"] if so.get("at_risk") and so.get("predicted_date") else so["committed_date"]
    to = (so.get("contact") or {}).get("email")
    body = (f"Dear {(so.get('contact') or {}).get('name', 'customer')},\n\nUpdate on your order {so['number']} "
            f"(your PO {so['customer_po']}): {status_line}. Expected delivery: {eta}.\n")
    ship = await db.shipments.find_one({"so_id": so["_id"]}, sort=[("created_at", -1)])
    if ship:
        body += f"Shipment {ship['number']} via {ship.get('carrier') or 'carrier'} ({ship['status'].replace('_', ' ')}).\n"
    decision = await gateway.decide("status_update", confidence=0.92, proposed={"to": to, "body": body},
                                    summary=f"Order update for {so['customer_name']} ({so['number']})",
                                    context={"sales_order_id": so["_id"], "reason": reason}, company_id=so["company_id"])
    if decision["outcome"] == "auto" and to:
        await send_email(to, f"Order update: {so['number']}", body, {"sales_order_id": so["_id"]})
        text = f"Customer update sent ({reason})" + (" - status held, no new supplier update" if held else "")
    else:
        text = f"Customer update queued for review ({reason})"
    await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"last_customer_update_at": now(), "last_customer_status": status_line,
                                                                    "supplier_update_pending": False}})
    await add_event(so["_id"], "customer_update", text, by)
    return {"outcome": decision["outcome"], "held": bool(held), "body": body}


@router.post("/orders/{sid}/customer-update")
async def send_update_now(sid: str, user: dict = Depends(require("logistics", "edit"))):
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    return await customer_update(so, "sent manually", actor(user))


async def _set_status(so_id: str, status: str, text: str, by: dict | None):
    await add_event(so_id, "status", text, by, status=status)
    so = await db.sales_orders.find_one({"_id": so_id})
    await customer_update(so, "status change", by)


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
    await _set_status(sid, "shipped" if all_shipped else "partially_shipped",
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
    if ship["status"] == "delivered":
        raise HTTPException(409, "Already delivered")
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
    if ship["status"] == "delivered":
        raise HTTPException(409, "Already delivered")
    ddate = _iso_date(delivered_date, "Delivered on")
    ref = await files.save(file, user=user, module="logistics", entity="shipment", entity_id=shid, kind="pod",
                           company_id=ship["company_id"])
    entry = {"at": now(), "status": "delivered", "note": f"Received by {received_by}", "by": actor(user)}
    await db.shipments.update_one({"_id": shid}, {"$set": {"status": "delivered", "delivered_date": ddate, "delayed": False,
                                                           "pod": {**ref, "received_by": received_by}},
                                                  "$push": {"status_history": entry}})
    so = await db.sales_orders.find_one({"_id": ship["so_id"]})
    others = await db.shipments.count_documents({"so_id": so["_id"], "status": {"$ne": "delivered"}})
    if not others and all(ln.get("shipped_qty", 0) >= ln["qty"] for ln in so["lines"]):
        await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"delivered_date": ddate, "delayed": False}})
        await _set_status(so["_id"], "delivered", f"Delivered, received by {received_by} (POD on file)", actor(user))
        from app.modules.finance import hooks  # FIN-01 delivery milestone + cost of sales
        await hooks.so_delivered(so["_id"], actor(user), ddate)
        if so.get("opportunity_id"):
            await db.opportunities.update_one({"_id": so["opportunity_id"]}, {"$set": {"delivered": True}})
    else:
        await add_event(so["_id"], "delivery", f"{ship['number']} delivered, received by {received_by}", actor(user))
    await audit.log(user, "shipment.delivered", "shipment", shid, after={"pod": ref["id"], "received_by": received_by},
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
        minor = to_minor(Decimal(amount.replace(",", "")), currency)
    except (InvalidOperation, ValueError):
        raise HTTPException(400, "Amount must be a number")
    if minor <= 0:
        raise HTTPException(400, "Amount must be positive")
    rdate = _iso_date(received_date, "Received on")
    pay_id = new_id("pay")
    ref = await files.save(file, user=user, module="logistics", entity="payment", entity_id=pay_id, kind="proof_of_transfer",
                           company_id=so["company_id"])
    try:
        conv = await fx.convert(minor, currency, "PHP", date.fromisoformat(rdate))
    except LookupError:
        conv = {"amount_minor": None, "rate": None, "rate_date": None}
    pay = {"_id": pay_id, "so_id": sid, "so_number": so["number"], "company_id": so["company_id"],
           "customer_code": so["customer_code"], "customer_name": so["customer_name"], "invoice_no": invoice_no,
           "method": method, "currency": currency, "amount_minor": minor, "bank_reference": bank_reference,
           "received_date": rdate, "php_equivalent_minor": conv["amount_minor"], "fx_rate": conv["rate"],
           "fx_rate_date": conv["rate_date"], "proof": ref, "recorded_by": actor(user), "created_at": now()}
    await db.payments.insert_one(pay)
    await db.sales_orders.update_one({"_id": sid}, {"$push": {"payment_ids": pay_id}})
    from app.modules.finance import hooks  # FIN-02: apply the wire to the order's invoice
    await hooks.payment_recorded(pay_id, actor(user))
    await add_event(sid, "payment", f"Payment {currency} {from_minor(minor, currency):,.2f} received ({bank_reference})", actor(user))
    await audit.log(user, "payment.recorded", "sales_order", sid, after={k: pay[k] for k in ("amount_minor", "currency", "method", "invoice_no",
                                                                                              "bank_reference", "received_date")},
                    company_id=so["company_id"])
    return out(pay)


@router.get("/payments")
async def list_payments(user: dict = Depends(require("logistics"))):
    return {"items": [out(p) async for p in db.payments.find(scope_filter(user)).sort("received_date", -1).limit(500)]}
