"""CSX-01/02 portal access: approved email domains, access requests, invites, sign-in and the customer's own users.

Public routes (request access, invite check, set password, login, demo login) never say whether a domain or an email
is known. Staff routes (`/portal/admin/...`) need the sales permission on a customer in their company scope; the
customer's portal admin and top management approve requests and manage users for their own company only."""

import hashlib
import re
import secrets
from datetime import timedelta
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from app.core import audit, config, startup_checks
from app.core.auth import _ip_counted, check_login_lock, client_ip, email_domain, portal_user, record_login_attempt
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import in_scope, require, scope_filter
from app.core.security import hash_password, verify_password
from app.core.settings_store import get_setting
from app.integrations.messaging import send_email
from app.modules.portal import common as pc

router = APIRouter()

REQUEST_ACCEPTED = {"ok": True, "message": "Thanks. If your company has portal access with JB Elite, you will get an "
                                          "email once your request is approved."}
MIN_PASSWORD = 10
MAX_PENDING = 25  # open requests per customer; more are dropped silently (the public form is not a flood channel)
MAX_PER_IP_HOUR = 5  # P25 (SEC-B2-9): one address can't fill a customer's queue and block real requests
MAX_PER_CUSTOMER_HOUR = 8
NOTIFY_EVERY_MIN = 15  # staff get one access-request notification per customer per window


# ---------- shared ----------

def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _base_url(request: Request | None) -> str:
    """Where invite links point: PORTAL_BASE_URL, else a trusted caller Origin (core/links)."""
    from app.core.links import base_url
    return base_url(request, "PORTAL_BASE_URL")


async def _customer(code: str, extra: dict | None = None) -> dict | None:
    return await db.customers.find_one({"code": code, "active": {"$ne": False}, **(extra or {})})


async def _owner_ids(cust: dict) -> list[str]:
    owner = await db.users.find_one({"email": cust.get("account_owner_email"), "kind": {"$ne": "customer"},
                                     "active": True}, {"_id": 1}) if cust.get("account_owner_email") else None
    return [owner["_id"]] if owner else []


async def _expire_requests(q: dict):
    await db.portal_requests.update_many({**q, "status": "pending", "expires_at": {"$lte": now()}},
                                         {"$set": {"status": "expired"}})


def _request_out(r: dict) -> dict:
    return {**pc.pick(r, "email", "name", "title", "status", "portal_role", "created_at", "expires_at", "decided_at"),
            "id": r["_id"], "decided_by": pc.first_name(r.get("decided_by"))}


async def send_invite(user: dict, cust: dict, by: dict, request: Request | None, purpose: str = "invite") -> dict:
    """New single-use invite (sha256-hashed token), older open invites for the user revoked, link mailed. `purpose`
    "reset" (P24, forgot password) uses the same single-use set-password link with reset wording."""
    rules = await pc.access_rules()
    token = secrets.token_urlsafe(32)
    t = now()
    await db.portal_invites.update_many({"user_id": user["_id"], "used_at": None, "revoked": {"$ne": True}},
                                        {"$set": {"revoked": True, "revoked_at": t}})
    inv = {"_id": new_id("pinv"), "token_hash": _hash(token), "user_id": user["_id"], "email": user["email"],
           "customer_code": cust["code"], "company_id": cust.get("company_id"), "created_at": t,
           "expires_at": t + timedelta(hours=int(rules.get("invite_hours") or 72)), "used_at": None,
           "created_by": audit.actor_of(by)}
    await db.portal_invites.insert_one(inv)
    if user.get("deactivated_at") and not user.get("password_hash"):  # an admin re-inviting re-enables the person
        await db.users.update_one({"_id": user["_id"]}, {"$unset": {"deactivated_at": ""}})
    link = f"{_base_url(request)}/portal/set-password?token={token}"
    hours = int(rules.get("invite_hours") or 72)
    if purpose == "reset":
        subject = "Reset your JB Elite customer portal password"
        body = (f"Hello {user.get('name') or ''},\n\nSomeone asked to reset the password for {user['email']} on the JB Elite "
                f"customer portal. Choose a new one with this link (valid for {hours} hours, single use):\n\n{link}\n\n"
                f"If it wasn't you, ignore this email; your password stays as it is.\n\nJB Elite")
    else:
        subject = "Your JB Elite customer portal access"
        body = (f"Hello {user.get('name') or ''},\n\nYou now have access to the JB Elite customer portal for "
                f"{cust.get('name')}. Set your password with this link (valid for {hours} hours, single use):\n\n{link}\n\n"
                f"After that, sign in at {_base_url(request)}/portal/login with {user['email']}.\n\nJB Elite")
    await send_email(user["email"], subject, body,
                     {"kind": "portal_invite", "purpose": purpose, "invite_id": inv["_id"], "user_id": user["_id"], "link": link})
    await audit.log(by, "portal.invite_sent", "user", user["_id"], meta={"invite_id": inv["_id"], "email": user["email"]},
                    company_id=cust.get("company_id"))
    return {"invite_id": inv["_id"], "expires_at": inv["expires_at"]}


