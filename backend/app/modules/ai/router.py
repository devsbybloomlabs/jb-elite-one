from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.ai import gateway, review_view
from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.core.rbac import can, require
from app.core.auth import current_user
from app.modules.common import out

router = APIRouter(prefix="/ai", tags=["ai"])


def _covers(user: dict, item: dict) -> bool:
    companies = user.get("company_ids") or []
    return not item.get("company_id") or "*" in companies or item["company_id"] in companies


@router.get("/reviews")
async def reviews(user: dict = Depends(current_user), status: str = "open", mine: bool = True,
                  limit: int = Query(50, ge=1, le=500), action: str | None = Query(None, pattern=r"^[a-z_]{2,60}$")):
    """Super admins may list everything; everyone else sees only reviews for them or their roles, within their
    companies, because review context carries customer email and Teams text. `action` narrows to one kind (e.g.
    `offline_review`, linked from People Hub > Attendance)."""
    q: dict = {"status": status}
    if action:
        q["action"] = action
    # A role that only views JB AI (hr_officer, staff) sees the items sent to it and nothing a colleague holds (PLAT-28)
    team = "super_admin" in user.get("role_ids", []) or await can(user, "ai", "create")
    if not team:
        mine = True
    if "super_admin" not in user.get("role_ids", []):
        q["$or"] = [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": user.get("role_ids", [])}},
                    {"route_to_role": {"$in": user.get("role_ids", [])}}] if not mine else \
            [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": user.get("role_ids", [])}}]
        companies = user.get("company_ids") or []
        if "*" not in companies:
            q["company_id"] = {"$in": companies + [None]}
    elif mine:
        q["$or"] = [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": user.get("role_ids", [])}}]
    return {"items": [await _shape(r) async for r in db.ai_reviews.find(q).sort("created_at", -1).limit(limit)],
            "team": team, "all": "super_admin" in user.get("role_ids", [])}


async def _shape(r: dict) -> dict:
    """The stored review plus a plain-words `view` (what it is, the proposal, sources, rule) and who is involved."""
    d = out(r)
    d["view"] = await review_view.present(r)
    ids = [x for x in (r.get("assigned_to"), r.get("resolved_by")) if x]
    names = {u["_id"]: u.get("name") async for u in db.users.find({"_id": {"$in": ids}}, {"name": 1})} if ids else {}
    d["assigned_name"] = names.get(r.get("assigned_to"))
    d["resolved_name"] = names.get(r.get("resolved_by"))
    d["route_role_label"] = (r.get("route_to_role") or "").replace("_", " ")
    return d


@router.get("/reviews/{rid}")
async def review_one(rid: str, user: dict = Depends(current_user)):
    item = await db.ai_reviews.find_one({"_id": rid})
    if not item:
        raise HTTPException(404, "Not found")
    roles = user.get("role_ids", [])
    if "super_admin" not in roles and item.get("assigned_to") != user["_id"] and item.get("route_to_role") not in roles:
        raise HTTPException(403, "Not assigned to you")
    if "super_admin" not in roles and not _covers(user, item):
        raise HTTPException(403, "Not assigned to you")
    return await _shape(item)


# P25 (SEC-B2-8): a reviewer may correct what the AI proposed (lines, wording, a category), never who or what it acts
# on: the recipient, the tool, the record ids and the company stay as proposed.
PINNED = {"to", "cc", "bcc", "tool", "input", "id", "company_id", "customer_code", "supplier_id", "po_id", "po_number",
          "order_id", "so_id", "so_number", "shipment_id", "invoice_id", "message_id", "ticket_id", "user_id", "employee_id"}


def _final(proposed, edited):
    if edited is None:
        return proposed
    if isinstance(proposed, dict):
        if not isinstance(edited, dict):
            raise HTTPException(422, "The edit must keep the shape of the proposal")
        return {**proposed, **{k: v for k, v in edited.items() if k not in PINNED}}
    if proposed is not None and type(edited) is not type(proposed):
        raise HTTPException(422, "The edit must keep the shape of the proposal")
    return edited


class ResolveIn(BaseModel):
    approve: bool
    comment: str | None = None
    edited: Any = None


@router.post("/reviews/{rid}/resolve")
async def resolve(rid: str, body: ResolveIn, user: dict = Depends(current_user)):
    item = await db.ai_reviews.find_one({"_id": rid})
    if not item:
        raise HTTPException(404, "Not found")
    if item["status"] != "open":
        raise HTTPException(409, "Already resolved")
    allowed = item.get("assigned_to") == user["_id"] or item["route_to_role"] in user.get("role_ids", []) \
        or "super_admin" in user.get("role_ids", [])
    if not allowed or ("super_admin" not in user.get("role_ids", []) and not _covers(user, item)):
        raise HTTPException(403, "Not assigned to you")
    update = {"status": "approved" if body.approve else "rejected", "resolved_by": user["_id"], "resolved_at": now(),
              "comment": body.comment, "final": _final(item.get("proposed"), body.edited)}
    claimed = await db.ai_reviews.update_one({"_id": rid, "status": "open"}, {"$set": update})
    if not claimed.modified_count:
        raise HTTPException(409, "Already resolved")
    await audit.log(user, f"ai_review.{update['status']}", "ai_review", rid, before={"status": "open"},
                    after={"status": update["status"]}, reason=body.comment, company_id=item.get("company_id"))
    result = await gateway.run_resolved({**item, **update}, body.approve, update["final"], user)
    return {"id": rid, **update, "result": result}


class DecideIn(BaseModel):
    action: str
    confidence: float | None = None
    proposed: Any = None
    context: dict | None = None
    within_rulebook: bool = True
    summary: str = ""


@router.post("/decide")
async def decide(body: DecideIn, user: dict = Depends(require("admin", "edit"))):
    """Run an action through the gateway (used by modules; exposed for admin testing only: the caller chooses the payload,
    so anyone else could queue a forged AI review whose resolve handler then acts on it)."""
    return await gateway.decide(body.action, confidence=body.confidence, proposed=body.proposed, context=body.context,
                                within_rulebook=body.within_rulebook, summary=body.summary)


@router.get("/always-human")
async def always_human(user: dict = Depends(current_user)):
    return {"actions": gateway.ALWAYS_HUMAN}


@router.get("/providers")
async def providers(user: dict = Depends(require("admin"))):
    """Provider status for the integrations hub and the AI usage page, plus the routing table in force."""
    from app.ai import router as ai_router
    return {"providers": await ai_router.provider_status(), "routing": await ai_router.load_routing()}


@router.post("/providers/{key}/test")
async def provider_test(key: str, user: dict = Depends(require("admin"))):
    from app.ai import router as ai_router
    return await ai_router.test_provider(key)
