"""Record search behind the Cmd+K box: one call finds quotes, deals, contacts, parts, tickets, work orders, after-work
reports, machines, contracts, purchase requests, supplier RFQs, purchase orders, sales orders, shipments, invoices and
people by number or name. Each group is only searched when the signed-in user may view its module, and every query is
limited to the user's companies (engineers further to their own jobs). Results are small (a few per group, best match
first), carry the link the UI opens, and show statuses in plain words."""

import asyncio
import re

from fastapi import APIRouter, Depends, Query

from app.core.auth import current_user
from app.core.db import db
from app.core.rbac import can, scope_filter
from app.modules.common import search

router = APIRouter(prefix="/search", tags=["search"])

PER_GROUP = 4
FETCH = 20  # rows read per group before the best PER_GROUP are kept

# Status keys whose plain wording is not just the key in sentence case.
STATUS_WORDS = {
    "pending_approval": "Waiting for approval", "partially_received": "Partly received", "partially_shipped": "Partly shipped",
    "partially_paid": "Partly paid", "awaiting_stock": "Waiting for stock", "in_transit": "In transit", "at_port": "At port",
    "out_for_delivery": "Out for delivery", "on_site": "On site", "en_route": "On the way", "in_progress": "In progress",
    "on_hold": "On hold", "waiting_staff": "Waiting on staff", "waiting_client": "Waiting on client",
    "accepted_with_variance": "Accepted with variance"
}
_UPPER = {"rfq": "RFQ", "po": "PO", "pm": "PM", "sla": "SLA", "ai": "AI"}


def plain(status: str | None) -> str:
    """A stored status key in plain words: "pending_approval" -> "Waiting for approval", "in_review" -> "In review"."""
    if not status:
        return ""
    s = str(status)
    if s in STATUS_WORDS:
        return STATUS_WORDS[s]
    words = " ".join(_UPPER.get(w, w) for w in s.split("_") if w)
    return words[:1].upper() + words[1:]


def _get(d: dict, path: str):
    for part in path.split("."):
        if isinstance(d, list) and part.isdigit():
            d = d[int(part)] if int(part) < len(d) else None
        elif isinstance(d, dict):
            d = d.get(part)
        else:
            return None
    return d


def _is_service_manager(user: dict) -> bool:
    from app.modules.service.common import is_manager  # service owns who counts as a manager
    return is_manager(user)


def _own_jobs(field: str):
    """Service managers see their companies' records; engineers only the ones assigned to them."""
    return lambda u: {} if _is_service_manager(u) else {field: u["_id"]}


def _managers_only(u: dict):
    return {} if _is_service_manager(u) else None


# group, module, collection, search fields, title field, sub fields, status field, link builder, extra filter
# (a dict, or a function of the user returning a dict, or None to skip the group for that user)
GROUPS = [
    ("Quotations", "sales", "quotations", ("number", "customer_name"), "number", ("customer_name",), "status",
     lambda d: f"/sales/quotations/{d['_id']}", {}),
    ("Deals", "sales", "opportunities", ("number", "title", "customer_name"), "title", ("number", "customer_name"), "stage",
     lambda d: f"/sales/customers/{d['customer_code']}" if d.get("customer_code") else "/sales", {}),
    ("Contacts", "sales", "contacts", ("name", "email", "phone"), "name", ("title", "customer_code"), None,
     lambda d: f"/sales/customers/{d['customer_code']}", {}),
    ("Parts", "inventory", "inventory_items", ("sku", "description"), "sku", ("description",), None,
     lambda d: f"/inventory?q={d['sku']}", {}),
    ("Service tickets", "service", "tickets", ("number", "subject", "customer_name", "serial_no"), "number",
     ("subject", "customer_name"), "status", lambda d: f"/service/tickets/{d['_id']}", _own_jobs("assigned_to.id")),
    ("Work orders", "service", "work_orders", ("number", "subject", "customer_name", "serial_no", "ticket_number"), "number",
     ("subject", "customer_name"), "status", lambda d: f"/service/work-orders/{d['_id']}", _own_jobs("engineer.id")),
    ("After-work reports", "service", "service_reports", ("number", "work_order_number", "customer_name", "serial_no"),
     "number", ("work_order_number", "customer_name"), None,
     lambda d: f"/service/work-orders/{d['work_order_id']}" if d.get("work_order_id") else "/service/work-orders",
     _own_jobs("engineer.id")),
    ("Service contracts", "service", "service_contracts", ("number", "customer_name", "serials"), "number",
     ("customer_name",), "status",
     lambda d: f"/service/machines/{d['serials'][0]}" if d.get("serials") else "/service/pm", _managers_only),
    ("Machines", "service", "installed_equipment", ("serial_no", "model", "customer_code"), "serial_no",
     ("model", "customer_name"), None, lambda d: f"/service/machines/{d['serial_no']}", {}),
    ("Purchase requests", "purchasing", "purchase_requests", ("number", "note"), "number", ("requested_by.name",),
     "status", lambda d: f"/purchasing/requests/{d['_id']}", {}),
    ("Supplier RFQs", "purchasing", "supplier_rfqs", ("number", "suppliers.name"), "number", ("suppliers.0.name",),
     "status", lambda d: f"/purchasing/rfqs/{d['_id']}", {}),
    ("Purchase orders", "purchasing", "purchase_orders", ("number", "supplier_name"), "number", ("supplier_name",), "status",
     lambda d: f"/purchasing/orders/{d['_id']}", {}),
    ("Sales orders", "logistics", "sales_orders", ("number", "customer_name", "customer_po"), "number", ("customer_name",),
     "status", lambda d: f"/logistics/orders/{d['_id']}", {}),
    ("Shipments", "logistics", "shipments", ("number", "tracking_no", "customer_name", "so_number"), "number",
     ("customer_name", "carrier"), "status",
     lambda d: f"/logistics/orders/{d['so_id']}" if d.get("so_id") else "/logistics/shipments", {}),
    ("Invoices", "finance", "invoices", ("number", "customer_name", "so_number"), "number", ("customer_name",), "status",
     lambda d: f"/finance/sales-invoices/{d['_id']}", {"number": {"$ne": None}}),
]

