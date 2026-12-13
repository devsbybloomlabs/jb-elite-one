"""The JB Elite One MCP server (P26C): `POST /api/mcp`, streamable HTTP with JSON-RPC 2.0, stateless.

Sign in with a personal access token (`Authorization: Bearer jbmcp_...`, made in Account > Settings). The token maps to its
owner, and each call runs as that person through the same in-process path JB AI uses (`ai/agent/executor.py`), so roles,
company scope, the routes' own checks and audit all hold. Tools are the JB AI catalog: anything on its DENY list is not
a tool here either. A read-only token sees and runs only reads; a read and write token may also call changes (the client
asks its user to confirm those; the server has no confirm card of its own). Every call is written to the audit log."""

import json
import logging
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.ai.agent import catalog as cat
from app.ai.agent import executor
from app.core import audit, rbac
from app.core.db import db
from app.core.ids import now
from app.core.security import make_token

from .tokens import hash_token

log = logging.getLogger(__name__)
router = APIRouter(prefix="/mcp", tags=["mcp"])

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
RATE_PER_MIN = 120
MAX_TEXT = 60000
_hits: dict[str, deque] = defaultdict(deque)


def _rpc_error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def _unauthorized(message: str) -> Response:
    return JSONResponse({"error": message}, status_code=401, headers={"WWW-Authenticate": 'Bearer realm="JB Elite One MCP"'})


async def _authenticate(request: Request) -> tuple[dict, dict] | Response:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return _unauthorized("Send a personal access token: Authorization: Bearer jbmcp_...")
    tok = await db.mcp_tokens.find_one({"hash": hash_token(header[7:].strip())})
    if not tok or tok.get("revoked_at") or tok["expires_at"].replace(tzinfo=None) <= now().replace(tzinfo=None):
        return _unauthorized("That token is not valid. It may have expired or been revoked.")
    user = await db.users.find_one({"_id": tok["user_id"]})
    if not user or not user.get("active", True) or user.get("kind") == "customer":
        return _unauthorized("The person this token belongs to can no longer sign in.")
    from app.core import config
    if config.MFA_ENFORCE and not user.get("mfa_enabled") and await rbac_mfa(user):
        return _unauthorized("Set up two-factor sign-in in JB Elite One first.")
    t = time.time()
    q = _hits[tok["_id"]]
    while q and t - q[0] > 60:
        q.popleft()
    if len(q) >= RATE_PER_MIN:
        return JSONResponse({"error": "Too many requests. Slow down."}, status_code=429, headers={"Retry-After": "30"})
    q.append(t)
    await db.mcp_tokens.update_one({"_id": tok["_id"]}, {"$set": {"last_used_at": now()}, "$inc": {"uses": 1}})
    return user, tok


async def rbac_mfa(user: dict) -> bool:
    from app.core.auth import mfa_required_for
    return await mfa_required_for(user)


async def _tools(request: Request, user: dict, tok: dict) -> dict[str, cat.Tool]:
    """What this token may use: the user's own catalog tools, minus writes for a read token, limited to its modules."""
    if not await rbac.module_enabled("ai"):
        return {}
    out = {}
    for t in await cat.available(request.app, user, include_mcp=False):
        if t.write and tok["scope"] != "write":
            continue
        if tok.get("modules") and t.module not in tok["modules"]:
            continue
        out[t.name] = t
    return out


def _describe(t: cat.Tool) -> dict:
    schema = {k: v for k, v in t.input_schema.items()}
    return {"name": t.name, "title": t.description.split(" (")[0][:80], "description": t.description, "inputSchema": schema,
            "annotations": {"readOnlyHint": not t.write, "destructiveHint": t.method == "DELETE", "openWorldHint": False}}


