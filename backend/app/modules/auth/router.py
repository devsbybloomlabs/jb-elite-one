from datetime import timedelta

import jwt
import pyotp
import segno
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import audit, config
from app.core.db import db
from app.core.ids import now
from app.core.security import decrypt, encrypt, hash_password, make_token, read_token, verify_password
from app.modules.auth.deps import current_user_allow_setup, mfa_required_for, public_user
from app.seed.org import DEMO_ACCOUNTS

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_FAILURES = 5
LOCK_MINUTES = 15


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


def _access(user: dict, mfa: bool) -> str:
    return make_token(user["_id"], "access", config.ACCESS_TOKEN_HOURS * 60, mfa=mfa, tv=user.get("token_version", 0))


async def _session(user: dict, mfa: bool) -> dict:
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now()}})
    return {
        "access_token": _access(user, mfa),
        "user": public_user(user),
        "mfa_setup_required": config.MFA_ENFORCE and not user.get("mfa_enabled") and await mfa_required_for(user),
    }


async def _check_lock(email: str):
    since = now() - timedelta(minutes=LOCK_MINUTES)
    fails = await db.login_attempts.count_documents({"email": email, "ok": False, "at": {"$gte": since}})
    if fails >= MAX_FAILURES:
        raise HTTPException(429, f"Too many failed attempts. Try again in {LOCK_MINUTES} minutes.")


async def _record(email: str, ok: bool):
    await db.login_attempts.insert_one({"email": email, "ok": ok, "at": now()})
    if ok:
        await db.login_attempts.delete_many({"email": email, "ok": False})


def _totp_ok(secret_enc: str | None, code: str) -> bool:
    return bool(secret_enc) and pyotp.TOTP(decrypt(secret_enc)).verify(code.strip(), valid_window=1)


@router.post("/login")
async def login(body: LoginIn):
    email = body.email.strip().lower()
    await _check_lock(email)
    user = await db.users.find_one({"email": email, "kind": {"$ne": "customer"}})  # customers use /portal/login
    if not user or not user.get("active", True) or not verify_password(body.password, user.get("password_hash")):
        await _record(email, False)
        await audit.log(None, "auth.login_failed", "user", user["_id"] if user else None, meta={"email": email})
        raise HTTPException(401, "Wrong email or password")
    if user.get("mfa_enabled"):
        return {"mfa_required": True, "mfa_token": make_token(user["_id"], "mfa_pending", 5)}
    await _record(email, True)
    await audit.log(user, "auth.login", "user", user["_id"])
    return await _session(user, mfa=False)


@router.post("/mfa/verify")
async def mfa_verify(body: MfaVerifyIn):
    try:
        data = read_token(body.mfa_token, "mfa_pending")
    except jwt.PyJWTError:
        raise HTTPException(401, "Sign-in expired. Start again.")
    user = await db.users.find_one({"_id": data["sub"]})
    if not user:
        raise HTTPException(401, "Sign-in expired. Start again.")
    await _check_lock(user["email"])
    if not _totp_ok(user.get("mfa_secret_enc"), body.code):
        await _record(user["email"], False)
        await audit.log(user, "auth.mfa_failed", "user", user["_id"])
        raise HTTPException(401, "Wrong code")
    await _record(user["email"], True)
    await audit.log(user, "auth.login", "user", user["_id"], meta={"mfa": True})
    return await _session(user, mfa=True)


@router.get("/me")
async def me(user: dict = Depends(current_user_allow_setup)):
    return {"user": public_user(user), "mfa_setup_required": config.MFA_ENFORCE and not user.get("mfa_enabled") and await mfa_required_for(user)}


@router.post("/mfa/setup")
async def mfa_setup(user: dict = Depends(current_user_allow_setup)):
    # Reuse a recent pending secret so repeated calls (double renders, two tabs) show the same QR code.
    fresh = user.get("mfa_pending_at") and now() - user["mfa_pending_at"] < timedelta(minutes=10)
    if user.get("mfa_pending_secret_enc") and fresh:
        secret = decrypt(user["mfa_pending_secret_enc"])
    else:
        secret = pyotp.random_base32()
        await db.users.update_one({"_id": user["_id"]},
                                  {"$set": {"mfa_pending_secret_enc": encrypt(secret), "mfa_pending_at": now()}})
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name=config.MFA_ISSUER)
    qr_svg = segno.make(uri).svg_inline(scale=5, dark="#000", light="#fff")
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": qr_svg}


@router.post("/mfa/enable")
async def mfa_enable(body: CodeIn, user: dict = Depends(current_user_allow_setup)):
    if not _totp_ok(user.get("mfa_pending_secret_enc"), body.code):
        raise HTTPException(400, "Wrong code. Check the time on your phone and try again.")
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"mfa_enabled": True, "mfa_secret_enc": user["mfa_pending_secret_enc"]}, "$unset": {"mfa_pending_secret_enc": "", "mfa_pending_at": ""}},
    )
    user = await db.users.find_one({"_id": user["_id"]})
    await audit.log(user, "auth.mfa_enabled", "user", user["_id"])
    return await _session(user, mfa=True)


@router.post("/mfa/disable")
async def mfa_disable(body: CodeIn, user: dict = Depends(current_user_allow_setup)):
    if await mfa_required_for(user):
        raise HTTPException(400, "Your role requires multi-factor sign-in")
    if not _totp_ok(user.get("mfa_secret_enc"), body.code):
        raise HTTPException(400, "Wrong code")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"mfa_enabled": False}, "$unset": {"mfa_secret_enc": ""}})
    await audit.log(user, "auth.mfa_disabled", "user", user["_id"])
    return {"ok": True}


@router.post("/password")
async def change_password(body: PasswordIn, user: dict = Depends(current_user_allow_setup)):
    if not verify_password(body.current_password, user.get("password_hash")):
        raise HTTPException(400, "Current password is wrong")
    if len(body.new_password) < 10:
        raise HTTPException(400, "Use at least 10 characters")
    await db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"password_hash": hash_password(body.new_password)}, "$inc": {"token_version": 1}},
    )
    user = await db.users.find_one({"_id": user["_id"]})
    await audit.log(user, "auth.password_changed", "user", user["_id"])
    return {"access_token": _access(user, mfa=bool(user.get("mfa_enabled")))}


class DemoIn(BaseModel):
    user_id: str


def _demo_enabled():
    if not config.DEMO_LOGIN:
        raise HTTPException(404, "Not found")


@router.get("/demo-users")
async def demo_users():
    """Seeded demo accounts for one-click sign-in. Empty unless DEMO_LOGIN=true."""
    if not config.DEMO_LOGIN:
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
async def demo_login(body: DemoIn):
    _demo_enabled()
    if body.user_id not in DEMO_ACCOUNTS:
        raise HTTPException(403, "Not a demo account")
    user = await db.users.find_one({"_id": body.user_id, "active": True})
    if not user:
        raise HTTPException(404, "Demo account not found")
    await audit.log(user, "auth.demo_login", "user", user["_id"])
    return await _session(user, mfa=bool(user.get("mfa_enabled")))
