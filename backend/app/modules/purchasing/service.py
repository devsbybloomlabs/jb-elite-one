"""Purchase requests raised by people, sales-order shortfalls and reorder alerts (PUR-01, INV-06)."""

from datetime import date

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.core import audit, seq
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.modules.common import actor
from app.rules import get

OPEN_PR = ["submitted", "approved", "rfq"]


async def steps() -> dict:
    return await get("purchasing_steps", {"request_approval": "manual", "po_approval": "manual", "send_po": "manual",
                                          "rfq_required_above_php": 100_000})


async def raise_request(*, company_id: str, lines: list[dict], source: str, by: dict | None,
                        source_id: str | None = None, needed_by: str | None = None, note: str | None = None) -> dict:
    """lines: [{sku, qty, description?, location?}]. Auto-approves when PUR-05 says the step is automatic."""
    cfg = await steps()
    auto = cfg.get("request_approval") == "auto"
    t = now()
    for ln in lines:
        if not ln.get("description"):
            item = await db.inventory_items.find_one({"sku": ln["sku"]}, {"description": 1})
            ln["description"] = (item or {}).get("description") or ln["sku"]
        ln.setdefault("location", None)
    doc = {"_id": new_id("pr"), "number": await seq.next_number("PR", company_id), "company_id": company_id,
           "source": source, "source_id": source_id, "lines": lines, "needed_by": needed_by, "note": note,
           "status": "approved" if auto else "submitted", "auto_approved": auto,
           "requested_by": by or {"id": "system", "name": "System"}, "created_at": t, "updated_at": t,
           "rfq_id": None, "po_ids": []}
    await db.purchase_requests.insert_one(doc)
    await audit.log(by, "purchase_request.created", "purchase_request", doc["_id"], after=doc, company_id=company_id,
                    actor_type="user" if by else "system")
    skus = ", ".join(f"{ln['qty']} x {ln['sku']}" for ln in lines[:4])
    await notify(title=f"Purchase request {doc['number']} ({source.replace('_', ' ')})", body=skus,
                 tier="urgent" if source == "sales_order" else "standard",
                 roles=["purchasing_manager", "purchasing_officer"], link=f"/purchasing/requests/{doc['_id']}",
                 entity="purchase_request", entity_id=doc["_id"])
    return doc


async def open_request_skus(company_id: str) -> set[str]:
    out = set()
    async for pr in db.purchase_requests.find({"company_id": company_id, "status": {"$in": OPEN_PR}}, {"lines.sku": 1}):
        out |= {ln["sku"] for ln in pr["lines"]}
    async for po in db.purchase_orders.find({"company_id": company_id,
                                             "status": {"$in": ["draft", "pending_approval", "approved", "sent", "partially_received"]}},
                                            {"lines.sku": 1}):
        out |= {ln["sku"] for ln in po["lines"]}
    return out


# ---------- supplier commitments (PUR-03, COM-08, CSX-06) ----------

class SupplierUpdateIn(BaseModel):
    committed_date: date | None = None
    note: str = Field(..., min_length=3)
    source: str = "email"


async def apply_supplier_update(po: dict, body: SupplierUpdateIn, user: dict) -> dict:
    """Shared by the manual 'Log supplier update' and AI supplier-email tracking (COM-08, CSX-06)."""
    pid = po["_id"]
    if po["status"] not in ("sent", "partially_received", "approved"):
        raise HTTPException(409, f"PO is {po['status']}")
    entry = {"at": now(), "note": body.note, "source": body.source, "by": actor(user),
             "old_committed_date": po["committed_date"],
             "committed_date": body.committed_date.isoformat() if body.committed_date else po["committed_date"]}
    upd = {"$push": {"supplier_updates": entry}, "$set": {"updated_at": now(), "last_supplier_update_at": now(),
                                                          "delay_alerted": False}}
    if body.committed_date:
        # PO date tracks the supplier's current promise; line dates keep the original commitment so
        # on-time rates (PUR-03) are measured against what the supplier first committed to.
        upd["$set"]["committed_date"] = entry["committed_date"]
        for i, ln in enumerate(po["lines"]):
            if ln["received_qty"] < ln["qty"]:
                upd["$set"][f"lines.{i}.revised_date"] = entry["committed_date"]
    await db.purchase_orders.update_one({"_id": pid}, upd)
    from app.modules.logistics.orders import supplier_update_arrived  # late import: logistics imports this module
    for so_id in po.get("sales_order_ids", []):
        await supplier_update_arrived(so_id, f"Supplier update on {po['number']}: {body.note}", actor(user),
                                      entry["committed_date"])
        if body.committed_date and entry["committed_date"] > entry["old_committed_date"]:
            await notify(title=f"Supplier pushed {po['number']} to {entry['committed_date']}",
                         body=body.note, tier="urgent", roles=["logistics_manager", "sales_manager"],
                         link=f"/logistics/orders/{so_id}", entity="sales_order", entity_id=so_id)
    await audit.log(user, "purchase_order.supplier_update", "purchase_order", pid, after=entry, company_id=po["company_id"])
    return await db.purchase_orders.find_one({"_id": pid})
