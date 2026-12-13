"""Shared portal helpers: section gating (CSX-03), customer scoping, allowlist projections and the session payload.

Every customer-facing response is built from an explicit allowlist (`pick`), never from the stored document, so new
internal fields on orders, quotes, tickets or machines never leak to the portal by default."""

import re

from fastapi import HTTPException

from app.core.db import db
from app.core.ids import new_id, now
from app.core.security import make_token
from app.core.auth import email_domain
from app.modules.portal.rules import DEFAULT_ACCESS, DEFAULT_VISIBILITY, PORTAL_ROLES
from app.rules import get

SECTIONS = tuple(DEFAULT_VISIBILITY)
ROLE_LABELS = {"purchasing": "Purchasing", "management": "Top management", "engineer": "Engineer", "admin": "Portal admin"}
DOMAIN_RX = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
EMAIL_RX = re.compile(r"^[^@\s]{1,64}@[^@\s]{4,253}$")
# free-mail domains can never be approved as a customer's company domain (anyone could sign up)
from app.core.email_domains import FREE_MAIL as PUBLIC_DOMAINS  # noqa: E402


async def visibility() -> dict:
    v = await get("portal_visibility", DEFAULT_VISIBILITY) or DEFAULT_VISIBILITY
    return {s: list(v.get(s) or []) for s in SECTIONS}


async def access_rules() -> dict:
    return {**DEFAULT_ACCESS, **(await get("portal_access", DEFAULT_ACCESS) or {})}


async def sections_for(user: dict) -> list[str]:
    v = await visibility()
    return [s for s in SECTIONS if user.get("portal_role") in v[s]]


async def section(user: dict, name: str) -> None:
    """403 when the user's portal role may not see this section (CSX-03)."""
    if user.get("portal_role") not in (await visibility())[name]:
        raise HTTPException(403, "Your portal role does not include this section")


def pick(doc: dict | None, *fields: str) -> dict:
    """Allowlist projection. `a.b` copies a nested key."""
    doc = doc or {}
    out: dict = {}
    for f in fields:
        if "." in f:
            head, tail = f.split(".", 1)
            sub = doc.get(head)
            if isinstance(sub, dict):
                out.setdefault(head, {})[tail] = sub.get(tail)
        else:
            out[f] = doc.get(f)
    return out


def first_name(who: dict | None) -> str | None:
    name = (who or {}).get("name") or ""
    return name.split()[0] if name.strip() else None


def norm_email(email: str) -> str:
    e = (email or "").strip().lower()
    if not EMAIL_RX.match(e):
        raise HTTPException(400, "Enter a valid email address")
    return e


def norm_domain(d: str) -> str:
    d = (d or "").strip().lower().lstrip("@").rstrip(".")
    if not DOMAIN_RX.match(d):
        raise HTTPException(400, f"{d or 'Empty value'} is not a valid email domain")
    if d in PUBLIC_DOMAINS:
        raise HTTPException(400, f"{d} is a public email provider and can't be approved for a customer")
    return d


def public_user(user: dict) -> dict:
    return {"id": user["_id"], "email": user["email"], "name": user.get("name"), "title": user.get("title"),
            "portal_role": user.get("portal_role"), "role_label": ROLE_LABELS.get(user.get("portal_role"), ""),
            "active": bool(user.get("active")), "invited": not user.get("password_hash"),
            "deactivated": bool(user.get("deactivated_at")),
            "last_login_at": user.get("last_login_at"), "created_at": user.get("created_at")}


async def session(user: dict, customer: dict) -> dict:
    hours = int((await access_rules()).get("session_hours") or 12)
    # P25 (SEC-B2-1): like staff tokens, a portal token names a server-side session, so it cannot be forged
    sid = new_id("pse")
    await db.auth_sessions.insert_one({"_id": sid, "user_id": user["_id"], "kind": "portal", "device": "Customer portal",
                                       "last_seen": now()})
    old = [s["_id"] async for s in db.auth_sessions.find({"user_id": user["_id"]}, {"_id": 1}).sort("last_seen", -1).skip(20)]
    if old:
        await db.auth_sessions.delete_many({"_id": {"$in": old}})
    token = make_token(user["_id"], "portal", hours * 60, tv=user.get("token_version", 0), sid=sid)
    me = {**user, "customer": {"code": customer["code"], "name": customer.get("name")}}
    return {"access_token": token, **await me_payload(me)}


async def me_payload(user: dict) -> dict:
    return {"user": public_user(user), "customer": {"code": user["customer"]["code"], "name": user["customer"]["name"]},
            "sections": await sections_for(user)}


def domain_ok(email: str, customer: dict | None) -> bool:
    return bool(customer) and email_domain(email) in (customer.get("portal_domains") or [])


def valid_role(role: str) -> str:
    if role not in PORTAL_ROLES:
        raise HTTPException(400, f"Portal role must be one of {', '.join(PORTAL_ROLES)}")
    return role
