"""COM-05 task assignment: each category goes to a department, then to the least-loaded person in the role who
covers the message's company (customer account owner first for sales items). Rule `comms_routing` (PLACEHOLDER)."""

from datetime import timedelta

from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.modules.common import AI_USER
from app.rules import get, validator

CATEGORIES = ["rfq", "order_status", "supplier_update", "complaint", "invoice", "general", "spam"]
DEFAULT_ROUTING = {
    "rfq": {"department": "sales", "role": "sales_rep"},
    "order_status": {"department": "logistics", "role": "logistics_officer"},
    "supplier_update": {"department": "purchasing", "role": "purchasing_officer"},
    "complaint": {"department": "service", "role": "service_manager"},
    "invoice": {"department": "finance", "role": "accountant"},
    "general": {"department": "sales", "role": "sales_manager"},
}
DUE_HOURS = {"high": 4, "normal": 24}


@validator("comms_routing")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("comms_routing must be an object")
    for cat, cfg in value.items():
        if cat not in CATEGORIES:
            raise ValueError(f"Unknown category {cat}")
        if not cfg.get("department") or not cfg.get("role"):
            raise ValueError(f"{cat}: department and role are required")


async def pick_person(role: str, company_id: str | None, prefer_email: str | None = None) -> dict | None:
    if prefer_email:
        u = await db.users.find_one({"email": prefer_email, "active": True})
        if u:
            return u
    q = {"role_ids": role, "active": True}
    if company_id:
        q["company_ids"] = {"$in": [company_id, "*"]}
    # leftover QA accounts ("Test 1A2B3C") are never given real work
    q["name"] = {"$not": {"$regex": r"^Test [0-9A-Fa-f]{4,}$"}}
    people = [u async for u in db.users.find(q, {"_id": 1, "name": 1, "email": 1})]
    if not people:
        return None
    loads = {r["_id"]: r["n"] async for r in db.tasks.aggregate([
        {"$match": {"status": "open", "assigned_to.id": {"$in": [p["_id"] for p in people]}}},
        {"$group": {"_id": "$assigned_to.id", "n": {"$sum": 1}}}])}
    return min(people, key=lambda p: (loads.get(p["_id"], 0), p["_id"]))


async def route(msg: dict, by: dict | None = None) -> dict | None:
    """Create (or move) the message's task and notify the owner. Spam gets no task."""
    if msg["category"] == "spam":
        return None
    routing = {**DEFAULT_ROUTING, **(await get("comms_routing", DEFAULT_ROUTING) or {})}
    cfg = routing.get(msg["category"]) or routing["general"]
    owner_email = None
    if cfg["department"] == "sales" and msg["sender"].get("customer_code"):
        cust = await db.customers.find_one({"code": msg["sender"]["customer_code"]}, {"account_owner_email": 1})
        owner_email = (cust or {}).get("account_owner_email")
    person = await pick_person(cfg["role"], msg.get("company_id"), owner_email)
    assigned = {"id": person["_id"], "name": person.get("name")} if person else None
    t = now()
    title = f"{msg['category'].replace('_', ' ').capitalize()}: {msg.get('subject') or msg.get('summary') or 'message'}"[:160]
    due = t + timedelta(hours=DUE_HOURS.get(msg.get("priority", "normal"), 24))
    if msg.get("task_id"):
        await db.tasks.update_one({"_id": msg["task_id"]}, {"$set": {
            "title": title, "department": cfg["department"], "role": cfg["role"], "assigned_to": assigned,
            "updated_at": t}})
        task_id = msg["task_id"]
    else:
        task_id = new_id("tsk")
        await db.tasks.insert_one({"_id": task_id, "title": title, "kind": "message", "message_id": msg["_id"],
                                   "department": cfg["department"], "role": cfg["role"], "assigned_to": assigned,
                                   "priority": msg.get("priority", "normal"), "status": "open", "due_at": due,
                                   "company_id": msg.get("company_id"), "created_at": t})
    await db.messages.update_one({"_id": msg["_id"]}, {"$set": {
        "department": cfg["department"], "assigned_to": assigned, "task_id": task_id,
        "status": "assigned" if msg.get("status") in (None, "new", "in_review") else msg["status"], "updated_at": t}})
    await notify(title=f"New {msg['category'].replace('_', ' ')} for you", body=title,
                 tier="urgent" if msg.get("priority") == "high" else "standard",
                 user_ids=[assigned["id"]] if assigned else None, roles=None if assigned else [cfg["role"]],
                 link=f"/comms/{msg['_id']}", entity="message", entity_id=msg["_id"])
    await audit.log(by or AI_USER, "message.routed", "message", msg["_id"], after={"department": cfg["department"],
                    "assigned_to": assigned, "task_id": task_id},
                    company_id=msg.get("company_id"))
    return {"task_id": task_id, "assigned_to": assigned, "department": cfg["department"]}