async def _session_token(user: dict, tok: dict) -> str:
    """A five-minute internal bearer for this one call, tied to a session row so the usual checks pass and revoking the token ends it."""
    sid = f"mcp_{tok['_id']}"
    t = now()
    await db.auth_sessions.update_one({"_id": sid}, {"$set": {"user_id": user["_id"], "kind": "mcp", "device": f"Connected app: {tok['name']}",
                                                               "last_seen": t}, "$setOnInsert": {"created_at": t}}, upsert=True)
    return make_token(user["_id"], "access", 5, mfa=True, tv=user.get("token_version", 0), sid=sid)


async def _call(request: Request, user: dict, tok: dict, params: dict, rid) -> dict:
    name, args = params.get("name"), params.get("arguments") or {}
    if not isinstance(name, str) or not isinstance(args, dict):
        return _rpc_error(rid, -32602, "tools/call needs a name and an arguments object")
    allowed = await _tools(request, user, tok)
    tool = allowed.get(name)
    if not tool:
        known = {t.name: t for t in await cat.available(request.app, user, include_mcp=False)}.get(name)
        if known and known.write and tok["scope"] != "write":
            msg = "This token is read-only. Make a token with read and write access to use this tool."
        elif known:
            msg = "This token is not allowed to use that tool."
        else:
            return _rpc_error(rid, -32602, f"Unknown tool: {name}")
        await _audit(user, tok, name, None, False, 403, msg)
        return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": msg}], "isError": True}}
    res = await executor.run(request.app, await _session_token(user, tok), tool, args)
    await _audit(user, tok, name, tool, tool.write, res["status"], res["error"])
    if res["ok"]:
        text = json.dumps(res["data"], default=str)
        if len(text) > MAX_TEXT:
            text = text[:MAX_TEXT] + " ...(truncated)"
        result = {"content": [{"type": "text", "text": text}], "isError": False}
    else:
        result = {"content": [{"type": "text", "text": f"{res['error']} (status {res['status']})"}], "isError": True}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


async def _audit(user: dict, tok: dict, name: str, tool, write: bool, status: int, error: str | None):
    await audit.log(user, "mcp.call", "mcp_token", tok["_id"], reason=f"{tok['name']}: {name}",
                    after={"tool": name, "method": tool.method if tool else None, "path": f"/api{tool.path}" if tool else None,
                           "write": write, "status": status, "error": (error or "")[:200] or None},
                    meta={"scope": tok["scope"]}, company_id=(user.get("company_ids") or [None])[0])


async def _handle(request: Request, user: dict, tok: dict, msg) -> dict | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _rpc_error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Not a JSON-RPC 2.0 request")
    method, rid, params = msg["method"], msg.get("id"), msg.get("params") or {}
    if "id" not in msg:  # a notification: nothing to answer
        return None
    if method == "initialize":
        asked = params.get("protocolVersion")
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "jb-elite-one", "title": "JB Elite One", "version": "1.0"},
            "instructions": "JB Elite One tools act as the person who made the token, with their roles. Reads and, "
                            "when the token allows, changes. Ask before calling a tool that changes data."}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        tools = [_describe(t) for t in (await _tools(request, user, tok)).values()]
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}}
    if method == "tools/call":
        return await _call(request, user, tok, params, rid)
    return _rpc_error(rid, -32601, f"Method not found: {method}")


@router.post("")
async def endpoint(request: Request):
    """MCP over streamable HTTP. Send JSON-RPC 2.0 (one message or a batch); replies are JSON."""
    auth = await _authenticate(request)
    if isinstance(auth, Response):
        return auth
    user, tok = auth
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse(_rpc_error(None, -32700, "Parse error"), status_code=400)
    if isinstance(body, list):
        replies = [r for r in [await _handle(request, user, tok, m) for m in body[:20]] if r]
        return JSONResponse(replies) if replies else Response(status_code=202)
    reply = await _handle(request, user, tok, body)
    return JSONResponse(reply) if reply else Response(status_code=202)


@router.get("")
async def no_stream():
    """This server does not open a server-to-client stream; clients POST."""
    return JSONResponse({"error": "Use POST"}, status_code=405, headers={"Allow": "POST"})
