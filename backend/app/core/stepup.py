"""P22 step-up: proof that the person holding a signed-in device is the account holder, just now.

After a passkey or the password is checked (`modules/auth/passkeys.py`), the person gets a short-lived, single-use token
(`typ: "stepup"`, a `purpose` such as "clock") that the client sends as the `X-Step-Up` header with the one write it
protects. A protected route calls `check()` (None when no token was sent) and `consume()` once the write went through,
so a token can never be replayed. The used token ids live in `stepup_used` until they would have expired anyway."""

import jwt
from fastapi import HTTPException, Request
from pymongo.errors import DuplicateKeyError

from app.core.db import db
from app.core.ids import new_id, now
from app.core.security import make_token, read_token

PURPOSES = {"clock", "passkey", "mcp_token"}
HEADER = "x-step-up"


def issue(user: dict, purpose: str, method: str, minutes: int = 5) -> dict:
    if purpose not in PURPOSES:
        raise HTTPException(422, "Unknown step-up purpose")
    jti = new_id("stp")
    token = make_token(user["_id"], "stepup", max(1, min(int(minutes or 5), 30)), purpose=purpose, method=method, jti=jti)
    return {"token": token, "method": method, "purpose": purpose, "expires_in": max(1, min(int(minutes or 5), 30)) * 60}


async def check(request: Request, user: dict, purpose: str, *, token: str | None = None, soft: bool = False) -> dict | None:
    """The step-up sent with this request (the header, or `token` from the body), checked: None when none was sent;
    403 when one was sent but is expired, for another person or purpose, or already used (the client then asks again).
    `soft`: a bad token counts as none (a write replayed from the offline outbox long after it was confirmed)."""
    raw = (token if token is not None else (request.headers.get(HEADER) or "")).strip()
    if not raw:
        return None
    if soft:
        try:
            return await check(request, user, purpose, token=raw)
        except HTTPException:
            return None
    try:
        data = read_token(raw, "stepup")
    except jwt.PyJWTError:
        raise HTTPException(403, {"code": "reauth_expired", "message": "That confirmation expired. Confirm it's you again."})
    if data.get("sub") != user["_id"] or data.get("purpose") != purpose:
        raise HTTPException(403, {"code": "reauth_expired", "message": "That confirmation is not for this. Confirm it's you again."})
    if await db.stepup_used.find_one({"_id": data.get("jti")}, {"_id": 1}):
        raise HTTPException(403, {"code": "reauth_expired", "message": "That confirmation was already used. Confirm it's you again."})
    return {"jti": data.get("jti"), "method": data.get("method"), "exp": data.get("exp")}


async def claim(proof: dict | None) -> None:
    """P25 (SEC-B2-21): take the step-up before the write, atomically, so two requests can't share one. A second
    request with the same token gets the same 403 as a used one. `release` gives it back when the write is refused."""
    if not proof or not proof.get("jti"):
        return
    from datetime import datetime, timezone
    exp = proof.get("exp")
    expires = datetime.fromtimestamp(exp, tz=timezone.utc) if isinstance(exp, (int, float)) else now()
    try:
        await db.stepup_used.insert_one({"_id": proof["jti"], "at": now(), "expires_at": expires})
    except DuplicateKeyError:
        raise HTTPException(403, {"code": "reauth_expired", "message": "That check was already used. Confirm it's you again."})


async def release(proof: dict | None) -> None:
    if proof and proof.get("jti"):
        await db.stepup_used.delete_one({"_id": proof["jti"]})


async def consume(proof: dict | None) -> None:
    """Mark a checked step-up used. Called after the protected write went through, so a refusal (a missing reason, say)
    leaves it usable for the retry."""
    if not proof or not proof.get("jti"):
        return
    from datetime import datetime, timezone
    exp = proof.get("exp")
    expires = datetime.fromtimestamp(exp, tz=timezone.utc) if isinstance(exp, (int, float)) else now()
    try:
        await db.stepup_used.insert_one({"_id": proof["jti"], "at": now(), "expires_at": expires})
    except DuplicateKeyError:
        pass
