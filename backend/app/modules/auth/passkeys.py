"""P22 passkeys and step-up (/api/auth/passkeys, /api/auth/step-up).

A passkey is a WebAuthn credential kept on the person's phone or computer (Face ID, fingerprint, Windows Hello or a
security key). People add them under Account > Settings > Sign-in and security, after confirming their password, so a
borrowed unlocked device cannot add its own. A step-up (`core/stepup.py`) is a short-lived single-use token issued
after a passkey or the password is checked; clocking in and out needs one (rule `clock_reauth`).

Passkeys belong to one site (the relying party id is the host name the app is opened on), so the origin is read from
the request and must be one the app serves: `WEBAUTHN_ORIGINS` (comma list), else `CORS_ORIGINS`; with `*` (dev) any
origin is accepted."""

import json
from datetime import timedelta
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

from app import rules
from app.core import audit, config, stepup
from app.core.auth import check_login_lock, current_user, record_login_attempt
from app.core.db import db
from app.core.ids import new_id, now
from app.core.security import verify_password
from app.core.settings_store import get_setting

router = APIRouter(prefix="/auth", tags=["auth"])
RP_NAME = "JB Elite One"
CHALLENGE_MINUTES = 5
MAX_PASSKEYS = 10


# ---------- origin and relying party ----------

def _allowed_origins() -> list[str]:
    raw = get_setting("WEBAUTHN_ORIGINS") or ",".join(config.CORS_ORIGINS)
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


def _origin(request: Request) -> tuple[str, str]:
    """(origin, rp_id) of the page that asked. Browsers send Origin on every POST; Referer is the fallback."""
    origin = (request.headers.get("origin") or "").rstrip("/")
    if not origin or origin == "null":
        ref = urlparse(request.headers.get("referer") or "")
        origin = f"{ref.scheme}://{ref.netloc}" if ref.scheme and ref.netloc else ""
    u = urlparse(origin)
    if u.scheme not in ("https", "http") or not u.hostname:
        raise HTTPException(400, "Passkeys work only from the app in a browser.")
    allowed = _allowed_origins()
    # "*" (CORS in dev) covers only this machine: a passkey is bound to its origin, so any other one must be listed
    wild_ok = "*" in allowed and u.hostname in ("localhost", "127.0.0.1")
    if not wild_ok and origin not in allowed:
        raise HTTPException(400, "Passkeys are not set up for this address. Ask an admin to add it to WEBAUTHN_ORIGINS.")
    if u.scheme == "http" and u.hostname not in ("localhost", "127.0.0.1"):
        raise HTTPException(400, "Passkeys need a secure (https) address.")
    host = u.hostname
    if host.replace(".", "").isdigit() and host != "127.0.0.1":
        raise HTTPException(400, "Passkeys need a named address, not an IP address. Use your password.")
    return origin, host


async def _save_challenge(user: dict, kind: str, challenge: bytes, origin: str, rp_id: str, purpose: str | None = None) -> str:
    cid = new_id("wch")
    await db.webauthn_challenges.insert_one({"_id": cid, "user_id": user["_id"], "kind": kind, "purpose": purpose,
                                             "challenge": bytes_to_base64url(challenge), "origin": origin, "rp_id": rp_id,
                                             "created_at": now(), "expires_at": now() + timedelta(minutes=CHALLENGE_MINUTES)})
    return cid


async def _take_challenge(user: dict, cid: str, kind: str) -> dict:
    """Challenges are single use: taken (deleted) on the first try, right or wrong."""
    ch = await db.webauthn_challenges.find_one_and_delete({"_id": cid, "user_id": user["_id"], "kind": kind})
    if not ch or ch["expires_at"].replace(tzinfo=now().tzinfo) < now():
        raise HTTPException(400, "That passkey request expired. Try again.")
    return ch


def _device(request: Request) -> str:
    ua = request.headers.get("user-agent", "")
    os_ = next((n for k, n in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows"),
                               ("Macintosh", "Mac"), ("CrOS", "Chromebook"), ("Linux", "Linux")) if k in ua), "")
    return f"Passkey on {os_}" if os_ else "Passkey"


async def _minutes(purpose: str) -> int:
    if purpose == "clock":
        cfg = await rules.get("clock_reauth", {}) or {}
        return int(cfg.get("token_minutes") or 5)
    return 5


# ---------- step-up with the password ----------

class StepUpIn(BaseModel):
    purpose: str = Field(..., pattern="^(clock|passkey|mcp_token)$")
    password: str = Field(..., min_length=1, max_length=200)


@router.post("/step-up")
async def step_up_password(body: StepUpIn, user: dict = Depends(current_user)):
    """The password, checked again. Wrong answers count toward the same sign-in lockout as the login page."""
    await check_login_lock(user["email"])
    if not verify_password(body.password, user.get("password_hash")):
        await record_login_attempt(user["email"], False)
        await audit.log(user, "auth.stepup_failed", "user", user["_id"], meta={"purpose": body.purpose, "method": "password"})
        raise HTTPException(403, "That password is not right.")
    await record_login_attempt(user["email"], True)
    return stepup.issue(user, body.purpose, "password", await _minutes(body.purpose))


# ---------- step-up with a passkey ----------

class PurposeIn(BaseModel):
    purpose: str = Field(..., pattern="^(clock|passkey|mcp_token)$")


