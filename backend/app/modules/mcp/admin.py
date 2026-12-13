"""Control Room side of MCP (P26C): `/api/admin/mcp`.

Servers JB AI may use: the built-in Bloom Connect and Microsoft 365 plus servers an admin adds. Each shows up as a card in
Integrations (Save, Test, history). Here: add or remove a custom server, see its discovered tools and set the policy
(switch a tool off, force it to read or write, make the whole server read-only), and see or revoke anyone's personal
access tokens."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.ai.mcp import servers
from app.core import audit, integrations, settings_store
from app.core.db import db
from app.core.ids import now
from app.core.rbac import MODULE_KEYS, require

from .tokens import public, revoke_token

router = APIRouter(prefix="/admin/mcp", tags=["admin"])


@router.get("/servers")
async def list_servers(user: dict = Depends(require("admin", "view"))):
    out = []
    for key in servers.all_keys():
        spec = servers.spec_of(key)
        found = servers._cache.get(key) or {}
        out.append({"key": key, "card": f"mcp_{key}", "name": spec["name"], "builtin": key in servers.BUILTIN, "mode": servers.mode_of(key),
                    "tools": len(found.get("tools") or []), "ok": found.get("ok")})
    return {"items": out}


@router.get("/servers/{key}/tools")
async def tools(key: str, refresh: bool = False, user: dict = Depends(require("admin", "view"))):
    if not servers.spec_of(key):
        raise HTTPException(404, "Unknown server")
    return await servers.describe(key, force=refresh)


class PolicyIn(BaseModel):
    denied: list[str] = Field(default_factory=list, max_length=500)
    kinds: dict[str, str] = Field(default_factory=dict)  # tool -> read | write
    read_only: bool = False
    module: str = ""  # P27 (SEC3-5): who may use the server's tools: people who can view this module ("" = the default)


@router.put("/servers/{key}/policy")
async def set_policy(key: str, body: PolicyIn, user: dict = Depends(require("admin", "edit"))):
    if not servers.spec_of(key):
        raise HTTPException(404, "Unknown server")
    if any(v not in ("read", "write") for v in body.kinds.values()):
        raise HTTPException(422, "A tool is either read or write")
    if body.module and body.module not in MODULE_KEYS:
        raise HTTPException(422, "Unknown module")
    doc = {"denied": sorted(set(body.denied)), "kinds": body.kinds, "read_only": body.read_only, "module": body.module or None,
           "updated_at": now()}
    await db.mcp_policies.update_one({"_id": key}, {"$set": doc}, upsert=True)
    await audit.log(user, "mcp.policy", "mcp_server", key, after={"denied": doc["denied"], "kinds": doc["kinds"], "read_only": doc["read_only"], "module": doc["module"]})
    return await servers.describe(key)


class ServerIn(BaseModel):
    key: str = Field(..., min_length=2, max_length=16)
    name: str = Field(..., min_length=2, max_length=60)
    url: str = ""
    token: str = ""
    auth: str = "bearer"  # bearer | x-api-key
    mode: str = "live"  # live | mock


@router.post("/servers")
async def add_server(body: ServerIn, user: dict = Depends(require("admin", "edit"))):
    key = body.key.strip().lower()
    if not servers.KEY_RX.match(key) or key in servers.all_keys():
        raise HTTPException(422, "Pick a short lowercase name (letters and digits) that is not already used")
    if body.auth not in ("bearer", "x-api-key") or body.mode not in ("live", "mock"):
        raise HTTPException(422, "Unknown auth or mode")
    if body.mode == "live" and not body.url.startswith(("http://", "https://")):
        raise HTTPException(422, "The server address must start with https://")
    await db.mcp_servers.insert_one({"_id": key, "name": body.name.strip(), "auth": body.auth, "created_at": now(),
                                     "created_by": user["_id"]})
    servers.CUSTOM[key] = {"name": body.name.strip(), "auth": body.auth}
    servers.define_custom(key)
    p = servers.custom_prefix(key)
    await settings_store.save(f"{p}_MODE", body.mode, user)
    if body.url:
        await settings_store.save(f"{p}_URL", body.url.strip(), user)
    if body.token:
        await settings_store.save(f"{p}_TOKEN", body.token.strip(), user)
    from app.integrations import mcp_hub
    mcp_hub.register_server(key)
    await audit.log(user, "mcp.server_added", "mcp_server", key, after={"name": body.name, "mode": body.mode})
    return {"key": key, "card": f"mcp_{key}"}


@router.delete("/servers/{key}")
async def remove_server(key: str, user: dict = Depends(require("admin", "edit"))):
    if key in servers.BUILTIN or key not in servers.CUSTOM:
        raise HTTPException(404, "Only servers you added can be removed")
    p = servers.custom_prefix(key)
    for n in (f"{p}_URL", f"{p}_TOKEN", f"{p}_MODE"):
        await settings_store.clear(n, user)
    await db.mcp_servers.delete_one({"_id": key})
    await db.mcp_policies.delete_one({"_id": key})
    servers.CUSTOM.pop(key, None)
    servers.invalidate(key)
    integrations.REGISTRY.pop(f"mcp_{key}", None)
    await audit.log(user, "mcp.server_removed", "mcp_server", key)
    return {"removed": key}


@router.get("/tokens")
async def all_tokens(user: dict = Depends(require("admin", "view"))):
    from app.modules.mcp.tokens import listed  # FLOW3-19: revoked or expired for over 30 days drop out
    rows = await db.mcp_tokens.find(listed()).sort("created_at", -1).to_list(300)
    names = {u["_id"]: u.get("name") or u.get("email") async for u in db.users.find({"_id": {"$in": list({r["user_id"] for r in rows})}}, {"name": 1, "email": 1})}
    return {"items": [public({**t, "user_name": names.get(t["user_id"], "Unknown")}) for t in rows]}


@router.delete("/tokens/{token_id}")
async def revoke_any(token_id: str, user: dict = Depends(require("admin", "edit"))):
    return await revoke_token(token_id, user, owner_only=False)
