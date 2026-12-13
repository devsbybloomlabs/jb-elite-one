"""Generic approval workflow driven by the authority matrix (EXP-08).

Modules call `request(...)` when a document needs sign-off and register an `on_decided`
callback to react. Each step is a role; reminders and escalation run from a job.
"""

from datetime import timedelta
from typing import Awaitable, Callable

from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.core import audit, events
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import in_scope
from app.rules import get
from app.rules.authority import DEFAULT_DEPT_HEADS, DEFAULT_MATRIX, DEPT_MANAGER, DOC_TYPES, chain

ON_DECIDED: dict[str, Callable[[dict], Awaitable[None]]] = {}


def on_decided(doc_type: str):
    def wrap(fn):
        ON_DECIDED[doc_type] = fn
        return fn

    return wrap


# FIN-6/FIN-22: what the approver needs to decide, shown on the Sign-off Desk card. A module registers
# `async fn(approval, viewer) -> dict` returning any of {"document": {...}, "link": str | None}; "link" replaces the
# stored link for this viewer (a page they can open, or None when the card itself is the whole document).
DESCRIBE: dict[str, Callable[[dict, dict], Awaitable[dict]]] = {}


def describe(doc_type: str):
    def wrap(fn):
        DESCRIBE[doc_type] = fn
        return fn

    return wrap


ESCALATION_ROLE = "ceo"  # who may decide a step nobody else can reach (matches the matrix's escalate_to_role default)


def _step_role_ok(doc: dict, step: dict, roles: list[str]) -> bool:
    """Whether `roles` may decide this step: its own role, super admin, or (P28, FLOW4-1) the escalation role once the
    step is overdue (`escalated_at`) or was found to have no holder in the document's company (`no_holder`)."""
    if step["role"] in roles or "super_admin" in roles:
        return True
    return bool(doc.get("escalated_at") or step.get("no_holder")) and (doc.get("escalation_role") or ESCALATION_ROLE) in roles


async def has_holder(role: str, company_id: str | None, exclude_user: str | None = None) -> bool:
    """An active staff member holds `role` and covers `company_id` (a "*" scope covers any)."""
    q: dict = {"role_ids": role, "active": True, "kind": {"$ne": "customer"}}
    if company_id:
        q["company_ids"] = {"$in": [company_id, "*"]}
    if exclude_user:
        q["_id"] = {"$ne": exclude_user}
    return bool(await db.users.count_documents(q, limit=1))


async def approver_gaps() -> list[dict]:
    """P28 (FLOW4-18): the roles the authority matrix and the department heads rule name that no active person holds, per
    company, so Control Room > Rules can warn before a request gets stuck. `used_for` says where the role is named."""
    matrix = await get("authority_matrix", DEFAULT_MATRIX)
    heads = await get("department_heads", DEFAULT_DEPT_HEADS) or {}
    used: dict[str, list[str]] = {}
    for doc_type in DOC_TYPES:
        for tier in matrix.get(doc_type) or []:
            role = tier.get("approver_role")
            if role and role != DEPT_MANAGER:
                used.setdefault(role, [])
                if doc_type not in used[role]:
                    used[role].append(doc_type)
    for dept, role in heads.items():
        used.setdefault(role, [])
        used[role].append(f"{dept} department head")
    gaps = []
    async for co in db.companies.find({}, {"_id": 1}).sort("_id", 1):
        for role, where in sorted(used.items()):
            if not await has_holder(role, co["_id"]):
                gaps.append({"role": role, "company_id": co["_id"], "used_for": where})
    return gaps


