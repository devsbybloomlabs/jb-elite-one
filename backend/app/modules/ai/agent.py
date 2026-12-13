"""JB AI, the in-app assistant (P14E): `/api/ai/agent/*`. Anyone whose role includes JB AI (the `ai` module) may chat;
what the assistant can read or propose is limited to what that user's roles allow (see app/ai/agent/catalog.py). Writes run only after the same
user confirms the proposed action."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.ai.agent import catalog as cat
from app.ai.agent import service
from app.core import quota
from app.core.db import db
from app.core.rbac import module_enabled, require

router = APIRouter(prefix="/ai/agent", tags=["ai"])


async def ace_user(user: dict = Depends(require("ai"))) -> dict:
    """The same check the UI makes before it shows JB AI: the role must include it, and it must be switched on."""
    if not await module_enabled("ai"):
        raise HTTPException(403, "This part of the system is switched off")
    return user


def _token(request: Request) -> str:
    return request.headers["authorization"][7:]


class ChatIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = None


@router.post("/chat")
async def chat(body: ChatIn, request: Request, user: dict = Depends(ace_user), _q: dict = Depends(quota.limit("agent_chat", 30, model=True))):
    """Ask JB AI. Reads run as you and come back as tool steps; changes come back as proposals to confirm."""
    return await service.chat(request.app, user, _token(request), body.message.strip(), body.session_id)


@router.post("/actions/{action_id}/confirm")
async def confirm_action(action_id: str, request: Request, user: dict = Depends(ace_user)):
    """Run a proposed change as you."""
    return await service.confirm(request.app, user, _token(request), action_id)


@router.post("/actions/{action_id}/cancel")
async def cancel_action(action_id: str, user: dict = Depends(ace_user)):
    return await service.cancel(user, action_id)


@router.get("/tools")
async def tools(request: Request, user: dict = Depends(ace_user), q: str | None = None, module: str | None = None,
                limit: int = Query(100, ge=1, le=500)):
    """The tools this user's roles allow, grouped by module (the catalog is built from the API routes)."""
    mine = await cat.available(request.app, user)
    if module:
        mine = [t for t in mine if t.module == module]
    if q:
        mine = cat.search(mine, q, limit=limit)
    groups: dict[str, int] = {}
    for t in mine:
        groups[t.module] = groups.get(t.module, 0) + 1
    return {"total": len(mine), "modules": groups, "items": [t.public() for t in mine[:limit]],
            "denied": len(cat.catalog(request.app).denied)}


@router.get("/sessions")
async def sessions(user: dict = Depends(ace_user), limit: int = Query(20, ge=1, le=100)):
    rows = db.ai_agent_sessions.find({"user_id": user["_id"]}, {"title": 1, "updated_at": 1}).sort("updated_at", -1).limit(limit)
    return {"items": [{"id": s["_id"], "title": s["title"], "updated_at": s["updated_at"]} async for s in rows]}


@router.get("/sessions/{sid}")
async def session(sid: str, user: dict = Depends(ace_user)):
    s = await db.ai_agent_sessions.find_one({"_id": sid, "user_id": user["_id"]})
    if not s:
        raise HTTPException(404, "Not found")
    actions = {a["_id"]: a async for a in db.ai_agent_actions.find({"session_id": sid, "user_id": user["_id"]})}
    turns = s["turns"]
    for t in turns:  # show each proposal's current state (confirmed, cancelled...) not the one it was made in
        for st in t.get("steps") or []:
            a = actions.get(st.get("action_id"))
            if a:
                st["status"] = a["status"]
                st["summary"] = a.get("result_summary") or st.get("summary")
    return {"id": sid, "title": s["title"], "turns": turns}


@router.delete("/sessions/{sid}")
async def delete_session(sid: str, user: dict = Depends(ace_user)):
    res = await db.ai_agent_sessions.delete_one({"_id": sid, "user_id": user["_id"]})
    if not res.deleted_count:
        raise HTTPException(404, "Not found")
    return {"deleted": sid}