async def approve_request(req: dict, role: str, by: dict, request: Request) -> dict:
    pc.valid_role(role)
    cust = await _customer(req["customer_code"])
    if not pc.domain_ok(req["email"], cust):
        raise HTTPException(409, "This email domain is no longer approved for the customer")
    if await db.users.find_one({"email": req["email"], "kind": {"$ne": "customer"}}, {"_id": 1}):
        raise HTTPException(409, "This email belongs to a JB Elite staff account")
    existing = await db.users.find_one({"email": req["email"], "kind": "customer"}, {"customer_code": 1})
    if existing and existing.get("customer_code") != cust["code"]:
        raise HTTPException(409, "This email already has portal access for another customer")
    t = now()
    claimed = await db.portal_requests.update_one(  # single conditional update: only one approver wins
        {"_id": req["_id"], "status": "pending", "expires_at": {"$gt": t}},
        {"$set": {"status": "approved", "portal_role": role, "decided_at": t, "decided_by": audit.actor_of(by)}})
    if not claimed.modified_count:
        raise HTTPException(409, "This request was already handled or has expired")
    user = await db.users.find_one({"email": req["email"], "kind": "customer"})
    if not user:
        user = {"_id": new_id("cusr"), "email": req["email"], "name": req.get("name"), "title": req.get("title"),
                "kind": "customer", "customer_code": cust["code"], "company_id": cust.get("company_id"),
                "portal_role": role, "role_ids": [], "company_ids": [], "active": False, "password_hash": None,
                "token_version": 0, "created_at": t, "created_by": audit.actor_of(by), "request_id": req["_id"]}
        try:
            await db.users.insert_one(user)
        except DuplicateKeyError:
            raise HTTPException(409, "This email already has an account")
    else:
        await db.users.update_one({"_id": user["_id"]}, {"$set": {"portal_role": role}})
        user["portal_role"] = role
    await audit.log(by, "portal.request_approved", "portal_request", req["_id"],
                    after={"email": req["email"], "portal_role": role, "user_id": user["_id"]},
                    company_id=cust.get("company_id"))
    inv = await send_invite(user, cust, by, request)
    return {"ok": True, "user": pc.public_user(user), **inv}


async def reject_request(req: dict, by: dict, reason: str | None) -> dict:
    r = await db.portal_requests.update_one(
        {"_id": req["_id"], "status": "pending"},
        {"$set": {"status": "rejected", "decided_at": now(), "decided_by": audit.actor_of(by), "reason": reason}})
    if not r.modified_count:
        raise HTTPException(409, "This request was already handled")
    await audit.log(by, "portal.request_rejected", "portal_request", req["_id"], reason=reason,
                    company_id=req.get("company_id"))
    return {"ok": True}