async def request(*, doc_type: str, doc_id: str, title: str, requester: dict, amount_minor: int | None = None,
                  currency: str = "PHP", pct: float | None = None, company_id: str | None = None,
                  reason: str | None = None, link: str | None = None, extra_roles: list[str] | None = None,
                  department: str | None = None, skip_own_role: bool | str = True, free_standing: bool = False) -> dict:
    """extra_roles are appended after the matrix chain (skipping roles already in it), e.g. an over-budget
    expense adding management, or the President's final sign-off (EXP-05).

    skip_own_role: True drops every step held by one of the requester's roles; "sole" drops such a step only when
    nobody else active holds that role (segregation of duties: the requester never approves their own request, and
    another holder of the same role decides when there is one); False keeps the chain as the matrix gives it."""
    plan = await chain(doc_type, amount_minor=amount_minor, currency=currency, pct=pct,
                       department=department or requester.get("department"))
    if not company_id:
        companies = [c for c in requester.get("company_ids", []) if c != "*"]
        company_id = companies[0] if companies else None
    for role in extra_roles or []:
        if role and role not in [s["role"] for s in plan["steps"]]:
            plan["steps"].append({"role": role})
    # The requester can't approve their own step, so by default it goes to the next tier (CEO at the top); a manager's
    # own claim, leave or payroll run would otherwise wait on a step only they hold.
    if skip_own_role:
        own = set(requester.get("role_ids") or [])
        if skip_own_role == "sole":
            others = {r for r in own if await db.users.count_documents(
                {"role_ids": r, "active": True, "kind": {"$ne": "customer"}, "_id": {"$ne": requester["_id"]}}, limit=1)}
            own -= others
        plan["steps"] = [s for s in plan["steps"] if s["role"] not in own] or [{"role": "ceo"}]
    # P28 (FLOW4-1): a tier whose role nobody active holds for this company is skipped (the next tier decides) and the
    # skip is kept on the approval; when no tier is reachable the last one stays, marked `no_holder`, so the CEO can decide.
    skipped = []
    if company_id:
        reachable = []
        for s in plan["steps"]:
            if await has_holder(s["role"], company_id, requester["_id"]):
                reachable.append(s)
            else:
                skipped.append(s["role"])
        if not reachable:
            reachable = [{**plan["steps"][-1], "no_holder": True}]
            skipped = skipped[:-1]
        plan["steps"] = reachable
    t = now()
    steps = [{**s, "status": "pending", "decided_by": None, "decided_at": None, "comment": None} for s in plan["steps"]]
    doc = {
        "_id": new_id("apr"), "doc_type": doc_type, "doc_id": doc_id, "title": title, "amount_minor": amount_minor,
        "currency": currency, "pct": pct, "basis": plan["basis"], "company_id": company_id,
        "requester": {"id": requester["_id"], "name": requester.get("name")}, "reason": reason, "link": link,
        "steps": steps, "current": 0, "status": "pending" if steps else "approved",
        "skipped_roles": skipped, "escalation_role": ESCALATION_ROLE, "free_standing": free_standing,
        "created_at": t, "step_started_at": t, "reminded_at": None, "escalated_at": None,
    }
    try:
        await db.approvals.insert_one(doc)
    except DuplicateKeyError:  # one pending chain per document (a parallel submit lost the race)
        raise HTTPException(409, "This document is already waiting for approval")
    await audit.log(requester, "approval.requested", doc_type, doc_id, after={"approval_id": doc["_id"], "steps": steps},
                    reason=reason, company_id=company_id)
    if steps:
        events.publish("approval", {"id": doc["_id"], "status": "pending", "why": "created"},
                       roles=[steps[0]["role"]], users=[requester["_id"]])
        await notify(title=(f"Free request, no document attached: {title}" if free_standing else f"Approval needed: {title}"),
                     body=reason or "",
                     roles=[steps[0]["role"], *([ESCALATION_ROLE] if steps[0].get("no_holder") else [])],
                     link=f"/approvals/{doc['_id']}", entity="approval", entity_id=doc["_id"], company_id=company_id)
    return doc


async def waiting_on(user: dict, scope: dict) -> list[dict]:
    """Pending approvals whose current step this user can decide (never their own requests): the Sign-off Desk's
    "Waiting on me" list, and the figure Command Deck shows (SVC-03)."""
    roles = user.get("role_ids", [])
    out = []
    async for d in db.approvals.find({"status": "pending", **scope}).sort("created_at", 1):
        if _step_role_ok(d, d["steps"][d["current"]], roles) and d["requester"]["id"] != user["_id"]:
            out.append(d)
    return out


