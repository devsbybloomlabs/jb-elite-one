"""Super admin: users and roles (PLT-03)."""

import re
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.core.org import DEPARTMENTS
from app.core.rbac import ACTIONS, MODULE_KEYS, load_permissions, perms_privileged, perms_within, require, roles_privileged
from app.core.security import hash_password
from app.core.auth import public_user
from app.modules.common import out

router = APIRouter(prefix="/admin", tags=["admin"])


def _temp_password() -> str:
    return "Jb-" + secrets.token_urlsafe(9)


async def _validate_refs(role_ids, company_ids, department):
    if role_ids is not None:
        found = {r["_id"] async for r in db.roles.find({"_id": {"$in": role_ids}}, {"_id": 1})}
        if set(role_ids) - found:
            raise HTTPException(400, f"Unknown roles: {', '.join(sorted(set(role_ids) - found))}")
    if company_ids is not None and "*" not in company_ids:
        found = {c["_id"] async for c in db.companies.find({"_id": {"$in": company_ids}}, {"_id": 1})}
        if set(company_ids) - found:
            raise HTTPException(400, f"Unknown companies: {', '.join(sorted(set(company_ids) - found))}")
    if department and department not in DEPARTMENTS:
        raise HTTPException(400, f"Department must be one of {', '.join(DEPARTMENTS)}")


async def _super_admins_left(excluding: str) -> int:
    return await db.users.count_documents({"role_ids": "super_admin", "active": True, "_id": {"$ne": excluding}})


@router.get("/users")
async def list_users(user: dict = Depends(require("admin", "view")), q: str | None = None, role: str | None = None,
                     active: bool | None = None):
    f: dict = {"kind": {"$ne": "customer"}}  # customer portal users are managed per customer, not here
    if q:
        rx = re.escape(q.strip()[:100])
        f["$or"] = [{"email": {"$regex": rx, "$options": "i"}}, {"name": {"$regex": rx, "$options": "i"}}]
    if role:
        f["role_ids"] = role
    if active is not None:
        f["active"] = active
    return {"items": [public_user(u) async for u in db.users.find(f).sort("name")]}


class UserIn(BaseModel):
    email: str
    name: str
    role_ids: list[str] = Field(default_factory=lambda: ["staff"])
    company_ids: list[str] = Field(default_factory=lambda: ["JBE-PH"])
    countries: list[str] = Field(default_factory=lambda: ["*"])
    department: str | None = None
    manager_id: str | None = None
    mfa_required: bool = False


def _is_super(user: dict) -> bool:
    return "super_admin" in (user.get("role_ids") or [])


async def _guard_grant(actor: dict, role_ids: list[str] | None, before: list[str] | None = None):
    """P28 (SEC4-1): a non-super admin may only hand out roles that are not privileged (see `rbac.perms_privileged`)
    and whose permissions they hold themselves. Roles the person already had are left alone."""
    if _is_super(actor) or not role_ids:
        return
    new = [r for r in role_ids if r not in (before or [])]
    if not new:
        return
    if "super_admin" in new:
        raise HTTPException(403, "Only a super admin can grant the super admin role")
    mine = await load_permissions(actor)
    async for role in db.roles.find({"_id": {"$in": new}}, {"permissions": 1, "name": 1}):
        perms = role.get("permissions") or {}
        if perms_privileged(perms):
            raise HTTPException(403, "Only a super admin can grant a role with approval, Control Room or full access")
        if not perms_within(perms, mine):
            raise HTTPException(403, "You can only grant roles whose access you hold yourself")


def _guard_scope(actor: dict, company_ids: list[str] | None, before: list[str] | None = None):
    """A non-super admin may only widen someone to companies they cover themselves."""
    if _is_super(actor) or not company_ids:
        return
    mine = actor.get("company_ids") or []
    extra = [c for c in company_ids if c not in (before or [])]
    if "*" in mine:
        return
    if any(c == "*" or c not in mine for c in extra):
        raise HTTPException(403, "You can only give access to companies you cover yourself")


