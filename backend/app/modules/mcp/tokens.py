"""Personal access tokens for the JB Elite One MCP server (P26C): `/api/mcp-tokens`.

A token belongs to one person and acts as them: the MCP server maps it to the user, so roles, company scope and the
route's own checks all apply. Only a SHA-256 hash is stored; the token is shown once, when it is made. A token is
read-only or read and write, can be limited to some modules, and always expires. These routes are in the JB AI DENY
list: an agent can never mint or list tokens."""

import hashlib
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core import audit, stepup
from app.core.notifications import notify
from app.core.db import db, register_indexes
from app.core.ids import new_id, now
from app.core.rbac import MODULE_KEYS, module_enabled, require

router = APIRouter(prefix="/mcp-tokens", tags=["mcp"])

PREFIX = "jbmcp_"
SCOPES = ("read", "write")
EXPIRY_DAYS = (30, 90, 365)
WRITE_MAX_DAYS = 90  # P27 (SEC3-3): a read and write token lives at most 90 days
MAX_ACTIVE = 10
HIDE_AFTER_DAYS = 30
WARN_DAYS = 7  # FLOW3-19: the owner is told this long before a token stops working


@register_indexes
async def _indexes():
    await db.mcp_tokens.create_index("hash", unique=True)
    await db.mcp_tokens.create_index("user_id")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def public(t: dict) -> dict:
    status = "revoked" if t.get("revoked_at") else "expired" if t["expires_at"].replace(tzinfo=None) <= now().replace(tzinfo=None) else "active"
    return {"id": t["_id"], "name": t["name"], "prefix": t["prefix"], "scope": t["scope"], "modules": t.get("modules") or [],
            "messages": bool(t.get("messages")),
            "created_at": t["created_at"], "expires_at": t["expires_at"], "last_used_at": t.get("last_used_at"),
            "uses": t.get("uses", 0), "status": status, **({"user_id": t["user_id"]} if "user_name" in t else {}),
            **({"user_name": t["user_name"]} if "user_name" in t else {})}


async def mcp_user(user: dict = Depends(require("ai"))) -> dict:
    if not await module_enabled("ai"):
        raise HTTPException(403, "This part of the system is switched off")
    return user


class TokenIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=60)
    scope: str = "read"
    expires_days: int = 90
    modules: list[str] = Field(default_factory=list, max_length=20)
    messages: bool = False  # P27 (SEC3-4): a write token may send messages to customers only when this is set


def listed(extra: dict | None = None) -> dict:
    """FLOW3-19: tokens that were revoked or expired more than 30 days ago drop out of the lists (the audit trail keeps them)."""
    cut = now() - timedelta(days=HIDE_AFTER_DAYS)
    return {**(extra or {}), "$and": [{"$or": [{"revoked_at": None}, {"revoked_at": {"$gte": cut}}]}, {"expires_at": {"$gte": cut}}]}


@router.get("")
async def mine(user: dict = Depends(mcp_user)):
    rows = await db.mcp_tokens.find(listed({"user_id": user["_id"]})).sort("created_at", -1).to_list(100)
    return {"items": [public(t) for t in rows]}


