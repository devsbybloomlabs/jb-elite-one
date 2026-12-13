from datetime import datetime, timedelta, timezone

import jwt
import pyotp
import segno
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import rules
from app.core import audit, config, startup_checks
from app.core.auth import check_login_lock, client_ip, current_user_allow_setup, mfa_required_for, public_user, record_login_attempt
from app.core.db import db
from app.core.ids import new_id, now
from app.core.security import decrypt, encrypt, hash_password, make_token, read_token, verify_password
from app.seed.org import DEMO_ACCOUNTS

router = APIRouter(prefix="/auth", tags=["auth"])



class LoginIn(BaseModel):
    email: str
    password: str


class MfaVerifyIn(BaseModel):
    mfa_token: str
    code: str


class CodeIn(BaseModel):
    code: str


class PasswordIn(BaseModel):
    current_password: str
    new_password: str


def _access(user: dict, mfa: bool, sid: str) -> str:
    """Staff access token. Always bound to a device session: `_load` refuses tokens without a live one (P25)."""
    return make_token(user["_id"], "access", config.ACCESS_TOKEN_HOURS * 60, mfa=mfa, tv=user.get("token_version", 0), sid=sid)


def _device_label(ua: str) -> str:
    """A short, human name for a browser: 'Safari on iPhone'."""
    u = ua or ""
    if not u.strip():
        return "Unknown browser"
    low = u.lower()
    # scripts and test tools sign in too; name them so a person does not mistake one for a stranger's phone (PLAT-45)
    if any(k in low for k in ("python-requests", "httpx", "aiohttp", "curl/", "wget", "postmanruntime", "insomnia", "testclient")):
        return "Script or API client"
    if any(k in u for k in ("Expo", "okhttp", "CFNetwork", "Dalvik")):
        return "JB Elite One app"
    os_ = next((n for k, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
                               ("Macintosh", "Mac"), ("Mac OS", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux")) if k in u), "")
    br = next((n for k, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("CriOS", "Chrome"), ("FxiOS", "Firefox"), ("Firefox", "Firefox"),
                              ("Chrome", "Chrome"), ("Safari", "Safari")) if k in u), "")
    if "HeadlessChrome" in u:
        br = "Automated Chrome"
    if br and os_:
        return f"{br} on {os_}"
    return br or (f"Browser on {os_}" if os_ else "Unknown browser")


_client_ip = client_ip


def _where(ip: str | None) -> str | None:
    """Loopback and private addresses read as words; a public address stays as it is."""
    if not ip:
        return None
    import ipaddress
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if a.is_loopback:
        return "This computer"
    if a.is_private:
        return f"Office or home network ({ip})"
    return ip


async def _open_session(user: dict, request: Request | None, sid: str | None = None) -> str:
    """Record this sign-in so the person can see it under Account and security and end it from another device."""
    sid = sid or new_id("ses")
    ua = (request.headers.get("user-agent", "") if request else "")[:300]
    ip = _client_ip(request)
    t = now()
    await db.auth_sessions.update_one(
        {"_id": sid}, {"$set": {"user_id": user["_id"], "device": _device_label(ua), "ua": ua, "ip": ip, "last_seen": t},
                       "$setOnInsert": {"created_at": t}}, upsert=True)
    old = [s["_id"] async for s in db.auth_sessions.find({"user_id": user["_id"]}, {"_id": 1}).sort("last_seen", -1).skip(20)]
    if old:
        await db.auth_sessions.delete_many({"_id": {"$in": old}})
    return sid


async def _session(user: dict, mfa: bool, request: Request | None = None) -> dict:
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now()}})
    sid = await _open_session(user, request)
    return {
        "access_token": _access(user, mfa, sid),
        "user": public_user(user),
        "mfa_setup_required": config.MFA_ENFORCE and not user.get("mfa_enabled") and await mfa_required_for(user),
        "timezone": config.TIMEZONE,  # P21 G: the welcome's greeting and date, before /auth/me returns
    }








TEMP_PASSWORD_HOURS = 72  # P24 (SEC-B-15): an admin-issued password works for three days, then needs a new reset


def _temp_password_expired(user: dict) -> bool:
    at = user.get("temp_password_at")
    if not user.get("must_change_password") or not at:
        return False
    return now() - at.replace(tzinfo=timezone.utc) > timedelta(hours=TEMP_PASSWORD_HOURS)


DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def _totp_ok(secret_enc: str | None, code: str) -> bool:
    return bool(secret_enc) and pyotp.TOTP(decrypt(secret_enc)).verify(code.strip(), valid_window=1)


def _totp_step(secret_enc: str | None, code: str) -> int | None:
    """The time step a valid code belongs to (one step either side of now), else None."""
    if not secret_enc:
        return None
    t = pyotp.TOTP(decrypt(secret_enc))
    step = int(now().timestamp()) // t.interval
    for s in (step, step - 1, step + 1):
        if t.generate_otp(s) == code.strip():
            return s
    return None


@router.post("/login")
async def login(body: LoginIn, request: Request):
    email = body.email.strip().lower()
    ip = client_ip(request)
    await check_login_lock(email, ip)
    user = await db.users.find_one({"email": email, "kind": {"$ne": "customer"}})  # customers use /portal/login
    # an unknown email still costs one bcrypt check, so the response time does not tell which accounts exist
    if not verify_password(body.password, (user or {}).get("password_hash") or DUMMY_HASH) or not user or not user.get("active", True):
        await record_login_attempt(email, False, ip)
        await audit.log(None, "auth.login_failed", "user", user["_id"] if user else None, meta={"email": email})
        raise HTTPException(401, "Wrong email or password")
    if _temp_password_expired(user):
        await audit.log(user, "auth.login_temp_expired", "user", user["_id"])
        raise HTTPException(401, f"That temporary password has expired ({TEMP_PASSWORD_HOURS} hours). Ask an admin for a new one.")
    if user.get("mfa_enabled"):
        return {"mfa_required": True, "mfa_token": make_token(user["_id"], "mfa_pending", 5)}
    await record_login_attempt(email, True, ip)
    await audit.log(user, "auth.login", "user", user["_id"])
    return await _session(user, mfa=False, request=request)


@router.post("/mfa/verify")
async def mfa_verify(body: MfaVerifyIn, request: Request):
    try:
        data = read_token(body.mfa_token, "mfa_pending")
    except jwt.PyJWTError:
        raise HTTPException(401, "Sign-in expired. Start again.")
    user = await db.users.find_one({"_id": data["sub"]})
    # P25 (SEC-B2-13): an account disabled (or a customer) between the password and the code doesn't finish signing in
    if not user or not user.get("active", True) or user.get("kind") == "customer":
        raise HTTPException(401, "Sign-in expired. Start again.")
    ip = client_ip(request)
    await check_login_lock(user["email"], ip)
    step = _totp_step(user.get("mfa_secret_enc"), body.code)
    # a code works once: the step is recorded with a conditional update, so a seen or replayed code is refused
    used = step is not None and (await db.users.update_one(
        {"_id": user["_id"], "$or": [{"mfa_last_step": {"$exists": False}}, {"mfa_last_step": {"$lt": step}}]},
        {"$set": {"mfa_last_step": step}})).modified_count == 1
    if not used:
        await record_login_attempt(user["email"], False, ip)
        await audit.log(user, "auth.mfa_failed", "user", user["_id"])
        raise HTTPException(401, "Wrong code" if step is None else "That code was already used. Wait for the next one.")
    await record_login_attempt(user["email"], True, ip)
    await audit.log(user, "auth.login", "user", user["_id"], meta={"mfa": True})
    return await _session(user, mfa=True, request=request)


async def may_choose_background(user: dict) -> bool:
    """P21 H1: the ambient background is offered only to the roles in rule `appearance_backgrounds`."""
    value = await rules.get("appearance_backgrounds", {"roles": ["super_admin"]})
    allowed = (value.get("roles") or []) if isinstance(value, dict) else []
    return bool(set(user.get("role_ids") or []) & set(allowed))


@router.get("/me")
async def me(user: dict = Depends(current_user_allow_setup)):
    # timezone (P21 G): the welcome greets by the company's time of day and date, not the browser's
    # P24 (FLOW-1): a lead who chose a Lead studio view as their first screen lands on /today, where it is shown
    first_view = bool(await db.dashboard_views.count_documents({"user_id": user["_id"], "first": True}, limit=1))
    from app.modules.service.common import is_manager as service_manager  # P24 (FLOW-9): the one manager rule
    from app.modules.itinerary.router import day_check_departments
    day_check = (await day_check_departments(user)) != []  # P25: the one Day check rule, so the menu matches the server
    return {"user": {**public_user(user), "first_view": first_view, "service_manager": service_manager(user),
                     "day_check": day_check},
            "mfa_setup_required": config.MFA_ENFORCE and not user.get("mfa_enabled") and await mfa_required_for(user),
            "appearance": {"backgrounds": await may_choose_background(user)}, "timezone": config.TIMEZONE}


