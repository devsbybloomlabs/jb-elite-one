"""Audit trail (PLT-07): every user and AI action with who, what, when, why and before/after.

Entries are insert-only. Business code calls `audit.log(...)` on each write; the
middleware additionally records every mutating API request as a safety net.
"""

from contextvars import ContextVar
from typing import Any

from fastapi import Request

from app.core.db import db
from app.core.ids import new_id, now

# P27 (SEC3-14): set while a request runs on a connected-app (MCP) session, so every audit row it writes says `via`
VIA: ContextVar[str | None] = ContextVar("audit_via", default=None)

SYSTEM = {"type": "system", "id": "system", "name": "System"}


def actor_of(user: dict | None, kind: str = "user") -> dict:
    if not user:
        return SYSTEM
    return {"type": user.get("kind", kind), "id": user.get("_id") or user.get("id"), "name": user.get("name") or user.get("email")}


def diff(before: dict | None, after: dict | None) -> dict:
    before, after = before or {}, after or {}
    skip = {"password_hash", "mfa_secret_enc", "mfa_pending_secret_enc", "updated_at", "_perms"}
    keys = (set(before) | set(after)) - skip
    return {k: {"from": before.get(k), "to": after.get(k)} for k in sorted(keys) if before.get(k) != after.get(k)}


def _clean(doc: Any) -> Any:
    if isinstance(doc, dict):
        return {k: _clean(v) for k, v in doc.items() if k not in {"password_hash", "mfa_secret_enc", "mfa_pending_secret_enc", "_perms"}}
    return doc


async def log(
    actor: dict | None,
    action: str,
    entity: str,
    entity_id: str | None = None,
    *,
    before: dict | None = None,
    after: dict | None = None,
    reason: str | None = None,
    meta: dict | None = None,
    actor_type: str = "user",
    company_id: str | None = None,
) -> str:
    entry = {
        "_id": new_id("aud"),
        "at": now(),
        "actor": actor if actor and "type" in actor and "_id" not in actor else actor_of(actor, actor_type),
        "action": action,
        "entity": entity,
        "entity_id": entity_id,
        "reason": reason,
        "changes": diff(before, after) if (before is not None or after is not None) else None,
        "before": _clean(before),
        "after": _clean(after),
        "meta": {**(meta or {}), **({"via": VIA.get()} if VIA.get() and "via" not in (meta or {}) else {})},
        "company_id": company_id,
        "kind": "event",
    }
    await db.audit_log.insert_one(entry)
    return entry["_id"]


async def request_middleware(request: Request, call_next):
    response = await call_next(request)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/"):
        user = getattr(request.state, "user", None)
        path = request.url.path
        await db.audit_log.insert_one({
            "_id": new_id("aud"), "at": now(), "kind": "request", "actor": actor_of(user),
            "action": f"{request.method} {path}", "entity": path.split("/")[2] if path.count("/") > 1 else "api",
            "status": response.status_code,
            "meta": {"ip": request.client.host if request.client else None, "ua": request.headers.get("user-agent"),
                     **({"via": "mcp:" + str(request.state.sid)[4:]} if str(getattr(request.state, "sid", "")).startswith("mcp_") else {})},
        })
    return response
