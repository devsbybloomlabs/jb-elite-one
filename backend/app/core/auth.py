"""Request authentication. `current_user` is the dependency every protected route uses."""

from datetime import timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, Request

from app.core import config
from app.core.db import db
from app.core.ids import now
from app.core.security import read_token


MEDIA_MINUTES = 30
# P25 (SEC-B2-5): exports are not here; the app downloads them with the header, so a leaked media token never pulls a list.
# Paths an <img>, a download link or an EventSource opens directly, so the token has to ride in the query string.
QUERY_TOKEN_PREFIXES = ("/api/files/", "/api/activity/files/", "/api/activity/presence/photo/",
                        "/api/activity/avatars/", "/api/events/stream")


def _query_token_path(path: str) -> bool:
    if path.startswith(QUERY_TOKEN_PREFIXES):
        return True
    if path.startswith("/api/hr/attendance/") and "/photo/" in path:  # HR attendance clock-in photos (P14B)
        return True
    return path.startswith("/api/comms/tasks/") and "/files/" in path  # P23 task photos and documents


def _bearer(request: Request) -> tuple[str, str]:
    """(token, type). The header carries the access token. A URL may carry only a short-lived media token (P24,
    SEC-B-10): read-only, for these GET paths, so a token that leaks through a log, history or Referer opens files for
    half an hour at most and never the API."""
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:], "access"
    if request.method == "GET" and _query_token_path(request.url.path) and request.query_params.get("token"):
        return request.query_params["token"], "media"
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
        token, typ = _bearer(request)
        data = read_token(token, typ)
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired or invalid")
    user = await db.users.find_one({"_id": data["sub"]})
    if not user or not user.get("active", True):
        raise HTTPException(401, "Account disabled")
    if user.get("token_version", 0) != data.get("tv", 0):
        raise HTTPException(401, "Session revoked")
    if user.get("kind") == "customer":  # customer portal users never reach staff routes (CSX-01)
        raise HTTPException(403, "Customer accounts sign in at the customer portal")
    sid = data.get("sid")
    # P25 (SEC-B2-1): every staff token names a live device session. A token signed with a leaked or default
    # JWT_SECRET cannot name one (session ids are random and kept server-side), so forging a token gets nobody in.
    if not sid:
        raise HTTPException(401, "Session expired or invalid")
    sess = await db.auth_sessions.find_one({"_id": sid, "user_id": user["_id"]}, {"last_seen": 1})
    if not sess:
        raise HTTPException(401, "Session revoked")
    if (now() - sess["last_seen"].replace(tzinfo=timezone.utc)).total_seconds() > 300:
        await db.auth_sessions.update_one({"_id": sid}, {"$set": {"last_seen": now()}})
    request.state.user = user
    request.state.sid = sid
    if sid.startswith("mcp_"):  # P27 (SEC3-14): a connected app's call, so its audit rows say so
        from app.core import audit
        audit.VIA.set("mcp:" + sid[4:])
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


def email_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].strip().lower() if "@" in (email or "") else ""


async def portal_user(request: Request) -> dict:
    """Customer portal routes (P8a). Accepts only `typ: "portal"` tokens for `kind: "customer"` users, and re-checks
    on every request that the user's email domain is still approved for their customer (CSX-02), so removing a
    domain cuts its users off at once."""
    try:
        token, via = _bearer(request)
        if via != "access":  # portal routes take the header only
            raise jwt.InvalidTokenError("portal tokens never ride in a URL")
        data = read_token(token, "portal")
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired or invalid")
    user = await db.users.find_one({"_id": data["sub"], "kind": "customer"})
    if not user or not user.get("active", True):
        raise HTTPException(401, "Account disabled")
    if user.get("token_version", 0) != data.get("tv", 0):
        raise HTTPException(401, "Session revoked")
    if not data.get("sid") or not await db.auth_sessions.find_one({"_id": data["sid"], "user_id": user["_id"]}, {"_id": 1}):
        raise HTTPException(401, "Session expired or invalid")  # P25 (SEC-B2-1)
    cust = await db.customers.find_one({"code": user.get("customer_code"), "active": {"$ne": False}},
                                       {"portal_domains": 1, "name": 1, "company_id": 1})
    if not cust or email_domain(user["email"]) not in (cust.get("portal_domains") or []):
        raise HTTPException(401, "Portal access for this email domain has been removed")
    user["customer"] = {"code": user["customer_code"], "name": cust.get("name"), "company_id": cust.get("company_id")}
    request.state.user = user
    return user


# ---------- login lockout (staff and portal logins share it) ----------

MAX_FAILURES = 5
LOCK_MINUTES = 15
MAX_IP_FAILURES = 30  # P24 (SEC-B-13): one address guessing across many accounts is slowed too


def client_ip(request: Request | None) -> str | None:
    """The address the nearest proxy saw: the right-most X-Forwarded-For entry (the proxy appends it; anything to its
    left is what the caller claimed), else the socket peer. The one place the app decides who is calling."""
    if not request:
        return None
    # P25 (SEC-B2-19): TRUST_PROXY=false when nothing sits in front of uvicorn, so a caller can't pick its own address
    fwd = [x.strip() for x in (request.headers.get("x-forwarded-for") or "").split(",") if x.strip()] if config.TRUST_PROXY else []
    return fwd[-1] if fwd else (request.client.host if request.client else None)


def _ip_counted(ip: str | None) -> bool:
    # local dev and E2E runs sign in from loopback hundreds of times; on a hosted server the proxy's address is real
    return bool(ip) and not (config.DEMO_LOGIN and ip in {"127.0.0.1", "::1", "localhost", "testclient"})


async def _known_device(email: str, ip: str | None) -> bool:
    """P28 (SEC4-15): the per-account lock keeps a stranger out, but not the person's own network: an address that already
    signed in to this account recently (the attempt log keeps a day) may still try, under the per-address limit."""
    if not ip or not _ip_counted(ip):
        return False
    return bool(await db.login_attempts.find_one({"email": email, "ip": ip, "ok": True}, {"_id": 1}))


async def check_login_lock(email: str, ip: str | None = None):
    since = now() - timedelta(minutes=LOCK_MINUTES)
    fails = await db.login_attempts.count_documents({"email": email, "ok": False, "at": {"$gte": since}})
    if fails >= MAX_FAILURES and not await _known_device(email, ip):
        raise HTTPException(429, f"Too many failed attempts. Try again in {LOCK_MINUTES} minutes.")
    if _ip_counted(ip):
        by_ip = await db.login_attempts.count_documents({"ip": ip, "ok": False, "at": {"$gte": since}})
        if by_ip >= MAX_IP_FAILURES:
            raise HTTPException(429, f"Too many failed attempts from this network. Try again in {LOCK_MINUTES} minutes.")


async def record_login_attempt(email: str, ok: bool, ip: str | None = None):
    await db.login_attempts.insert_one({"email": email, "ok": ok, "at": now(), **({"ip": ip} if ip else {})})
    if ok:
        await db.login_attempts.delete_many({"email": email, "ok": False})