def can_decide(doc: dict | None, user: dict) -> bool:
    """Whether this person may decide the approval's current step now: the step's role (or super admin), never their own
    request. The one rule the Sign-off Desk and every module page show Approve/Reject by."""
    if not doc or doc.get("status") != "pending" or not doc.get("steps"):
        return False
    roles = user.get("role_ids") or []
    step = doc["steps"][doc["current"]]
    return _step_role_ok(doc, step, roles) and (doc.get("requester") or {}).get("id") != user["_id"]


async def withdraw(doc_id: str, user: dict | None = None, reason: str = "withdrawn") -> int:
    """P24 (FLOW-2): the document behind a pending approval was closed another way (quote lost, PO cancelled), so the
    approval leaves every approver's queue instead of waiting there for a decision that would do nothing."""
    ids = [d["_id"] async for d in db.approvals.find({"doc_id": doc_id, "status": "pending"}, {"_id": 1})]
    if not ids:
        return 0
    res = await db.approvals.update_many({"_id": {"$in": ids}, "status": "pending"},
                                         {"$set": {"status": "cancelled", "cancelled_reason": reason, "decided_at": now()}})
    for aid in ids:
        await audit.log(user, "approval.withdrawn", "approval", aid, reason=reason)
    return res.modified_count


async def decide(approval_id: str, user: dict, approve: bool, comment: str | None = None) -> dict:
    doc = await db.approvals.find_one({"_id": approval_id})
    # an approval outside the approver's companies does not exist for them (same rule as reading one)
    if not doc or (doc.get("company_id") and not in_scope(user, doc)):
        raise HTTPException(404, "Approval not found")
    if doc["status"] != "pending":
        raise HTTPException(409, f"Already {doc['status']}")
    step = doc["steps"][doc["current"]]
    if not _step_role_ok(doc, step, user.get("role_ids", [])):
        role = {"ceo": "the CEO", "hr_officer": "an HR officer"}.get(step["role"], "a " + step["role"].replace("_", " "))
        raise HTTPException(403, f"This step needs {role}")
    if doc["requester"]["id"] == user["_id"]:
        raise HTTPException(403, "You can't approve your own request")
    if approve is False and not comment:
        raise HTTPException(400, "Give a reason when rejecting")
    before = {"status": doc["status"], "current": doc["current"]}
    t = now()
    if step["role"] not in user.get("role_ids", []) and "super_admin" not in user.get("role_ids", []):
        step["as_escalation"] = True  # decided by the escalation role because the step's own role could not
    step.update(status="approved" if approve else "rejected", decided_by={"id": user["_id"], "name": user.get("name")},
                decided_at=t, comment=comment)
    if not approve:
        doc["status"] = "rejected"
    elif doc["current"] + 1 < len(doc["steps"]):
        doc["current"] += 1
        doc["step_started_at"], doc["reminded_at"], doc["escalated_at"] = t, None, None
    else:
        doc["status"] = "approved"
    # only the request that finds the step still pending wins; a concurrent second decision gets 409
    res = await db.approvals.replace_one({"_id": approval_id, "status": "pending", "current": before["current"],
                                          f"steps.{before['current']}.status": "pending"}, doc)
    if res.matched_count == 0:
        raise HTTPException(409, "This step was already decided")
    await audit.log(user, f"approval.{'approved' if approve else 'rejected'}", doc["doc_type"], doc["doc_id"],
                    before=before, after={"status": doc["status"], "current": doc["current"]}, reason=comment,
                    company_id=doc.get("company_id"))
    events.publish("approval", {"id": approval_id, "status": doc["status"], "why": "decided"},
                   roles=[s["role"] for s in doc["steps"]], users=[doc["requester"]["id"]])
    if doc["status"] == "pending":
        nxt = doc["steps"][doc["current"]]["role"]
        await notify(title=f"Approval needed: {doc['title']}", roles=[nxt], link=f"/approvals/{approval_id}",
                     entity="approval", entity_id=approval_id, company_id=doc.get("company_id"))
    else:
        await notify(title=f"{doc['title']} was {doc['status']}", body=comment or "", user_ids=[doc["requester"]["id"]],
                     link=f"/approvals/{approval_id}", entity="approval", entity_id=approval_id)
        if doc["doc_type"] in ON_DECIDED and not doc.get("free_standing"):  # P25 (SEC-B2-20): no document behind it
            await ON_DECIDED[doc["doc_type"]](doc)
    return doc