class OnboardingIn(BaseModel):
    """P21 G: first-login onboarding progress, so it resumes on any device. Only the fields sent change; `done_at: null`
    clears a finish (replaying never needs it, tests and support do)."""
    model_config = {"extra": "forbid"}
    step: int | None = Field(None, ge=1, le=5)
    done_at: datetime | None = None
    skipped: bool | None = None


class TagMarkIn(BaseModel):
    """P27 (UI3-14): one bookmarked ziptag, kept with the account so it follows the person to a phone."""
    model_config = {"extra": "forbid"}
    slug: str = Field(..., min_length=1, max_length=120)
    label: str = Field("", max_length=120)
    type: str = Field("", max_length=20)


class PrefsIn(BaseModel):
    theme: str | None = Field(None, pattern="^(system|light|dark)$")
    ceo_view: str | None = Field(None, pattern="^(simplified|full)$")  # P14B: the CEO dashboard's Simplified or Full view
    ceo_slide: str | None = Field(None, pattern="^(sales|money|operations|people)$")  # P21 D: the Full view's last slide
    tour_done: str | None = Field(None, max_length=8)  # P14F: set once the guided tour was taken or dismissed
    notify: dict[str, dict[str, bool]] | None = None  # P15: {tier: {email: bool, push: bool}}; in-app is always on
    feedback: bool | None = None  # P18A: haptics and subtle sounds on key actions (default on)
    effects: str | None = Field(None, pattern="^(auto|full|light|off)$")  # P21 H1: Motion and effects
    nav: str | None = Field(None, pattern="^(normal|compact)$")  # P21 H1: the sidebar as a list or a compact branch menu
    background: str | None = Field(None, pattern="^(none|dots|fibers)$")  # P21 H1: rule appearance_backgrounds decides who
    onboarding: OnboardingIn | None = None  # P21 G: {step, done_at, skipped}; merged field by field
    tag_bookmarks: list[TagMarkIn] | None = Field(None, max_length=20)  # P27: bookmarked ziptags, newest first


@router.patch("/me/prefs")
async def set_prefs(body: PrefsIn, user: dict = Depends(current_user_allow_setup)):
    """Personal display choices that follow the person across devices (P11.1: light or dark theme)."""
    given = body.model_dump(exclude_none=True)
    # "none" is always allowed, so a role that lost the right can still switch it off; the rest only for the rule's roles
    if given.get("background", "none") != "none" and not await may_choose_background(user):
        raise HTTPException(403, "Backgrounds are not offered to your role")
    if "notify" in given:
        given["notify"] = {t: {c: bool(v) for c, v in ch.items() if c in ("email", "push")}
                           for t, ch in given["notify"].items() if t in ("admin", "urgent", "standard")}
    onboarding = None
    if "onboarding" in given:
        onboarding = body.onboarding.model_dump(exclude_unset=True)
        if onboarding.get("done_at"):
            onboarding["done_at"] = onboarding["done_at"].astimezone(timezone.utc).isoformat()
        merged = {**((user.get("prefs") or {}).get("onboarding") or {}), **onboarding}
        given["onboarding"] = merged
    changes = {f"prefs.{k}": v for k, v in given.items() if k != "onboarding"}
    if onboarding is not None:
        if isinstance((user.get("prefs") or {}).get("onboarding"), dict):
            changes.update({f"prefs.onboarding.{k}": v for k, v in onboarding.items()})
        else:
            changes["prefs.onboarding"] = onboarding
    if changes:
        await db.users.update_one({"_id": user["_id"]}, {"$set": changes})
    return {"prefs": {**(user.get("prefs") or {}), **given}}


def _no_reenrol(user: dict):
    # with two-step sign-in on, a session alone must not swap the second factor: turn it off with a current code first
    if user.get("mfa_enabled"):
        raise HTTPException(409, "Two-step sign-in is already on. Turn it off with a current code before setting it up again.")