async def update_user(target: dict, role: str | None, active: bool | None, by: dict, *, guard_last_admin: bool) -> dict:
    sets: dict = {}
    inc: dict = {}
    if role is not None and role != target.get("portal_role"):
        sets["portal_role"] = pc.valid_role(role)
    unsets: dict = {}
    pending_off = active is False and not target.get("active") and not target.get("deactivated_at")
    if active is not None and (active != bool(target.get("active")) or pending_off):
        if active and not target.get("password_hash"):
            raise HTTPException(400, "This person has not set a password yet. Resend the invite instead.")
        if not active and by.get("_id") == target["_id"]:
            raise HTTPException(400, "You can't deactivate your own account")
        sets["active"] = active
        if active:
            unsets["deactivated_at"] = ""
        else:  # ends their sessions at once and kills any open invite link (an invite never reactivates them)
            inc["token_version"] = 1
            sets["deactivated_at"] = now()
            await db.portal_invites.update_many({"user_id": target["_id"], "used_at": None, "revoked": {"$ne": True}},
                                                {"$set": {"revoked": True, "revoked_at": sets["deactivated_at"]}})
    if not sets:
        return pc.public_user(target)
    removes_admin = target.get("portal_role") == "admin" and target.get("active") and (
        sets.get("portal_role", "admin") != "admin" or sets.get("active") is False)
    if guard_last_admin and removes_admin:
        others = await db.users.count_documents({"kind": "customer", "customer_code": target["customer_code"],
                                                 "portal_role": "admin", "active": True, "_id": {"$ne": target["_id"]}})
        if not others:
            raise HTTPException(409, "Keep at least one active portal admin for your company")
    await db.users.update_one({"_id": target["_id"]}, {"$set": {**sets, "updated_at": now()}, **({"$inc": inc} if inc else {}),
                                                       **({"$unset": unsets} if unsets else {})})
    after = await db.users.find_one({"_id": target["_id"]})
    await audit.log(by, "portal.user_updated", "user", target["_id"],
                    before={k: target.get(k) for k in sets}, after={k: after.get(k) for k in sets},
                    company_id=target.get("company_id"))
    return pc.public_user(after)


async def access_summary(cust: dict) -> dict:
    await _expire_requests({"customer_code": cust["code"]})
    pending = [_request_out(r) async for r in db.portal_requests.find({"customer_code": cust["code"], "status": "pending"})
               .sort("created_at", -1).limit(200)]
    recent = [_request_out(r) async for r in db.portal_requests.find(
        {"customer_code": cust["code"], "status": {"$ne": "pending"}}).sort("created_at", -1).limit(20)]
    users = [pc.public_user(u) async for u in db.users.find({"kind": "customer", "customer_code": cust["code"]})
             .sort([("active", -1), ("name", 1)]).limit(500)]
    return {"code": cust["code"], "name": cust.get("name"), "domains": cust.get("portal_domains") or [],
            "requests": pending, "recent_requests": recent, "users": users, "roles": [
                {"value": r, "label": pc.ROLE_LABELS[r]} for r in pc.ROLE_LABELS]}


# ---------- public ----------

class RequestAccessIn(BaseModel):
    email: str = Field(..., max_length=254)
    name: str = Field(..., min_length=2, max_length=120)
    title: str | None = Field(None, max_length=120)


