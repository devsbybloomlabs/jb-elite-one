"""Entry points other modules call when a business event should reach the books (FIN-05: validated
transactions posted automatically). A failure here never blocks the source document: it is recorded and
the nightly `finance_sync` job (idempotent) picks the document up again."""

import logging
from datetime import date

from app.core.db import db
from app.core.ids import new_id, now
from app.modules.finance import invoices as inv_mod

log = logging.getLogger(__name__)
SYSTEM = {"id": "system", "name": "System"}


async def _safe(kind: str, ref: str, coro):
    try:
        return await coro
    except Exception as e:  # recorded and retried by finance_sync
        detail = getattr(e, "detail", None) or str(e)
        log.warning("finance hook %s %s failed: %s", kind, ref, detail)
        await db.finance_hook_failures.insert_one({"_id": new_id("fhf"), "kind": kind, "ref": ref, "error": str(detail),
                                                   "at": now(), "resolved": False})
        return None


async def so_created(so: dict, by: dict | None = None):
    """PO accepted: set the billing plan and raise any 'on PO acceptance' milestone invoice (FIN-01)."""
    await _safe("so_created", so["_id"], inv_mod.run_trigger(so, "po_accepted", by=by or SYSTEM, on=so.get("po_date")))


async def so_delivered(so_id: str, by: dict | None = None, on: str | None = None):
    so = await db.sales_orders.find_one({"_id": so_id})
    if not so:
        return
    on = on or so.get("delivered_date") or date.today().isoformat()
    await _safe("so_delivered", so_id, inv_mod.run_trigger(so, "delivered", by=by or SYSTEM, on=on))
    await _safe("cogs", so_id, inv_mod.post_cogs(so, on))


async def payment_recorded(pay_id: str, by: dict | None = None):
    pay = await db.payments.find_one({"_id": pay_id})
    if pay:
        await _safe("payment", pay_id, inv_mod.apply_payment_record(pay, by))


async def goods_received(gr_id: str):
    gr = await db.goods_receipts.find_one({"_id": gr_id})
    po = gr and await db.purchase_orders.find_one({"_id": gr["po_id"]})
    if gr and po:
        await _safe("goods_receipt", gr_id, inv_mod.post_goods_receipt(gr, po))


async def supplier_invoice_changed(inv_id: str):
    inv = await db.supplier_invoices.find_one({"_id": inv_id})
    if inv:
        await _safe("supplier_invoice", inv_id, inv_mod.open_payable(inv))


async def sync(full: bool = False) -> dict:
    """Catch up anything a hook missed. Every step is idempotent (keys on the source document)."""
    n = {"billing": 0, "delivered": 0, "payments": 0, "receipts_grni": 0, "payables": 0}
    live = {} if full else {"history": {"$ne": True}}
    async for so in db.sales_orders.find({**live, "status": {"$ne": "cancelled"}, "billing": {"$exists": False}}):
        await so_created(so)
        n["billing"] += 1
    async for so in db.sales_orders.find({**live, "status": {"$in": ["delivered", "closed"]},
                                          "billing.milestones": {"$elemMatch": {"trigger": "delivered",
                                                                                "status": "pending"}}}):
        await so_delivered(so["_id"])
        n["delivered"] += 1
    async for so in db.sales_orders.find({**live, "status": {"$in": ["delivered", "closed"]}}, {"_id": 1}):
        if not await db.journal_entries.find_one({"idempotency_key": f"cogs:{so['_id']}"}, {"_id": 1}):
            await so_delivered(so["_id"])
    async for gr in db.goods_receipts.find({}, {"_id": 1}):
        if not await db.journal_entries.find_one({"idempotency_key": f"grni:{gr['_id']}"}, {"_id": 1}):
            await goods_received(gr["_id"])
            n["receipts_grni"] += 1
    async for si in db.supplier_invoices.find({"ap": {"$exists": False}, "status": {"$in": list(inv_mod.AP_READY)}},
                                              {"_id": 1}):
        await supplier_invoice_changed(si["_id"])
        n["payables"] += 1
    async for p in db.payments.find({"finance_status": {"$exists": False}}, {"_id": 1}):
        await payment_recorded(p["_id"])
        n["payments"] += 1
    await db.finance_hook_failures.update_many({"resolved": False}, {"$set": {"resolved": True, "resolved_at": now()}})
    return n
