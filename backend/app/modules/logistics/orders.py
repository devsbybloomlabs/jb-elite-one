"""Sales orders: created when a customer's PO is recorded against a quotation (LOG-02)."""

import re
from datetime import date, timedelta

from app.ai import gateway
from app.core import audit, fx, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.integrations.messaging import send_email
from app.modules.inventory import stock
from app.modules.purchasing.service import raise_request


# P28 (FLOW4-R2): the one definition of a sales order's open and finished statuses (never copy these lists)
OPEN_SO = ("awaiting_stock", "ready", "partially_shipped", "shipped")
FULFILLED_SO = ("delivered", "closed")
DONE_SO = ("delivered", "closed", "cancelled")

_ISO_DAY = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def day_words(text: str) -> str:
    """OPS-16: timeline lines say "Dec 14, 2026", not "2026-12-14"."""
    def fmt(m):
        try:
            return date(int(m[1]), int(m[2]), int(m[3])).strftime("%b %-d, %Y")
        except ValueError:
            return m[0]
    return _ISO_DAY.sub(fmt, text or "")


def event(kind: str, text: str, by: dict | None = None, **extra) -> dict:
    return {"at": now(), "type": kind, "text": day_words(text), "by": by or {"id": "system", "name": "System"}, **extra}


async def add_event(so_id: str, kind: str, text: str, by: dict | None = None, status: str | None = None, **extra):
    upd = {"$push": {"events": event(kind, text, by, **extra)}, "$set": {"updated_at": now()}}
    if status:
        upd["$set"].update(status=status, last_status_change_at=now())
    await db.sales_orders.update_one({"_id": so_id}, upd)


async def supplier_update_arrived(so_id: str, text: str, by: dict, supplier_committed_date: str | None):
    """A supplier sent news on a PO feeding this order: log it, release the LOG-04 status hold, re-check the ETA."""
    await add_event(so_id, "supplier_update", text, by, supplier_committed_date=supplier_committed_date)
    await db.sales_orders.update_one({"_id": so_id}, {"$set": {"supplier_update_pending": True}})
    await assess_risk(so_id)


async def change_committed_date(so: dict, new_date: date, *, reason: str, by: dict, audit_by: dict | None = None,
                                event_kind: str = "commit_date", event_text: str | None = None) -> dict:
    """Move an order's committed delivery date (Logistics edit, or a client reschedule the AI approved)."""
    old = so["committed_date"]
    await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {
        "committed_date": new_date.isoformat(), "delayed": new_date < local_today(), "delay_alerted": False,
        "updated_at": now()}})
    await add_event(so["_id"], event_kind, event_text or f"Committed date {old} -> {new_date}: {reason}", by)
    await audit.log(audit_by or by, "sales_order.commit_changed", "sales_order", so["_id"], before={"committed_date": old},
                    after={"committed_date": new_date.isoformat()}, reason=reason, company_id=so["company_id"])
    return await db.sales_orders.find_one({"_id": so["_id"]})


async def refresh_allocation(so: dict) -> dict:
    """Recompute reserved vs short per line; flips awaiting_stock -> ready when everything is reserved."""
    reserved = await stock.reserved_for(so["reservation_ref"])
    short = 0
    for ln in so["lines"]:
        ln["reserved_qty"] = reserved.get(ln["sku"], 0)
        ln["shortfall"] = max(0, ln["qty"] - ln.get("shipped_qty", 0) - ln["reserved_qty"])
        short += ln["shortfall"]
    status = so["status"]
    if status == "awaiting_stock" and short == 0:
        status = "ready"
    await db.sales_orders.update_one({"_id": so["_id"]}, {"$set": {"lines": so["lines"]}})
    if status != so["status"]:
        await add_event(so["_id"], "status", "All items reserved, ready to ship", status=status)
        so["status"] = status
    return so