@router.post("/request-access", status_code=202)
async def request_access(body: RequestAccessIn, request: Request):
    """CSX-02. Always the same 202 body, so the form never reveals whether a domain or email is known."""
    ip = client_ip(request)
    hour = now() - timedelta(hours=1)
    if _ip_counted(ip) and await db.portal_requests.count_documents({"ip": ip, "created_at": {"$gte": hour}}) >= MAX_PER_IP_HOUR:
        return JSONResponse(REQUEST_ACCEPTED, status_code=202)
    email = pc.norm_email(body.email)
    dom = email_domain(email)
    cust = await db.customers.find_one({"portal_domains": dom, "active": {"$ne": False}},
                                       {"code": 1, "name": 1, "company_id": 1, "account_owner_email": 1})
    if cust and not await db.users.find_one({"email": email}, {"_id": 1}) \
            and await db.portal_requests.count_documents({"customer_code": cust["code"], "status": "pending"}) < MAX_PENDING \
            and await db.portal_requests.count_documents({"customer_code": cust["code"], "created_at": {"$gte": hour}}) < MAX_PER_CUSTOMER_HOUR:
        await _expire_requests({"email": email})
        rules = await pc.access_rules()
        t = now()
        doc = {"_id": new_id("preq"), "email": email, "domain": dom, "name": body.name.strip(),
               "title": (body.title or "").strip() or None, "customer_code": cust["code"],
               "company_id": cust.get("company_id"), "created_at": t, "ip": ip,
               "expires_at": t + timedelta(hours=int(rules.get("request_hours") or 720))}
        r = await db.portal_requests.update_one({"email": email, "status": "pending"}, {"$setOnInsert": doc}, upsert=True)
        recent = await db.portal_requests.count_documents(
            {"customer_code": cust["code"], "created_at": {"$gte": now() - timedelta(minutes=NOTIFY_EVERY_MIN)}})
        if r.upserted_id:
            await audit.log(None, "portal.access_requested", "portal_request", doc["_id"],
                            after={"email": email, "customer_code": cust["code"]}, company_id=cust.get("company_id"))
        if r.upserted_id and recent <= 1:  # one notification per customer per window; the rest wait in the list
            await notify(title=f"Portal access request from {cust.get('name')}", body=f"{doc['name']} ({email})",
                         user_ids=await _owner_ids(cust), roles=["sales_manager"],
                         link=f"/sales/customers/{cust['code']}", entity="portal_request", entity_id=doc["_id"])
    return JSONResponse(REQUEST_ACCEPTED, status_code=202)


class TokenIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=200)


@router.post("/invite/check")
async def invite_check(body: TokenIn):
    inv = await db.portal_invites.find_one({"token_hash": _hash(body.token), "used_at": None, "revoked": {"$ne": True},
                                            "expires_at": {"$gt": now()}})
    if not inv:
        raise HTTPException(404, "This link is invalid, already used or expired")
    user = await db.users.find_one({"_id": inv["user_id"], "kind": "customer"}, {"name": 1, "email": 1})
    cust = await _customer(inv["customer_code"])
    return {"email": inv["email"], "name": (user or {}).get("name"), "customer_name": (cust or {}).get("name"),
            "expires_at": inv["expires_at"]}


class SetPasswordIn(BaseModel):
    token: str = Field(..., min_length=10, max_length=200)
    password: str = Field(..., max_length=200)


@router.post("/set-password")
async def set_password(body: SetPasswordIn):
    if len(body.password.strip()) < MIN_PASSWORD:  # checked first so a weak password does not use up the link
        raise HTTPException(400, f"Use at least {MIN_PASSWORD} characters")
    t = now()
    inv = await db.portal_invites.find_one_and_update(  # single conditional claim: the link works once
        {"token_hash": _hash(body.token), "used_at": None, "revoked": {"$ne": True}, "expires_at": {"$gt": t}},
        {"$set": {"used_at": t}})
    if not inv:
        raise HTTPException(400, "This link is invalid, already used or expired. Ask for a new invite.")
    user = await db.users.find_one({"_id": inv["user_id"], "kind": "customer"})
    cust = await _customer(inv["customer_code"])
    if not user or not pc.domain_ok(user["email"], cust):
        raise HTTPException(400, "Portal access for this email domain has been removed")
    # an invite never reactivates someone an admin switched off; only an admin reactivation or a fresh invite does
    if user.get("deactivated_at") or (user.get("password_hash") and not user.get("active")):
        raise HTTPException(400, "This link is invalid, already used or expired. Ask for a new invite.")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hash_password(body.password), "active": True,
                                                              "activated_at": user.get("activated_at") or t,
                                                              "last_login_at": t}, "$inc": {"token_version": 1}})
    user = await db.users.find_one({"_id": user["_id"]})
    await audit.log(user, "portal.password_set", "user", user["_id"], meta={"invite_id": inv["_id"]},
                    company_id=user.get("company_id"))
    return await pc.session(user, cust)


