"""GET /api/events/stream: server-sent events for the signed-in person (P18A)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.core import events
from app.core.auth import current_user

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/stream")
async def live(request: Request, user: dict = Depends(current_user)):
    sub = events.hub.attach(user)
    headers = {"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
    return StreamingResponse(events.stream(sub, request.is_disconnected), media_type="text/event-stream", headers=headers)