async def create_from_quote(quote: dict, *, customer_po: str, po_date: str | None, by: dict) -> dict:
    reserved = await stock.reserved_for(quote["_id"])
    lines, shortfall_lines, lead = [], [], 0
    for ln in quote["lines"]:
        r = reserved.get(ln["sku"], 0)
        short = max(0, ln["qty"] - r)
        lines.append({k: ln.get(k) for k in ("sku", "description", "category", "qty", "unit_price_minor", "line_total_minor")}
                     | {"reserved_qty": r, "shortfall": short, "shipped_qty": 0, "lead_time_days": ln.get("lead_time_days", 0)})
        if short:
            shortfall_lines.append({"sku": ln["sku"], "qty": short, "description": ln.get("description")})
        lead = max(lead, ln.get("lead_time_days", 0) if short else 0)
    await stock.hold(quote["_id"])
    committed = (local_today() + timedelta(days=lead + 3)).isoformat()  # +3 days to pack and dispatch
    t = now()
    contact = quote.get("contact") or {}
    so = {"_id": new_id("so"), "number": await seq.next_number("SO", quote["company_id"]),
          "company_id": quote["company_id"], "customer_code": quote["customer_code"],
          "customer_name": quote["customer_name"], "contact": contact, "quotation_id": quote["_id"],
          "quotation_number": quote["number"], "opportunity_id": quote.get("opportunity_id"),
          "customer_po": customer_po, "po_date": po_date or local_today().isoformat(), "currency": quote["currency"],
          "lines": lines, "total_minor": quote["total_minor"], "reservation_ref": quote["_id"],
          "committed_date": committed, "original_committed_date": committed,
          "status": "awaiting_stock" if shortfall_lines else "ready",
          "events": [event("created", f"Customer PO {customer_po} received against {quote['number']}", by)],
          "purchase_request_ids": [], "shipment_ids": [], "payment_ids": [], "delayed": False,
          "last_customer_update_at": None, "last_status_change_at": t, "created_by": by, "created_at": t, "updated_at": t}
    await db.sales_orders.insert_one(so)
    # P28 (FLOW4-16): a customer made from a lead stops being a prospect with its first order
    await db.customers.update_many({"code": quote["customer_code"], "company_id": quote["company_id"], "prospect": True},
                                   {"$set": {"prospect": False, "prospect_cleared_at": now()}})
    await audit.log(by, "sales_order.created", "sales_order", so["_id"], after={"number": so["number"], "customer_po": customer_po},
                    company_id=so["company_id"])
    if shortfall_lines:
        pr = await raise_request(company_id=so["company_id"], lines=shortfall_lines, source="sales_order",
                                 source_id=so["_id"], needed_by=committed, by=by,
                                 note=f"Short for {so['number']} ({so['customer_name']})")
        await db.sales_orders.update_one({"_id": so["_id"]}, {"$push": {"purchase_request_ids": pr["_id"]}})
        await add_event(so["_id"], "procurement", f"Purchase request {pr['number']} raised for items not in stock", by)
    await notify(title=f"New sales order {so['number']}", body=f"{so['customer_name']} PO {customer_po}",
                 roles=["logistics_manager", "logistics_officer"], link=f"/logistics/orders/{so['_id']}",
                 entity="sales_order", entity_id=so["_id"], company_id=so["company_id"])
    from app.modules.finance import hooks  # FIN-01: billing plan + any 'on PO acceptance' invoice
    await hooks.so_created(await db.sales_orders.find_one({"_id": so["_id"]}), by)
    return await db.sales_orders.find_one({"_id": so["_id"]})


async def assess_risk(so_id: str) -> bool:
    """LOG-03: an order is at risk when items are still short and the supplier's current date, plus 3 days to
    dispatch, plus the supplier's delay buffer (PUR-04, learned from its delivery history), lands after the date
    promised to the customer. Returns True if newly at risk."""
    from app.modules.purchasing.supplier_intel import delay_buffer
    so = await db.sales_orders.find_one({"_id": so_id})
    if not so or so["status"] in DONE_SO:
        return False
    short = any(ln.get("shortfall") for ln in so["lines"])
    latest, predicted, buffer_days, buffer_supplier = None, None, 0, None
    async for po in db.purchase_orders.find({"sales_order_ids": so_id, "status": {"$nin": ["received", "cancelled"]}},
                                            {"committed_date": 1, "supplier_code": 1}):
        buf = (await delay_buffer(po["supplier_code"]))["buffer_days"] if po.get("supplier_code") else 0
        eta = (date.fromisoformat(po["committed_date"]) + timedelta(days=3 + buf)).isoformat()
        if predicted is None or eta > predicted:
            latest, predicted, buffer_days, buffer_supplier = po["committed_date"], eta, buf, po.get("supplier_code")
    if not short:
        predicted, buffer_days = None, 0
    risk = bool(predicted and predicted > so["committed_date"])
    if risk != bool(so.get("at_risk")) or predicted != so.get("predicted_date") or \
            buffer_days != (so.get("eta_buffer") or {}).get("days", 0):
        await db.sales_orders.update_one({"_id": so_id}, {"$set": {
            "at_risk": risk, "predicted_date": predicted,
            "eta_buffer": {"days": buffer_days, "supplier_code": buffer_supplier} if predicted else None}})
        if risk and not so.get("at_risk"):
            extra = f" (incl. {buffer_days}-day supplier delay buffer)" if buffer_days else ""
            await add_event(so_id, "delay", f"At risk: supplier date {latest} puts delivery around {predicted}{extra}, "
                                            f"after the committed {so['committed_date']}")
            return True
    return False