class ForgotIn(BaseModel):
    email: str = Field(..., max_length=254)


FORGOT_PER_HOUR = 3


@router.post("/forgot", status_code=202)
async def forgot(body: ForgotIn, request: Request):
    """P24 (FLOW-7): a customer user who forgot their password gets a single-use set-password link by email. The answer
    is the same whether or not the address has an account."""
    email = body.email.strip().lower()
    user = await db.users.find_one({"email": email, "kind": "customer", "active": True, "password_hash": {"$exists": True}})
    if user:
        recent = await db.portal_invites.count_documents({"user_id": user["_id"], "created_at": {"$gte": now() - timedelta(hours=1)}})
        cust = await _customer(user.get("customer_code") or "")
        if recent < FORGOT_PER_HOUR and cust and pc.domain_ok(email, cust):
            await send_invite(user, cust, None, request, purpose="reset")
    return {"message": "If that email has a portal account, a link to choose a new password is on its way."}


class PortalPasswordIn(BaseModel):
    current_password: str = Field(..., max_length=200)
    new_password: str = Field(..., max_length=200)


@router.post("/me/password")
async def change_password(body: PortalPasswordIn, request: Request, user: dict = Depends(portal_user)):
    """P24 (FLOW-7): a signed-in customer user changes their own password; their other sessions end."""
    ip = client_ip(request)
    await check_login_lock(user["email"], ip)  # P25 (SEC-B2-12)
    if not verify_password(body.current_password, user.get("password_hash")):
        await record_login_attempt(user["email"], False, ip)
        raise HTTPException(400, "Current password is wrong")
    if len(body.new_password.strip()) < MIN_PASSWORD:
        raise HTTPException(400, f"Use at least {MIN_PASSWORD} characters")
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hash_password(body.new_password)},
                                                     "$inc": {"token_version": 1}})
    fresh = await db.users.find_one({"_id": user["_id"]})
    await audit.log(fresh, "portal.password_changed", "user", user["_id"], company_id=user.get("company_id"))
    return await pc.session(fresh, await _customer(user["customer_code"]))


class LoginIn(BaseModel):
    email: str = Field(..., max_length=254)
    password: str = Field(..., max_length=200)


@router.post("/login")
async def login(body: LoginIn, request: Request):
    email = body.email.strip().lower()
    ip = client_ip(request)
    await check_login_lock(email, ip)
    user = await db.users.find_one({"email": email, "kind": "customer"})
    cust = await _customer(user["customer_code"]) if user else None
    if not user or not user.get("active") or not verify_password(body.password, user.get("password_hash")) \
            or not pc.domain_ok(email, cust):
        await record_login_attempt(email, False, ip)
        await audit.log(None, "portal.login_failed", "user", user["_id"] if user else None, meta={"email": email})
        raise HTTPException(401, "Wrong email or password")
    await record_login_attempt(email, True, ip)
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now()}})
    await audit.log(user, "portal.login", "user", user["_id"], company_id=user.get("company_id"))
    return await pc.session(user, cust)


class DemoIn(BaseModel):
    email: str


@router.get("/demo-users")
async def demo_users():
    if not startup_checks.mock_allowed():
        return {"items": []}
    return {"items": [{"email": u["email"], "name": u.get("name"), "portal_role": u.get("portal_role"),
                       "role_label": pc.ROLE_LABELS.get(u.get("portal_role"))}
                      async for u in db.users.find({"kind": "customer", "seed": "p8a", "active": True}).sort("email", 1)]}


