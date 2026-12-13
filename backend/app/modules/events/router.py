"""GET /api/events/stream: server-sent events for the signed-in person (P18A)."""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.core import events
from app.core.auth import current_user

router = APIRouter(prefix="/events", tags=["events"])
MAX_STREAMS = 5  # P28 (SEC4-5): each stream holds a queue and a connection of the single process


@router.get("/stream")
async def live(request: Request, user: dict = Depends(current_user)):
    if sum(1 for s in events.hub.subs if s.user.get("_id") == user.get("_id")) >= MAX_STREAMS:
        raise HTTPException(429, "Too many open live connections for this account. Close another tab and retry.")
    sub = events.hub.attach(user)
    headers = {"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
    return StreamingResponse(events.stream(sub, request.is_disconnected), media_type="text/event-stream", headers=headers)
