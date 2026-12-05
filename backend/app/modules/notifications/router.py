from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.core import audit
from app.core.db import db
from app.core.ids import now
from app.core.notifications import TIERS, notify
from app.core.rbac import require
from app.modules.auth.deps import current_user
from app.modules.common import out

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
async def mine(user: dict = Depends(current_user), unread: bool = False, tier: str | None = None,
               limit: int = Query(50, le=500)):
    q: dict = {"user_id": user["_id"]}
    if unread:
        q["read"] = False
    if tier:
        q["tier"] = tier
    items = [out(n) async for n in db.notifications.find(q).sort("created_at", -1).limit(limit)]
    return {"items": items}


@router.get("/unread-count")
async def unread_count(user: dict = Depends(current_user)):
    # one covered aggregate on (user_id, read, tier) instead of a count per tier; polled by every open page (PLT-09)
    counts = dict.fromkeys(TIERS, 0)
    async for g in db.notifications.aggregate([{"$match": {"user_id": user["_id"], "read": False}},
                                               {"$group": {"_id": "$tier", "n": {"$sum": 1}}}]):
        if g["_id"] in counts:
            counts[g["_id"]] = g["n"]
    return {"total": sum(counts.values()), **counts}


@router.post("/{nid}/read")
async def mark_read(nid: str, user: dict = Depends(current_user)):
    r = await db.notifications.update_one({"_id": nid, "user_id": user["_id"]}, {"$set": {"read": True, "read_at": now()}})
    if not r.matched_count:
        raise HTTPException(404, "Not found")
    return {"ok": True}


@router.post("/read-all")
async def mark_all(user: dict = Depends(current_user)):
    r = await db.notifications.update_many({"user_id": user["_id"], "read": False}, {"$set": {"read": True, "read_at": now()}})
    return {"updated": r.modified_count}


class BroadcastIn(BaseModel):
    title: str
    body: str = ""
    tier: str = "admin"
    roles: list[str] | None = None
    user_ids: list[str] | None = None
    link: str | None = None


@router.post("/broadcast")
async def broadcast(body: BroadcastIn, user: dict = Depends(require("admin", "create"))):
    if body.tier not in TIERS:
        raise HTTPException(400, f"tier must be one of {TIERS}")
    if not body.roles and not body.user_ids:
        body.roles = [r["_id"] async for r in db.roles.find({}, {"_id": 1})]
    sent = await notify(title=body.title, body=body.body, tier=body.tier, roles=body.roles, user_ids=body.user_ids,
                        link=body.link)
    await audit.log(user, "notification.broadcast", "notification", None, after=body.model_dump(), meta={"sent": sent})
    return {"sent": sent}