async def _guard_target(actor: dict, target: dict):
    """P25 (SEC-B2-3), widened by P28 (SEC4-1): only a super admin may edit, reset or deactivate a super admin or
    anyone holding a privileged role (approval rights, Control Room, full access)."""
    if _is_super(actor) or not target:
        return
    if await roles_privileged(target.get("role_ids") or []):
        raise HTTPException(403, "Only a super admin can change someone with approval, Control Room or full access")


def _guard_perms(actor: dict, perms: dict | None):
    """A non-super admin can't write a privileged role, or one with access they don't hold themselves."""
    if not perms or _is_super(actor):
        return
    if perms_privileged(perms):
        raise HTTPException(403, "Only a super admin can write a role with approval, Control Room or full access")


async def _guard_role_perms(actor: dict, perms: dict | None):
    _guard_perms(actor, perms)
    if perms and not _is_super(actor) and not perms_within(perms, await load_permissions(actor)):
        raise HTTPException(403, "You can only write roles whose access you hold yourself")


@router.post("/users")
async def create_user(body: UserIn, user: dict = Depends(require("admin", "create"))):
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "Enter a valid email")
    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "A user with that email already exists")
    await _validate_refs(body.role_ids, body.company_ids, body.department)
    await _guard_grant(user, body.role_ids)
    _guard_scope(user, body.company_ids)
    temp = _temp_password()
    doc = {**body.model_dump(), "_id": new_id("usr"), "email": email, "active": True, "mfa_enabled": False,
           "password_hash": hash_password(temp), "must_change_password": True, "temp_password_at": now(), "token_version": 0, "created_at": now()}
    await db.users.insert_one(doc)
    await audit.log(user, "user.created", "user", doc["_id"], after=doc)
    # P25 (FLOW2-1): an employee record with this email and no login gets this one
    await db.employees.update_one({"email": {"$in": list({email, body.email.strip()})}, "user_id": None},
                                  {"$set": {"user_id": doc["_id"], "updated_at": now()}})
    return {"user": public_user(doc), "temporary_password": temp}


class UserPatch(BaseModel):
    name: str | None = None
    role_ids: list[str] | None = None
    company_ids: list[str] | None = None
    countries: list[str] | None = None
    department: str | None = None
    manager_id: str | None = None
    mfa_required: bool | None = None
    active: bool | None = None
    reason: str | None = None


@router.patch("/users/{uid}")
async def update_user(uid: str, body: UserPatch, user: dict = Depends(require("admin", "edit"))):
    before = await db.users.find_one({"_id": uid})
    if not before:
        raise HTTPException(404, "User not found")
    await _guard_target(user, before)
    changes = body.model_dump(exclude_unset=True, exclude={"reason"})
    await _validate_refs(changes.get("role_ids"), changes.get("company_ids"), changes.get("department"))
    if uid == user["_id"] and not _is_super(user) and any(k in changes for k in ("role_ids", "company_ids")):
        raise HTTPException(403, "You can't change your own roles or companies")
    await _guard_grant(user, changes.get("role_ids"), before.get("role_ids"))
    _guard_scope(user, changes.get("company_ids"), before.get("company_ids"))
    losing_admin = ("role_ids" in changes and "super_admin" not in changes["role_ids"]) or changes.get("active") is False
    if "super_admin" in before.get("role_ids", []) and losing_admin and not await _super_admins_left(uid):
        raise HTTPException(400, "Keep at least one active super admin")
    if uid == user["_id"] and changes.get("active") is False:
        raise HTTPException(400, "You can't deactivate yourself")
    update: dict = {"$set": {**changes, "updated_at": now()}}
    if changes.get("active") is False or "role_ids" in changes or "company_ids" in changes:
        update["$inc"] = {"token_version": 1}  # sign the user out so new access applies immediately
    await db.users.update_one({"_id": uid}, update)
    after = await db.users.find_one({"_id": uid})
    await audit.log(user, "user.updated", "user", uid, before=before, after=after, reason=body.reason)
    return {"user": public_user(after)}