@router.post("/mfa/setup")
async def mfa_setup(user: dict = Depends(current_user_allow_setup)):
    _no_reenrol(user)
    # Reuse a recent pending secret so repeated calls (double renders, two tabs) show the same QR code.
    fresh = user.get("mfa_pending_at") and now() - user["mfa_pending_at"] < timedelta(minutes=10)
    if user.get("mfa_pending_secret_enc") and fresh:
        secret = decrypt(user["mfa_pending_secret_enc"])
    else:
        secret = pyotp.random_base32()
        await db.users.update_one({"_id": user["_id"]},
                                  {"$set": {"mfa_pending_secret_enc": encrypt(secret), "mfa_pending_at": now()}})
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name=config.MFA_ISSUER)
    qr = segno.make(uri)
    qr_svg = qr.svg_inline(scale=5, dark="#000", light="#fff")
    # data URI for an <img>, so the page never injects markup
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": qr_svg,
            "qr_data_uri": qr.svg_data_uri(scale=5, dark="#000", light="#fff")}


@router.post("/mfa/enable")
async def mfa_enable(body: CodeIn, request: Request, user: dict = Depends(current_user_allow_setup)):
    _no_reenrol(user)
    if not _totp_ok(user.get("mfa_pending_secret_enc"), body.code):
        raise HTTPException(400, "Wrong code. Check the time on your phone and try again.")
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"mfa_enabled": True, "mfa_secret_enc": user["mfa_pending_secret_enc"]}, "$unset": {"mfa_pending_secret_enc": "", "mfa_pending_at": "", "mfa_last_step": ""}},
    )
    user = await db.users.find_one({"_id": user["_id"]})
    await audit.log(user, "auth.mfa_enabled", "user", user["_id"])
    return await _session(user, mfa=True, request=request)


@router.post("/mfa/disable")
async def mfa_disable(body: CodeIn, user: dict = Depends(current_user_allow_setup)):
    if await mfa_required_for(user):
        raise HTTPException(400, "Your role requires multi-factor sign-in")
    if not _totp_ok(user.get("mfa_secret_enc"), body.code):
        raise HTTPException(400, "Wrong code")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"mfa_enabled": False}, "$unset": {"mfa_secret_enc": "", "mfa_last_step": ""}})
    await audit.log(user, "auth.mfa_disabled", "user", user["_id"])
    return {"ok": True}


async def _keep_only_this_device(user: dict, request: Request) -> str:
    """After a token_version bump every older token is dead; keep (or start) a record for the device that asked."""
    keep = getattr(request.state, "sid", None) or None
    await db.auth_sessions.delete_many({"user_id": user["_id"], "_id": {"$ne": keep}})
    return await _open_session(user, request, keep)


@router.post("/password")
async def change_password(body: PasswordIn, request: Request, user: dict = Depends(current_user_allow_setup)):
    ip = client_ip(request)
    await check_login_lock(user["email"], ip)  # P25 (SEC-B2-12): a stolen session can't guess the password online
    if not verify_password(body.current_password, user.get("password_hash")):
        await record_login_attempt(user["email"], False, ip)
        raise HTTPException(400, "Current password is wrong")
    if len(body.new_password) < 10:
        raise HTTPException(400, "Use at least 10 characters")
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"password_hash": hash_password(body.new_password)}, "$unset": {"must_change_password": "", "temp_password_at": ""},
         "$inc": {"token_version": 1}},
    )
    user = await db.users.find_one({"_id": user["_id"]})
    await audit.log(user, "auth.password_changed", "user", user["_id"])
    sid = await _keep_only_this_device(user, request)
    return {"access_token": _access(user, mfa=bool(user.get("mfa_enabled")), sid=sid)}


class DemoIn(BaseModel):
    user_id: str


def _demo_enabled():
    if not startup_checks.mock_allowed():
        raise HTTPException(404, "Not found")


@router.get("/demo-users")
async def demo_users():
    """Seeded demo accounts for one-click sign-in. Empty unless DEMO_LOGIN=true on a demo server (P28: not hosted)."""
    if not startup_checks.mock_allowed():
        return {"items": []}
    users = {u["_id"]: u async for u in db.users.find({"_id": {"$in": DEMO_ACCOUNTS}, "active": True})}
    roles = {r["_id"]: r["name"] async for r in db.roles.find({}, {"name": 1})}
    return {"items": [
        {"id": uid, "name": users[uid]["name"], "email": users[uid]["email"],
         "role": ", ".join(roles.get(r, r) for r in users[uid].get("role_ids", [])),
         "department": users[uid].get("department")}
        for uid in DEMO_ACCOUNTS if uid in users
    ]}