@router.post("/demo-login")
async def demo_login(body: DemoIn):
    """Password-free sign-in for seeded portal users, only on a demo server (E2E and demos; P28: never a hosted one)."""
    if not startup_checks.mock_allowed():
        raise HTTPException(404, "Not found")
    user = await db.users.find_one({"email": body.email.strip().lower(), "kind": "customer", "seed": "p8a", "active": True})
    if not user:
        raise HTTPException(403, "Not a demo portal account")
    cust = await _customer(user["customer_code"])
    if not pc.domain_ok(user["email"], cust):
        raise HTTPException(401, "Portal access for this email domain has been removed")
    await audit.log(user, "portal.demo_login", "user", user["_id"], company_id=user.get("company_id"))
    return await pc.session(user, cust)


@router.get("/me")
async def me(user: dict = Depends(portal_user)):
    return await pc.me_payload(user)


# ---------- customer side: the company's own users (section "users") ----------

class DecideIn(BaseModel):
    portal_role: str | None = None
    reason: str | None = Field(None, max_length=500)


class UserPatch(BaseModel):
    portal_role: str | None = None
    active: bool | None = None


async def _own_request(rid: str, user: dict) -> dict:
    req = await db.portal_requests.find_one({"_id": rid, "customer_code": user["customer_code"]})
    if not req:
        raise HTTPException(404, "Request not found")
    return req


async def _own_user(uid: str, user: dict) -> dict:
    target = await db.users.find_one({"_id": uid, "kind": "customer", "customer_code": user["customer_code"]})
    if not target:
        raise HTTPException(404, "User not found")
    return target


@router.get("/users")
async def my_users(user: dict = Depends(portal_user)):
    await pc.section(user, "users")
    s = await access_summary(await _customer(user["customer_code"]))
    return {"users": s["users"], "requests": s["requests"], "roles": s["roles"], "domains": s["domains"]}


def _customer_side_role_check(user: dict, role: str | None, target: dict | None = None) -> None:
    """Customer-side limit: only a portal admin grants the admin role (top management can't promote anyone, themselves
    included, to admin). An admin may still step down once another admin exists (last-admin guard in update_user)."""
    if role == "admin" and (target is None or target.get("portal_role") != "admin") and user.get("portal_role") != "admin":
        raise HTTPException(403, "Only a portal admin can give the portal admin role")


@router.post("/requests/{rid}/approve")
async def my_approve(rid: str, body: DecideIn, request: Request, user: dict = Depends(portal_user)):
    await pc.section(user, "users")
    _customer_side_role_check(user, body.portal_role)
    return await approve_request(await _own_request(rid, user), body.portal_role or "", user, request)


@router.post("/requests/{rid}/reject")
async def my_reject(rid: str, body: DecideIn, user: dict = Depends(portal_user)):
    await pc.section(user, "users")
    return await reject_request(await _own_request(rid, user), user, body.reason)


@router.put("/users/{uid}")
async def my_update_user(uid: str, body: UserPatch, user: dict = Depends(portal_user)):
    await pc.section(user, "users")
    target = await _own_user(uid, user)
    _customer_side_role_check(user, body.portal_role, target)
    return await update_user(target, body.portal_role, body.active, user, guard_last_admin=True)


@router.post("/users/{uid}/resend-invite")
async def my_resend(uid: str, request: Request, user: dict = Depends(portal_user)):
    await pc.section(user, "users")
    target = await _own_user(uid, user)
    if target.get("password_hash"):
        raise HTTPException(400, "This person already set a password")
    return await send_invite(target, await _customer(user["customer_code"]), user, request)


# ---------- staff side: Portal access tab on the customer page ----------

