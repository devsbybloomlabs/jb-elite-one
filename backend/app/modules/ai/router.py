from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.ai import gateway
from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.core.rbac import require
from app.modules.auth.deps import current_user

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/reviews")
async def reviews(user: dict = Depends(current_user), status: str = "open", mine: bool = True,
                  limit: int = Query(50, le=500)):
    q: dict = {"status": status}
    if mine and "super_admin" not in user.get("role_ids", []):
        q["$or"] = [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": user.get("role_ids", [])}}]
    return {"items": [{**r, "id": r.pop("_id")} async for r in db.ai_reviews.find(q).sort("created_at", -1).limit(limit)]}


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
    if not allowed:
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