@router.post("/demo-login")
async def demo_login(body: DemoIn, request: Request):
    _demo_enabled()
    if body.user_id not in DEMO_ACCOUNTS:
        raise HTTPException(403, "Not a demo account")
    user = await db.users.find_one({"_id": body.user_id, "active": True})
    if not user:
        raise HTTPException(404, "Demo account not found")
    await audit.log(user, "auth.demo_login", "user", user["_id"])
    return await _session(user, mfa=bool(user.get("mfa_enabled")), request=request)


# ---------- Account and security (P15): profile, sessions, notification choices ----------

PHOTO_MAX = 180_000  # characters of a data URL; the page shrinks the picture to 256 px first


class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    phone: str | None = Field(None, max_length=40)
    photo: str | None = Field(None, max_length=PHOTO_MAX)  # a small image as a data URL; "" removes it


@router.patch("/me/profile")
async def set_profile(body: ProfileIn, user: dict = Depends(current_user_allow_setup)):
    sets: dict = {}
    if body.name is not None:
        sets["name"] = body.name.strip()
    if body.phone is not None:
        sets["phone"] = body.phone.strip()
    if body.photo is not None:
        if body.photo and not body.photo.startswith("data:image/"):
            raise HTTPException(422, "That file is not a picture")
        sets["photo"] = body.photo
    if sets:
        await db.users.update_one({"_id": user["_id"]}, {"$set": sets})
        await audit.log(user, "auth.profile_changed", "user", user["_id"], meta={"fields": sorted(sets)})
    return {"user": public_user(await db.users.find_one({"_id": user["_id"]}))}


@router.get("/sessions")
async def my_sessions(request: Request, user: dict = Depends(current_user_allow_setup)):
    cur = getattr(request.state, "sid", None)
    items = [{"id": s["_id"], "device": _device_label(s["ua"]) if s.get("ua") is not None else (s.get("device") or "Unknown browser"),
              "ip": s.get("ip"), "where": _where(s.get("ip")),
              "created_at": s.get("created_at"), "last_seen": s.get("last_seen"), "current": s["_id"] == cur}
             async for s in db.auth_sessions.find({"user_id": user["_id"], "kind": {"$ne": "mcp"}}).sort("last_seen", -1)]  # P26C: connected apps are listed under their own heading
    return {"items": items}


@router.delete("/sessions/{sid}")
async def end_session(sid: str, user: dict = Depends(current_user_allow_setup)):
    r = await db.auth_sessions.delete_one({"_id": sid, "user_id": user["_id"]})
    if not r.deleted_count:
        raise HTTPException(404, "That sign-in is already gone")
    await audit.log(user, "auth.session_ended", "user", user["_id"])
    return {"ok": True}


# ---------- P24 (FLOW-7): forgot password ----------

class ForgotIn(BaseModel):
    email: str = Field(..., max_length=254)


class ResetIn(BaseModel):
    token: str = Field(..., min_length=20, max_length=200)
    new_password: str = Field(..., max_length=200)


RESET_MINUTES = 60
RESET_PER_HOUR = 3


def _reset_hash(token: str) -> str:
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/forgot", status_code=202)
async def forgot_password(body: ForgotIn, request: Request):
    """A staff member who forgot their password gets a single-use link (an hour) by email. The answer is the same for
    any address, so it never says which accounts exist; at most three links an hour per account."""
    import secrets
    from app.core.links import base_url
    from app.integrations.messaging import send_email
    email = body.email.strip().lower()
    user = await db.users.find_one({"email": email, "kind": {"$ne": "customer"}, "active": True})
    if user and await db.password_resets.count_documents({"user_id": user["_id"], "created_at": {"$gte": now() - timedelta(hours=1)}}) < RESET_PER_HOUR:
        token = secrets.token_urlsafe(32)
        t = now()
        await db.password_resets.update_many({"user_id": user["_id"], "used_at": None}, {"$set": {"used_at": t, "revoked": True}})
        await db.password_resets.insert_one({"_id": new_id("pwr"), "token_hash": _reset_hash(token), "user_id": user["_id"],
                                             "created_at": t, "expires_at": t + timedelta(minutes=RESET_MINUTES),
                                             "used_at": None, "ip": client_ip(request)})
        link = f"{base_url(request, 'APP_BASE_URL', 'PORTAL_BASE_URL')}/reset-password?token={token}"
        await send_email(email, "Reset your JB Elite One password",
                         f"Hello {user.get('name') or ''},\n\nSomeone asked to reset the password for {email}. Choose a new "
                         f"one with this link (valid for {RESET_MINUTES} minutes, single use):\n\n{link}\n\nIf it wasn't you, "
                         f"ignore this email; your password stays as it is.\n\nJB Elite One",
                         {"kind": "password_reset", "user_id": user["_id"], "link": link})
        await audit.log(user, "auth.password_reset_requested", "user", user["_id"])
    return {"message": "If that email has an account, a link to choose a new password is on its way."}