@router.post("")
async def create(body: TokenIn, request: Request, user: dict = Depends(mcp_user)):
    """Make a token. The full value is in this reply only; copy it now. Needs "Confirm it's you" (P27, SEC3-3): a
    borrowed or hijacked browser session must not be able to mint a credential that works from anywhere."""
    if body.scope not in SCOPES:
        raise HTTPException(422, "Scope must be read or write")
    if body.expires_days not in EXPIRY_DAYS:
        raise HTTPException(422, f"Expiry must be one of {', '.join(map(str, EXPIRY_DAYS))} days")
    if body.scope == "write" and body.expires_days > WRITE_MAX_DAYS:
        raise HTTPException(422, f"A read and write token can last at most {WRITE_MAX_DAYS} days")
    if body.messages and body.scope != "write":
        raise HTTPException(422, "Only a read and write token can be allowed to send messages")
    bad = [m for m in body.modules if m not in MODULE_KEYS]
    if bad:
        raise HTTPException(422, f"Unknown module: {bad[0]}")
    active = await db.mcp_tokens.count_documents({"user_id": user["_id"], "revoked_at": None, "expires_at": {"$gt": now()}})
    if active >= MAX_ACTIVE:
        raise HTTPException(409, f"You already have {MAX_ACTIVE} active tokens. Revoke one first.")
    proof = await stepup.check(request, user, "mcp_token")
    if not proof:
        raise HTTPException(428, {"code": "reauth_required", "message": "Confirm it's you to make a token."})
    await stepup.claim(proof)
    token = PREFIX + secrets.token_urlsafe(32)
    doc = {"_id": new_id("mtk"), "user_id": user["_id"], "name": body.name.strip(), "hash": hash_token(token),
           "tv": user.get("token_version", 0), "messages": body.messages,
           "prefix": token[:len(PREFIX) + 4], "scope": body.scope, "modules": sorted(set(body.modules)),
           "created_at": now(), "expires_at": now() + timedelta(days=body.expires_days), "last_used_at": None, "uses": 0,
           "revoked_at": None}
    await db.mcp_tokens.insert_one(doc)
    await audit.log(user, "mcp.token_created", "mcp_token", doc["_id"], reason=f"Token '{doc['name']}' ({doc['scope']})",
                    after={"scope": doc["scope"], "modules": doc["modules"], "expires_at": doc["expires_at"]},
                    company_id=(user.get("company_ids") or [None])[0])
    await notify(title="A connected-app token was made", body=f"Token '{doc['name']}' ({doc['scope']}) can use JB Elite One as you. "
                 "If this was not you, revoke it in Account > Settings and change your password.", tier="urgent",
                 user_ids=[user["_id"]], link="/account/settings", entity="mcp_token", entity_id=doc["_id"])
    return {**public(doc), "token": token}


async def revoke_token(token_id: str, user: dict, *, owner_only: bool = True) -> dict:
    f = {"_id": token_id, **({"user_id": user["_id"]} if owner_only else {})}
    t = await db.mcp_tokens.find_one_and_update({**f, "revoked_at": None}, {"$set": {"revoked_at": now()}})
    if not t:
        raise HTTPException(404, "Token not found or already revoked")
    await db.auth_sessions.delete_one({"_id": f"mcp_{token_id}"})
    await audit.log(user, "mcp.token_revoked", "mcp_token", token_id, reason=f"Token '{t['name']}' revoked",
                    company_id=(user.get("company_ids") or [None])[0])
    return {"id": token_id, "status": "revoked"}


@router.delete("/{token_id}")
async def revoke(token_id: str, user: dict = Depends(mcp_user)):
    return await revoke_token(token_id, user)


async def warn_expiring() -> dict:
    """Daily: tell each owner once when one of their tokens will stop working within WARN_DAYS, so a connected Claude or
    Connect bot never just starts answering 401."""
    t = now()
    sent = 0
    async for tk in db.mcp_tokens.find({"revoked_at": None, "expires_at": {"$gt": t, "$lte": t + timedelta(days=WARN_DAYS)},
                                        "expiry_warned_at": {"$exists": False}}):
        res = await db.mcp_tokens.update_one({"_id": tk["_id"], "expiry_warned_at": {"$exists": False}}, {"$set": {"expiry_warned_at": t}})
        if not res.modified_count:
            continue
        await notify(title=f"Connected-app token '{tk['name']}' expires soon",
                     body="It stops working on " + tk["expires_at"].strftime("%b %-d") + ". Make a new token in Account > Settings and update the app that uses it.",
                     tier="urgent", user_ids=[tk["user_id"]], link="/account/settings", entity="mcp_token", entity_id=tk["_id"])
        sent += 1
    return {"warned": sent}


from app.core import jobs  # noqa: E402

jobs.register("mcp_token_expiry", warn_expiring, description="Warn owners 7 days before an MCP token expires (P27)", hour=8, minute=15)