async def allocate_received(sku: str, company_id: str) -> int:
    """After goods arrive, reserve them for sales orders waiting on that SKU, oldest first."""
    n = 0
    async for so in db.sales_orders.find({"company_id": company_id, "status": "awaiting_stock", "lines.sku": sku}).sort("created_at", 1):
        so = await refresh_allocation(so)
        for ln in so["lines"]:
            if ln["sku"] == sku and ln["shortfall"] > 0:
                got = await stock.reserve(sku, ln["shortfall"], company_id=company_id, ref_type="sales_order",
                                          ref_id=so["reservation_ref"], by=None, hold_days=0)
                qty = sum(g["qty"] for g in got)
                if qty:
                    n += qty
                    await add_event(so["_id"], "stock", f"{qty} x {sku} received and reserved")
        await refresh_allocation(await db.sales_orders.find_one({"_id": so["_id"]}))
    return n


# ---------- customer updates (LOG-04) and status changes ----------

STATUS_TEXT = {"awaiting_stock": "Waiting for stock from our supplier", "ready": "Packed and ready to ship",
               "partially_shipped": "Partly shipped", "shipped": "Shipped", "delivered": "Delivered"}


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


async def set_status(so_id: str, status: str, text: str, by: dict | None):
    await add_event(so_id, "status", text, by, status=status)
    so = await db.sales_orders.find_one({"_id": so_id})
    await customer_update(so, "status change", by)
    if status == "delivered":
        await close_if_settled(so_id, by)  # P28 (FLOW4-17)


async def order_payments(so: dict) -> tuple[list[dict], int]:
    """P28 (FLOW4-4, R3): the one definition of what a customer has paid on an order, in the order's currency: the wires
    logged on the order (LOG-07, `payments`, each also applied to its invoice as a receipt) plus Treasury receipts on the
    order's invoices that did not come from such a wire. Returns the rows to list (newest last) and the paid total.
    Amounts in other currencies count at the BSP rate of the day received."""
    from app.modules.common import out
    rows = [out(p) async for p in db.payments.find({"so_id": so["_id"]}).sort("received_date", 1)]
    for r in rows:
        r["source"] = "logistics"
    inv_ids = {i["_id"]: i["number"] async for i in db.invoices.find({"so_id": so["_id"]}, {"number": 1})}
    if inv_ids:
        async for r in db.receipts.find({"invoice_id": {"$in": list(inv_ids)}, "payment_id": None}).sort("date", 1):
            rows.append({"id": r["_id"], "so_id": so["_id"], "so_number": so["number"], "invoice_no": inv_ids[r["invoice_id"]],
                         "method": r.get("method"), "currency": r["currency"], "amount_minor": r["amount_minor"],
                         "bank_reference": r.get("reference"), "received_date": r["date"], "source": "treasury"})
    rows.sort(key=lambda r: r["received_date"])
    paid = 0
    for p in rows:
        if p["currency"] == so["currency"]:
            paid += p["amount_minor"]
        else:
            try:
                paid += (await fx.convert(p["amount_minor"], p["currency"], so["currency"],
                                          date.fromisoformat(p["received_date"])))["amount_minor"]
            except LookupError:
                pass
    return rows, paid


async def close_if_settled(so_id: str, by: dict | None = None) -> bool:
    """P28 (FLOW4-17): a delivered order that is fully paid becomes `closed` (the only place that sets it). Safe to call
    after a delivery or a payment from any module; one conditional update."""
    so = await db.sales_orders.find_one({"_id": so_id})
    if not so or so["status"] != "delivered":
        return False
    _, paid = await order_payments(so)
    if paid < so["total_minor"]:
        return False
    res = await db.sales_orders.update_one({"_id": so_id, "status": "delivered"},
                                           {"$set": {"status": "closed", "closed_at": now(), "updated_at": now()}})
    if res.modified_count:
        await add_event(so_id, "status", "Delivered and fully paid: order closed", by or {"id": "system", "name": "System"},
                        status="closed")
    return bool(res.modified_count)