@router.post("/reset")
async def reset_password(body: ResetIn):
    """Use a forgot-password link once: new password, every session on every device ends."""
    if len(body.new_password.strip()) < 10:  # checked first so a weak password does not use up the link
        raise HTTPException(400, "Use at least 10 characters")
    t = now()
    r = await db.password_resets.find_one_and_update(
        {"token_hash": _reset_hash(body.token), "used_at": None, "expires_at": {"$gt": t}}, {"$set": {"used_at": t}})
    if not r:
        raise HTTPException(400, "This link is invalid, already used or expired. Ask for a new one.")
    user = await db.users.find_one({"_id": r["user_id"], "active": True})
    if not user:
        raise HTTPException(400, "This link is invalid, already used or expired. Ask for a new one.")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hash_password(body.new_password)},
                                                     "$unset": {"must_change_password": "", "temp_password_at": ""},
                                                     "$inc": {"token_version": 1}})
    await db.auth_sessions.delete_many({"user_id": user["_id"]})
    await db.login_attempts.delete_many({"email": user["email"], "ok": False})
    await audit.log(user, "auth.password_reset", "user", user["_id"])
    return {"ok": True}


@router.get("/mock/reset-mail")
async def mock_reset_mail(email: str, user: dict = Depends(current_user_allow_setup)):
    """Demo and E2E only (DEMO_LOGIN with the mock mailbox, super admin): the newest reset link sent to an address."""
    from app.integrations.m365 import mode as m365_mode
    if not startup_checks.mock_allowed() or m365_mode() != "mock" or "super_admin" not in (user.get("role_ids") or []):
        raise HTTPException(404, "Not found")
    m = await db.outbox.find_one({"channel": "email", "to": email.strip().lower(), "meta.kind": "password_reset"}, sort=[("at", -1)])
    if not m:
        raise HTTPException(404, "No reset email")
    return {"link": (m.get("meta") or {}).get("link"), "at": m["at"]}


@router.post("/media-token")
async def media_token(request: Request, user: dict = Depends(current_user_allow_setup)):
    """A 30-minute token for URLs the browser opens itself (photos, downloads, the live stream). Bound to this device's
    session, so signing out ends it too."""
    from app.core.auth import MEDIA_MINUTES
    sid = getattr(request.state, "sid", None)
    claims = {"tv": user.get("token_version", 0), **({"sid": sid} if sid else {})}
    return {"token": make_token(user["_id"], "media", MEDIA_MINUTES, **claims), "expires_in": MEDIA_MINUTES * 60}


@router.post("/logout")
async def logout(request: Request, user: dict = Depends(current_user_allow_setup)):
    """Sign out this device: its session ends on the server, so the token (and any copy of it) stops working at once."""
    sid = getattr(request.state, "sid", None)
    if sid:
        await db.auth_sessions.delete_one({"_id": sid, "user_id": user["_id"]})
    await audit.log(user, "auth.logout", "user", user["_id"])
    return {"ok": True}


@router.post("/sessions/end-others")
async def end_other_sessions(request: Request, user: dict = Depends(current_user_allow_setup)):
    """Sign out everywhere except this device: older tokens (with or without a device record) stop working."""
    await db.users.update_one({"_id": user["_id"]}, {"$inc": {"token_version": 1}})
    user = await db.users.find_one({"_id": user["_id"]})
    sid = await _keep_only_this_device(user, request)
    await audit.log(user, "auth.sessions_ended", "user", user["_id"], meta={"scope": "others"})
    return {"access_token": _access(user, mfa=bool(user.get("mfa_enabled")), sid=sid)}


@router.post("/sessions/end-all")
async def end_all_sessions(user: dict = Depends(current_user_allow_setup)):
    """Sign out everywhere, this device included."""
    await db.users.update_one({"_id": user["_id"]}, {"$inc": {"token_version": 1}})
    await db.auth_sessions.delete_many({"user_id": user["_id"]})
    await audit.log(user, "auth.sessions_ended", "user", user["_id"], meta={"scope": "all"})
    return {"ok": True}
