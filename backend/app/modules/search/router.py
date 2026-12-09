"""Record search behind the Cmd+K box: one call finds quotes, deals, contacts, parts, tickets, purchase orders, sales
orders and invoices by number or name. Each group is only searched when the signed-in user may view its module, and every
query is limited to the user's companies. Results are small (a few per group) and carry the link the UI opens."""

import asyncio

from fastapi import APIRouter, Depends, Query

from app.core.auth import current_user
from app.core.db import db
from app.core.rbac import can, scope_filter
from app.modules.common import search

router = APIRouter(prefix="/search", tags=["search"])

PER_GROUP = 4

# group, module, collection, search fields, title field(s), sub field(s), link builder, extra filter
GROUPS = [
    ("Quotations", "sales", "quotations", ("number", "customer_name"), "number", ("customer_name", "status"),
     lambda d: f"/sales/quotations/{d['_id']}", {}),
    ("Deals", "sales", "opportunities", ("number", "title", "customer_name"), "title", ("number", "customer_name"),
     lambda d: f"/sales/customers/{d['customer_code']}" if d.get("customer_code") else "/sales", {}),
    ("Contacts", "sales", "contacts", ("name", "email", "phone"), "name", ("title", "customer_code"),
     lambda d: f"/sales/customers/{d['customer_code']}", {}),
    ("Parts", "inventory", "inventory_items", ("sku", "description"), "sku", ("description",),
     lambda d: f"/inventory?q={d['sku']}", {}),
    ("Service tickets", "service", "tickets", ("number", "subject", "customer_name", "serial_no"), "number", ("subject", "customer_name"),
     lambda d: f"/service/tickets/{d['_id']}", {}),
    ("Purchase orders", "purchasing", "purchase_orders", ("number", "supplier_name"), "number", ("supplier_name", "status"),
     lambda d: f"/purchasing/orders/{d['_id']}", {}),
    ("Sales orders", "logistics", "sales_orders", ("number", "customer_name", "customer_po"), "number", ("customer_name", "status"),
     lambda d: f"/logistics/orders/{d['_id']}", {}),
    ("Invoices", "finance", "invoices", ("number", "customer_name", "so_number"), "number", ("customer_name", "status"),
     lambda d: f"/finance/sales-invoices/{d['_id']}", {"number": {"$ne": None}}),
]


async def _group(user: dict, q: str, spec: tuple) -> dict | None:
    label, module, coll, fields, title_f, sub_fs, link, extra = spec
    if not await can(user, module, "view"):
        return None
    f = {**scope_filter(user), **search(q, *fields), **extra}
    rows = [d async for d in db[coll].find(f).limit(PER_GROUP)]
    if not rows:
        return None
    return {"group": label, "items": [{
        "id": str(d["_id"]), "title": str(d.get(title_f) or d.get("name") or d["_id"]),
        "sub": " · ".join(str(d[s]) for s in sub_fs if d.get(s)), "link": link(d),
    } for d in rows]}


@router.get("")
async def records(q: str = Query(..., min_length=2, max_length=80), user: dict = Depends(current_user)):
    if user.get("kind") == "customer":
        return {"groups": []}
    found = await asyncio.gather(*[_group(user, q, g) for g in GROUPS])
    return {"query": q, "groups": [g for g in found if g]}
