from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.ai import gateway
from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.core.rbac import require
from app.core.auth import current_user
from app.modules.common import out

router = APIRouter(prefix="/ai", tags=["ai"])


def _covers(user: dict, item: dict) -> bool:
    companies = user.get("company_ids") or []
    return not item.get("company_id") or "*" in companies or item["company_id"] in companies


@router.get("/reviews")
async def reviews(user: dict = Depends(current_user), status: str = "open", mine: bool = True,
                  limit: int = Query(50, ge=1, le=500)):
    """Super admins may list everything; everyone else sees only reviews for them or their roles, within their
    companies, because review context carries customer email and Teams text."""
    q: dict = {"status": status}
    if "super_admin" not in user.get("role_ids", []):
        q["$or"] = [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": user.get("role_ids", [])}},
                    {"route_to_role": {"$in": user.get("role_ids", [])}}] if not mine else \
            [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": user.get("role_ids", [])}}]
        companies = user.get("company_ids") or []
        if "*" not in companies:
            q["company_id"] = {"$in": companies + [None]}
    elif mine:
        q["$or"] = [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": user.get("role_ids", [])}}]
    return {"items": [out(r) async for r in db.ai_reviews.find(q).sort("created_at", -1).limit(limit)]}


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
              "comment": body.comment, "final": body.edited if body.edited is not None else item["proposed"]}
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
async def decide(body: DecideIn, user: dict = Depends(require("ai", "create"))):
    """Run an action through the gateway (used by modules; exposed for admin testing)."""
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
