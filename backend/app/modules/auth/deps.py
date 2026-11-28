"""Request authentication. `current_user` is the dependency every protected route uses."""

import jwt
from fastapi import Depends, HTTPException, Request

from app.core import config
from app.core.db import db
from app.core.security import read_token


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:]
    # allow ?token= for file downloads opened in a new tab (exports, stored documents)
    if request.url.path.startswith(("/api/export/", "/api/files/")) and request.query_params.get("token"):
        return request.query_params["token"]
    raise HTTPException(401, "Not signed in")


async def mfa_required_for(user: dict) -> bool:
    if user.get("mfa_required"):
        return True
    if not user.get("role_ids"):
        return False
    roles = db.roles.find({"_id": {"$in": user["role_ids"]}, "mfa_required": True}, {"_id": 1})
    return bool(await roles.to_list(1))


async def _load(request: Request) -> dict:
    try:
        data = read_token(_bearer(request), "access")
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired or invalid")
    user = await db.users.find_one({"_id": data["sub"]})
    if not user or not user.get("active", True):
        raise HTTPException(401, "Account disabled")
    if user.get("token_version", 0) != data.get("tv", 0):
        raise HTTPException(401, "Session revoked")
    request.state.user = user
    return user


async def current_user_allow_setup(request: Request) -> dict:
    """Authenticated, but MFA enrolment may still be pending (auth routes only)."""
    return await _load(request)


async def current_user(user: dict = Depends(current_user_allow_setup)) -> dict:
    if config.MFA_ENFORCE and not user.get("mfa_enabled") and await mfa_required_for(user):
        raise HTTPException(403, "mfa_setup_required")
    return user


def public_user(user: dict) -> dict:
    hidden = {"password_hash", "mfa_secret_enc", "mfa_pending_secret_enc", "token_version"}
    out = {k: v for k, v in user.items() if k not in hidden}
    out["id"] = out.pop("_id")
    return out
