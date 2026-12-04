"""Idempotent writes for the mobile app's offline queue (MOB-05).

A client that sends `Idempotency-Key: <uuid>` on a POST / PUT / PATCH / DELETE gets the same answer if it replays the
same request later (lost connection, app killed mid-sync): the first response is stored per signed-in user and key and
returned again without running the handler twice. Keys are scoped to the user in the bearer token, so one user's key can
never replay another's response. A replay on a different method or path is refused (422). While the first request is
still running a replay gets 409, and server errors (5xx) are not stored so the client can retry. Rows expire after
`TTL_DAYS`. Requests without the header behave exactly as before."""

import hashlib
import logging

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from pymongo.errors import DuplicateKeyError

from app.core.db import db
from app.core.ids import now
from app.core.security import read_token

log = logging.getLogger(__name__)

HEADER = "idempotency-key"
METHODS = {"POST", "PUT", "PATCH", "DELETE"}
TTL_DAYS = 7
MAX_STORED = 1_000_000  # bytes; larger answers run normally and are not replayed
REPLAY_HEADER = "Idempotent-Replay"


async def ensure_indexes():
    await db.idempotency_keys.create_index("at", expireAfterSeconds=TTL_DAYS * 86400)


def _subject(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        return None
    token = auth[7:].strip()
    for typ in ("access", "portal"):
        try:
            return f"{typ}:{read_token(token, typ)['sub']}"
        except Exception:
            continue
    return None


async def middleware(request: Request, call_next):
    key = (request.headers.get(HEADER) or "").strip()
    if request.method not in METHODS or not key or not request.url.path.startswith("/api/"):
        return await call_next(request)
    if not (8 <= len(key) <= 100):
        return JSONResponse({"detail": "Idempotency-Key must be 8 to 100 characters"}, status_code=400)
    sub = _subject(request)
    if not sub:  # not signed in: the handler answers 401 itself; nothing to store against
        return await call_next(request)
    rid = hashlib.sha256(f"{sub}|{key}".encode()).hexdigest()
    target = f"{request.method} {request.url.path}"
    try:
        await db.idempotency_keys.insert_one({"_id": rid, "target": target, "state": "running", "at": now()})
    except DuplicateKeyError:
        prev = await db.idempotency_keys.find_one({"_id": rid})
        if not prev:  # expired between insert and read
            return await call_next(request)
        if prev["target"] != target:
            return JSONResponse({"detail": "This Idempotency-Key was already used for a different request"}, status_code=422)
        if prev["state"] != "done":
            return JSONResponse({"detail": "The original request is still being processed; retry shortly"}, status_code=409)
        return Response(prev["body"], status_code=prev["status"], media_type=prev.get("media_type"),
                        headers={REPLAY_HEADER: "true"})
    try:
        response = await call_next(request)
    except Exception:
        await db.idempotency_keys.delete_one({"_id": rid})
        raise
    body = b""
    async for chunk in response.body_iterator:
        body += chunk if isinstance(chunk, bytes) else chunk.encode()
    if response.status_code >= 500 or len(body) > MAX_STORED:
        await db.idempotency_keys.delete_one({"_id": rid})
    else:
        await db.idempotency_keys.update_one({"_id": rid}, {"$set": {
            "state": "done", "status": response.status_code, "body": body,
            "media_type": response.headers.get("content-type"), "done_at": now()}})
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(body, status_code=response.status_code, headers=headers)