async def sweep() -> dict:
    """Remind the current approver, then escalate, per the matrix's reminder settings."""
    cfg = (await get("authority_matrix", DEFAULT_MATRIX)).get("reminders", DEFAULT_MATRIX["reminders"])
    t = now()
    reminded = escalated = 0
    async for doc in db.approvals.find({"status": "pending"}):
        role = doc["steps"][doc["current"]]["role"]
        if not doc["steps"][doc["current"]].get("no_holder") and doc.get("company_id") and not await has_holder(
                role, doc["company_id"], doc["requester"]["id"]):
            await db.approvals.update_one({"_id": doc["_id"], "status": "pending", "current": doc["current"]},
                                          {"$set": {f"steps.{doc['current']}.no_holder": True,
                                                    "escalation_role": ESCALATION_ROLE}})
            await notify(title=f"No approver: {doc['title']}", tier="urgent", roles=[ESCALATION_ROLE],
                         body=f"Nobody holds {role.replace('_', ' ')} for this company; you can decide it",
                         link=f"/approvals/{doc['_id']}", entity="approval", entity_id=doc["_id"])
            doc["steps"][doc["current"]]["no_holder"] = True
        age = t - doc["step_started_at"]
        if age >= timedelta(hours=cfg["escalate_after_hours"]) and not doc.get("escalated_at"):
            await notify(title=f"Overdue approval: {doc['title']}", tier="urgent", roles=[cfg["escalate_to_role"]],
                         body=f"Waiting on {role.replace('_', ' ')} for {int(age.total_seconds() // 3600)}h",
                         link=f"/approvals/{doc['_id']}", entity="approval", entity_id=doc["_id"])
            await db.approvals.update_one({"_id": doc["_id"]}, {"$set": {"escalated_at": t, "escalation_role": cfg["escalate_to_role"]}})
            escalated += 1
        elif age >= timedelta(hours=cfg["remind_after_hours"]) and not doc.get("reminded_at"):
            await notify(title=f"Reminder: approval waiting: {doc['title']}", roles=[role],
                         link=f"/approvals/{doc['_id']}", entity="approval", entity_id=doc["_id"],
                         company_id=doc.get("company_id"))
            await db.approvals.update_one({"_id": doc["_id"]}, {"$set": {"reminded_at": t}})
            reminded += 1
    return {"reminded": reminded, "escalated": escalated}


async def ensure_indexes():
    """One pending approval per document. Older duplicate pending chains (from before this index) are superseded."""
    dupes = db.approvals.aggregate([
        {"$match": {"status": "pending"}},
        {"$group": {"_id": {"t": "$doc_type", "d": "$doc_id"}, "ids": {"$push": "$_id"}, "n": {"$sum": 1}}},
        {"$match": {"n": {"$gt": 1}}}])
    async for g in dupes:
        keep = await db.approvals.find_one({"_id": {"$in": g["ids"]}}, sort=[("created_at", 1)])
        await db.approvals.update_many({"_id": {"$in": [i for i in g["ids"] if i != keep["_id"]]}},
                                       {"$set": {"status": "superseded"}})
    await db.approvals.create_index([("doc_type", 1), ("doc_id", 1)], unique=True, name="one_pending_per_doc",
                                    partialFilterExpression={"status": "pending"})