@router.post("/step-up/passkey/options")
async def step_up_passkey_options(body: PurposeIn, request: Request, user: dict = Depends(current_user)):
    origin, rp_id = _origin(request)
    creds = [c async for c in db.passkeys.find({"user_id": user["_id"], "rp_id": rp_id})]
    if not creds:
        raise HTTPException(409, {"code": "no_passkey", "message": "You have no passkey for this address yet. Use your password."})
    opts = generate_authentication_options(
        rp_id=rp_id, user_verification=UserVerificationRequirement.REQUIRED,
        allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["credential_id"])) for c in creds])
    cid = await _save_challenge(user, "authenticate", opts.challenge, origin, rp_id, body.purpose)
    return {"challenge_id": cid, "options": json.loads(options_to_json(opts))}


class PasskeyAnswerIn(BaseModel):
    challenge_id: str
    credential: dict


@router.post("/step-up/passkey")
async def step_up_passkey(body: PasskeyAnswerIn, request: Request, user: dict = Depends(current_user)):
    ch = await _take_challenge(user, body.challenge_id, "authenticate")
    cred_id = body.credential.get("id") or body.credential.get("rawId")
    pk = await db.passkeys.find_one({"user_id": user["_id"], "credential_id": cred_id, "rp_id": ch["rp_id"]})
    if not pk:
        raise HTTPException(403, "That passkey is not on your account.")
    try:
        v = verify_authentication_response(
            credential=body.credential, expected_challenge=base64url_to_bytes(ch["challenge"]), expected_rp_id=ch["rp_id"],
            expected_origin=ch["origin"], credential_public_key=base64url_to_bytes(pk["public_key"]),
            credential_current_sign_count=int(pk.get("sign_count") or 0), require_user_verification=True)
    except Exception:
        await audit.log(user, "auth.stepup_failed", "user", user["_id"], meta={"purpose": ch.get("purpose"), "method": "passkey"})
        raise HTTPException(403, "The passkey check did not go through. Try again or use your password.")
    await db.passkeys.update_one({"_id": pk["_id"]}, {"$set": {"sign_count": v.new_sign_count, "last_used_at": now()}})
    return stepup.issue(user, ch.get("purpose") or "clock", "passkey", await _minutes(ch.get("purpose") or "clock"))


# ---------- the person's passkeys ----------

def _pk_out(p: dict) -> dict:
    return {"id": p["_id"], "name": p.get("name"), "rp_id": p.get("rp_id"), "created_at": p.get("created_at"),
            "last_used_at": p.get("last_used_at")}


@router.get("/passkeys")
async def my_passkeys(user: dict = Depends(current_user)):
    return {"items": [_pk_out(p) async for p in db.passkeys.find({"user_id": user["_id"]}).sort("created_at", -1)]}


@router.post("/passkeys/options")
async def passkey_register_options(request: Request, user: dict = Depends(current_user)):
    """Adding a passkey needs a fresh step-up (purpose "passkey"): the password, or a passkey already on the account."""
    proof = await stepup.check(request, user, "passkey")
    if not proof:
        raise HTTPException(428, {"code": "reauth_required", "message": "Confirm your password to add a passkey."})
    origin, rp_id = _origin(request)
    have = [p async for p in db.passkeys.find({"user_id": user["_id"]}, {"credential_id": 1, "rp_id": 1})]
    if len(have) >= MAX_PASSKEYS:
        raise HTTPException(409, f"You already have {MAX_PASSKEYS} passkeys. Remove one first.")
    opts = generate_registration_options(
        rp_id=rp_id, rp_name=RP_NAME, user_id=user["_id"].encode(), user_name=user["email"],
        user_display_name=user.get("name") or user["email"],
        authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.PREFERRED,
                                                               user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(p["credential_id"])) for p in have if p.get("rp_id") == rp_id])
    cid = await _save_challenge(user, "register", opts.challenge, origin, rp_id)
    await stepup.consume(proof)
    return {"challenge_id": cid, "options": json.loads(options_to_json(opts))}


class PasskeyRegisterIn(BaseModel):
    challenge_id: str
    credential: dict
    name: str | None = Field(None, max_length=60)


@router.post("/passkeys")
async def passkey_register(body: PasskeyRegisterIn, request: Request, user: dict = Depends(current_user)):
    ch = await _take_challenge(user, body.challenge_id, "register")
    try:
        v = verify_registration_response(credential=body.credential, expected_challenge=base64url_to_bytes(ch["challenge"]),
                                         expected_rp_id=ch["rp_id"], expected_origin=ch["origin"], require_user_verification=True)
    except Exception:
        raise HTTPException(400, "The passkey could not be added. Try again.")
    cred_id = bytes_to_base64url(v.credential_id)
    if await db.passkeys.find_one({"credential_id": cred_id}, {"_id": 1}):
        raise HTTPException(409, "That passkey is already added.")
    doc = {"_id": new_id("pk"), "user_id": user["_id"], "credential_id": cred_id,
           "public_key": bytes_to_base64url(v.credential_public_key), "sign_count": v.sign_count, "rp_id": ch["rp_id"],
           "transports": (body.credential.get("response") or {}).get("transports") or [],
           "name": (body.name or "").strip() or _device(request), "created_at": now(), "last_used_at": None}
    await db.passkeys.insert_one(doc)
    await audit.log(user, "auth.passkey_added", "user", user["_id"], meta={"passkey": doc["_id"], "rp_id": ch["rp_id"]})
    return _pk_out(doc)


@router.delete("/passkeys/{pid}")
async def passkey_remove(pid: str, user: dict = Depends(current_user)):
    r = await db.passkeys.delete_one({"_id": pid, "user_id": user["_id"]})
    if not r.deleted_count:
        raise HTTPException(404, "Passkey not found")
    await audit.log(user, "auth.passkey_removed", "user", user["_id"], meta={"passkey": pid})
    return {"ok": True}