# Stage keys of deals in the words the pipeline board uses.
STAGES = {"lead": "Lead", "rfq": "RFQ received", "quoted": "Quoted", "po": "PO received", "won": "Won", "lost": "Lost"}


def _rank(q: str, title: str) -> int:
    t, s = title.lower(), q.lower().strip()
    return 0 if t == s else 1 if t.startswith(s) else 2 if s in t else 3


async def _group(user: dict, q: str, spec: tuple) -> dict | None:
    label, module, coll, fields, title_f, sub_fs, status_f, link, extra = spec
    if not await can(user, module, "view"):
        return None
    extra = extra(user) if callable(extra) else extra
    if extra is None:
        return None
    f = {**scope_filter(user), **search(q, *fields), **extra}
    rows = [d async for d in db[coll].find(f).sort("created_at", -1).limit(FETCH)]
    if not rows:
        return None
    if coll == "installed_equipment":  # the installed base keeps only the customer code
        names = {c["code"]: c["name"] async for c in db.customers.find(
            {"code": {"$in": list({d.get("customer_code") for d in rows})}}, {"code": 1, "name": 1})}
        for d in rows:
            d.setdefault("customer_name", names.get(d.get("customer_code")))
    title = lambda d: str(_get(d, title_f) or d.get("name") or d["_id"])  # noqa: E731
    rows.sort(key=lambda d: _rank(q, title(d)))
    items = []
    for d in rows[:PER_GROUP]:
        bits = [str(_get(d, s)) for s in sub_fs if _get(d, s)]
        st = _get(d, status_f) if status_f else None
        if st:
            bits.append(STAGES.get(st, plain(st)) if status_f == "stage" else plain(st))
        items.append({"id": str(d["_id"]), "title": title(d), "sub": " · ".join(bits), "status": st, "link": link(d)})
    return {"group": label, "items": items}


async def _people(user: dict, q: str) -> dict | None:
    """Colleagues by name or email. Only for roles that already open the employee records (People Hub) or the user list
    (Control Room); what is shown is what those pages show them. Everyone else gets no people group at all, so a search
    can never be used to look up staff details a role cannot otherwise see."""
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    if await can(user, "hr", "view"):
        f = {**scope_filter(user), "status": "active", "$or": [{"name": rx}, {"email": rx}, {"employee_no": rx}]}
        rows = [e async for e in db.employees.find(f, {"name": 1, "position": 1, "department": 1, "email": 1})
                .sort("name", 1).limit(FETCH)]
        rows.sort(key=lambda e: _rank(q, e.get("name") or ""))
        items = [{"id": e["_id"], "title": e.get("name") or e.get("email") or e["_id"],
                  "sub": " · ".join(x for x in (e.get("position"), e.get("department"), e.get("email")) if x),
                  "link": f"/hr/employees/{e['_id']}"} for e in rows[:PER_GROUP]]
        return {"group": "People", "items": items} if items else None
    if await can(user, "admin", "view"):
        f = {"kind": {"$ne": "customer"}, "$or": [{"name": rx}, {"email": rx}]}
        rows = [u async for u in db.users.find(f, {"name": 1, "email": 1, "department": 1}).sort("name", 1).limit(FETCH)]
        rows.sort(key=lambda u: _rank(q, u.get("name") or ""))
        items = [{"id": u["_id"], "title": u.get("name") or u.get("email"),
                  "sub": " · ".join(x for x in (u.get("department"), u.get("email")) if x),
                  "link": f"/admin/users?q={u.get('email') or ''}"} for u in rows[:PER_GROUP]]
        return {"group": "People", "items": items} if items else None
    return None


@router.get("")
async def records(q: str = Query(..., min_length=2, max_length=80), user: dict = Depends(current_user)):
    if user.get("kind") == "customer":
        return {"groups": []}
    found = await asyncio.gather(_people(user, q), *[_group(user, q, g) for g in GROUPS])
    return {"query": q, "groups": [g for g in found if g]}