async def _staff_customer(code: str, user: dict) -> dict:
    cust = await db.customers.find_one({"code": code, **scope_filter(user)})
    if not cust:
        raise HTTPException(404, "Customer not found")
    return cust


async def _staff_request(rid: str, user: dict) -> dict:
    req = await db.portal_requests.find_one({"_id": rid})
    if not req or not await db.customers.find_one({"code": req["customer_code"], **scope_filter(user)}, {"_id": 1}):
        raise HTTPException(404, "Request not found")
    return req


async def _staff_target(uid: str, user: dict) -> dict:
    target = await db.users.find_one({"_id": uid, "kind": "customer"})
    if not target or not await db.customers.find_one({"code": target["customer_code"], **scope_filter(user)}, {"_id": 1}):
        raise HTTPException(404, "User not found")
    return target


class DomainsIn(BaseModel):
    domains: list[str] = Field(default_factory=list, max_length=20)


@router.get("/admin/customers/{code}")
async def admin_summary(code: str, user: dict = Depends(require("sales"))):
    return await access_summary(await _staff_customer(code, user))


@router.get("/admin/customers/{code}/domains")
async def admin_domains(code: str, user: dict = Depends(require("sales"))):
    cust = await _staff_customer(code, user)
    return {"code": cust["code"], "domains": cust.get("portal_domains") or []}


@router.put("/admin/customers/{code}/domains")
async def admin_set_domains(code: str, body: DomainsIn, user: dict = Depends(require("sales", "edit"))):
    cust = await _staff_customer(code, user)
    doms = list(dict.fromkeys(pc.norm_domain(d) for d in body.domains))
    for d in doms:  # JB Elite's own staff domains are never a customer's
        if await db.users.find_one({"kind": {"$ne": "customer"}, "email": {"$regex": f"@{re.escape(d)}$", "$options": "i"}},
                                   {"_id": 1}):
            raise HTTPException(400, f"{d} is a JB Elite staff email domain and can't be approved for a customer")
    clash = await db.customers.find_one({"code": {"$ne": cust["code"]}, "portal_domains": {"$in": doms}},
                                        {"portal_domains": 1}) if doms else None
    if clash:
        taken = sorted(set(doms) & set(clash.get("portal_domains") or []))
        raise HTTPException(409, f"{', '.join(taken)} is already approved for another customer")
    before = cust.get("portal_domains") or []
    await db.customers.update_one({"_id": cust["_id"]}, {"$set": {"portal_domains": doms}})
    removed = sorted(set(before) - set(doms))
    if removed:  # open requests from a removed domain can no longer be approved
        await db.portal_requests.update_many({"customer_code": cust["code"], "domain": {"$in": removed}, "status": "pending"},
                                             {"$set": {"status": "cancelled", "decided_at": now(),
                                                       "reason": "Email domain removed"}})
    await audit.log(user, "portal.domains_updated", "customer", cust["_id"], before={"portal_domains": before},
                    after={"portal_domains": doms}, company_id=cust.get("company_id"))
    return {"code": cust["code"], "domains": doms, "removed": removed}


class InviteIn(BaseModel):
    email: str = Field(..., max_length=254)
    name: str = Field(..., min_length=2, max_length=120)
    title: str | None = Field(None, max_length=120)
    portal_role: str


