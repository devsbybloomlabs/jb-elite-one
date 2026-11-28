"""Purchase requests raised by people, sales-order shortfalls and reorder alerts (PUR-01, INV-06)."""

from app.core import audit, seq
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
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