@router.post("/users/{uid}/reset-password")
async def reset_password(uid: str, user: dict = Depends(require("admin", "edit"))):
    target = await db.users.find_one({"_id": uid})
    if not target:
        raise HTTPException(404, "User not found")
    await _guard_target(user, target)
    temp = _temp_password()
    await db.users.update_one({"_id": uid}, {"$set": {"password_hash": hash_password(temp), "must_change_password": True, "temp_password_at": now()},
                                             "$inc": {"token_version": 1}})
    await audit.log(user, "user.password_reset", "user", uid)
    return {"temporary_password": temp}


@router.post("/users/{uid}/reset-mfa")
async def reset_mfa(uid: str, user: dict = Depends(require("admin", "edit"))):
    await _guard_target(user, await db.users.find_one({"_id": uid}))
    r = await db.users.update_one({"_id": uid}, {"$set": {"mfa_enabled": False},
                                                 "$unset": {"mfa_secret_enc": "", "mfa_pending_secret_enc": ""},
                                                 "$inc": {"token_version": 1}})
    if not r.matched_count:
        raise HTTPException(404, "User not found")
    await audit.log(user, "user.mfa_reset", "user", uid)
    return {"ok": True}


class RoleIn(BaseModel):
    id: str | None = None
    name: str
    permissions: dict[str, list[str]]
    mfa_required: bool = False


def _check_perms(perms: dict):
    for module, acts in perms.items():
        if module != "*" and module not in MODULE_KEYS:
            raise HTTPException(400, f"Unknown module {module}")
        bad = [a for a in acts if a != "*" and a not in ACTIONS]
        if bad:
            raise HTTPException(400, f"Unknown actions {bad}")


@router.post("/roles")
async def create_role(body: RoleIn, user: dict = Depends(require("admin", "create"))):
    _check_perms(body.permissions)
    await _guard_role_perms(user, body.permissions)
    rid = body.id or body.name.strip().lower().replace(" ", "_")
    if await db.roles.find_one({"_id": rid}):
        raise HTTPException(409, "Role already exists")
    doc = {"_id": rid, "name": body.name, "permissions": body.permissions, "mfa_required": body.mfa_required,
           "system": False, "created_at": now()}
    await db.roles.insert_one(doc)
    await audit.log(user, "role.created", "role", rid, after=doc)
    return out(doc)


class RolePatch(BaseModel):
    name: str | None = None
    permissions: dict[str, list[str]] | None = None
    mfa_required: bool | None = None
    reason: str | None = None


@router.patch("/roles/{rid}")
async def update_role(rid: str, body: RolePatch, user: dict = Depends(require("admin", "edit"))):
    before = await db.roles.find_one({"_id": rid})
    if not before:
        raise HTTPException(404, "Role not found")
    if before.get("system") and body.permissions is not None:
        raise HTTPException(400, "The super admin role's permissions can't be changed")
    if not _is_super(user) and perms_privileged(before.get("permissions") or {}):
        raise HTTPException(403, "Only a super admin can change a role with approval, Control Room or full access")
    changes = body.model_dump(exclude_unset=True, exclude={"reason"})
    if "permissions" in changes:
        _check_perms(changes["permissions"])
        await _guard_role_perms(user, changes["permissions"])
    await db.roles.update_one({"_id": rid}, {"$set": {**changes, "updated_at": now()}})
    after = await db.roles.find_one({"_id": rid})
    await audit.log(user, "role.updated", "role", rid, before=before, after=after, reason=body.reason)
    return out(after)


@router.delete("/roles/{rid}")
async def delete_role(rid: str, user: dict = Depends(require("admin", "delete"))):
    role = await db.roles.find_one({"_id": rid})
    if not role:
        raise HTTPException(404, "Role not found")
    if role.get("system"):
        raise HTTPException(400, "System roles can't be deleted")
    if not _is_super(user) and perms_privileged(role.get("permissions") or {}):
        raise HTTPException(403, "Only a super admin can delete a role with approval, Control Room or full access")
    if await db.users.count_documents({"role_ids": rid}):
        raise HTTPException(400, "Role is still assigned to users")
    await db.roles.delete_one({"_id": rid})
    await audit.log(user, "role.deleted", "role", rid, before=role)
    return {"ok": True}
