"""Idempotent writes for the mobile app's offline queue (MOB-05).

A client that sends `Idempotency-Key: <uuid>` on a POST / PUT / PATCH / DELETE gets the same answer if it replays the
same request later (lost connection, app killed mid-sync): the first successful response is stored per signed-in user
and key and returned again without running the handler twice. Keys are scoped to the user in the bearer token, so one
user's key can never replay another's response. A replay on a different method or path is refused (422).

Only successes (2xx and 3xx) are stored. A refusal (4xx) or a server error (5xx) frees the key, so the phone's Retry
with the same key runs the request again once the reason is fixed. While the first request is still running, a replay
waits up to `WAIT_S` for it to finish and then gets its answer (or 409 if it is still running). A `running` row older
than `STALE_S` was abandoned (the process died mid-request) and is replaced. Rows expire after `TTL_DAYS`. Requests
without the header behave exactly as before."""

import asyncio
import hashlib
import logging
from datetime import timezone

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
WAIT_S = 5.0     # a replay while the first request runs waits this long for its answer
POLL_S = 0.25
STALE_S = 120    # a "running" row older than this was abandoned


async def ensure_indexes():
    await db.idempotency_keys.create_index("at", expireAfterSeconds=TTL_DAYS * 86400)


async def _subject(request: Request) -> str | None:
    """Who is asking, only for a token whose device session is still live (P25, SEC-B2-14): a signed-out or revoked
    token never gets a stored reply back."""
    auth = request.headers.get("authorization") or ""
    if not auth.lower().startswith("bearer "):
        return None
    token = auth[7:].strip()
    for typ in ("access", "portal"):
        try:
            data = read_token(token, typ)
        except Exception:
            continue
        if not data.get("sid") or not await db.auth_sessions.find_one({"_id": data["sid"], "user_id": data["sub"]}, {"_id": 1}):
            return None
        return f"{typ}:{data['sub']}"
    return None


def _age_s(row: dict) -> float:
    at = row.get("at")
    if not at:
        return 0.0
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return (now() - at).total_seconds()


async def _settled(rid: str, target: str) -> dict | None:
    """The stored row once it is done, waiting up to WAIT_S while the first request runs. None when the key is free
    again (expired, freed by a refusal, or an abandoned `running` row, which is deleted here)."""
    waited = 0.0
    while True:
        prev = await db.idempotency_keys.find_one({"_id": rid})
        if not prev or prev["state"] == "done" or prev["target"] != target:
            return prev
        if _age_s(prev) > STALE_S:
            await db.idempotency_keys.delete_one({"_id": rid, "state": "running", "at": prev["at"]})
            return None
        if waited >= WAIT_S:
            return prev
        await asyncio.sleep(POLL_S)
        waited += POLL_S


async def middleware(request: Request, call_next):
    key = (request.headers.get(HEADER) or "").strip()
    if request.method not in METHODS or not key or not request.url.path.startswith("/api/"):
        return await call_next(request)
    if not (8 <= len(key) <= 100):
        return JSONResponse({"detail": "Idempotency-Key must be 8 to 100 characters"}, status_code=400)
    sub = await _subject(request)
    if not sub:  # not signed in: the handler answers 401 itself; nothing to store against
        return await call_next(request)
    rid = hashlib.sha256(f"{sub}|{key}".encode()).hexdigest()
    target = f"{request.method} {request.url.path}"
    claimed = False
    for _ in range(2):
        try:
            await db.idempotency_keys.insert_one({"_id": rid, "target": target, "state": "running", "at": now()})
            claimed = True
            break
        except DuplicateKeyError:
            prev = await _settled(rid, target)
            if not prev:  # expired, freed by a refusal, or abandoned: claim it again
                continue
            if prev["target"] != target:
                return JSONResponse({"detail": "This Idempotency-Key was already used for a different request"},
                                    status_code=422)
            if prev["state"] != "done":
                return JSONResponse({"detail": "The original request is still being processed; retry shortly"},
                                    status_code=409)
            return Response(prev["body"], status_code=prev["status"], media_type=prev.get("media_type"),
                            headers={REPLAY_HEADER: "true"})
    if not claimed:
        return JSONResponse({"detail": "The original request is still being processed; retry shortly"}, status_code=409)
    try:
        response = await call_next(request)
    except Exception:
        await db.idempotency_keys.delete_one({"_id": rid})
        raise
    body = b""
    async for chunk in response.body_iterator:
        body += chunk if isinstance(chunk, bytes) else chunk.encode()
    # P24 (SEC-B-20): sign-in, password and session replies carry fresh access tokens; never keep them in the database
    if response.status_code >= 400 or len(body) > MAX_STORED or request.url.path.startswith(("/api/auth/", "/api/portal/")):
        await db.idempotency_keys.delete_one({"_id": rid})
    else:
        await db.idempotency_keys.update_one({"_id": rid}, {"$set": {
            "state": "done", "status": response.status_code, "body": body,
            "media_type": response.headers.get("content-type"), "done_at": now()}})
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(body, status_code=response.status_code, headers=headers)