@router.post("/admin/customers/{code}/invite")
async def admin_invite(code: str, body: InviteIn, request: Request, user: dict = Depends(require("sales", "edit"))):
    """CSX-02: staff invite a portal user directly. The email must be on one of the customer's approved domains; the
    person gets the same single-use set-password link as an approved request."""
    cust = await _staff_customer(code, user)
    role = pc.valid_role(body.portal_role)
    email = pc.norm_email(body.email)
    if not pc.domain_ok(email, cust):
        raise HTTPException(409, "Use an email on one of this customer's approved domains")
    if await db.users.find_one({"email": email, "kind": {"$ne": "customer"}}, {"_id": 1}):
        raise HTTPException(409, "This email belongs to a JB Elite staff account")
    if await db.users.find_one({"email": email, "kind": "customer"}, {"_id": 1}):
        raise HTTPException(409, "This person already has a portal account. Resend their invite from the list instead.")
    t = now()
    target = {"_id": new_id("cusr"), "email": email, "name": body.name.strip(), "title": (body.title or "").strip() or None,
              "kind": "customer", "customer_code": cust["code"], "company_id": cust.get("company_id"),
              "portal_role": role, "role_ids": [], "company_ids": [], "active": False, "password_hash": None,
              "token_version": 0, "created_at": t, "created_by": audit.actor_of(user), "invited_by_staff": True}
    try:
        await db.users.insert_one(target)
    except DuplicateKeyError:
        raise HTTPException(409, "This email already has an account")
    # a pending request from the same person is answered by the invite
    await db.portal_requests.update_many({"email": email, "status": "pending"},
                                         {"$set": {"status": "approved", "portal_role": role, "decided_at": t,
                                                   "decided_by": audit.actor_of(user)}})
    await audit.log(user, "portal.user_invited", "user", target["_id"],
                    after={"email": email, "portal_role": role, "customer_code": cust["code"]},
                    company_id=cust.get("company_id"))
    inv = await send_invite(target, cust, user, request)
    return {"ok": True, "user": pc.public_user(target), **inv}


@router.post("/admin/requests/{rid}/approve")
async def admin_approve(rid: str, body: DecideIn, request: Request, user: dict = Depends(require("sales", "edit"))):
    return await approve_request(await _staff_request(rid, user), body.portal_role or "", user, request)


@router.post("/admin/requests/{rid}/reject")
async def admin_reject(rid: str, body: DecideIn, user: dict = Depends(require("sales", "edit"))):
    return await reject_request(await _staff_request(rid, user), user, body.reason)


@router.put("/admin/users/{uid}")
async def admin_update_user(uid: str, body: UserPatch, user: dict = Depends(require("sales", "edit"))):
    return await update_user(await _staff_target(uid, user), body.portal_role, body.active, user, guard_last_admin=False)


@router.post("/admin/users/{uid}/resend-invite")
async def admin_resend(uid: str, request: Request, user: dict = Depends(require("sales", "edit"))):
    target = await _staff_target(uid, user)
    if target.get("password_hash"):
        raise HTTPException(400, "This person already set a password")
    cust = await _customer(target["customer_code"])
    if not pc.domain_ok(target["email"], cust):
        raise HTTPException(409, "This email domain is no longer approved for the customer")
    return await send_invite(target, cust, user, request)


@router.get("/admin/mock/invite-mail")
async def mock_invite_mail(email: str = Query(..., max_length=254), user: dict = Depends(require("sales", "edit"))):
    """Demo and E2E only (DEMO_LOGIN=true with the mock mailbox): the newest invite email sent to an address."""
    from app.integrations.m365 import mode as m365_mode
    if not startup_checks.mock_allowed() or m365_mode() != "mock":
        raise HTTPException(404, "Not found")
    target = await db.users.find_one({"email": email.strip().lower(), "kind": "customer"}, {"customer_code": 1})
    cust = await db.customers.find_one({"_id": (target or {}).get("customer_code")}, {"company_id": 1}) if target else None
    if not target or not cust or not in_scope(user, cust):
        raise HTTPException(404, "No invite email")  # P28: a rep only reads invites for customers in their own companies
    m = await db.outbox.find_one({"channel": "email", "to": email.strip().lower(), "meta.kind": "portal_invite"},
                                 sort=[("at", -1)])
    if not m:
        raise HTTPException(404, "No invite email")
    return {"to": m["to"], "subject": m["subject"], "body": m["body"], "link": (m.get("meta") or {}).get("link"),
            "at": m["at"]}
