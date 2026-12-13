"""Role-based access (PLT-02): permissions by module and action, scoped by company and country.

Roles live in the `roles` collection as {module: [actions]}; "*" is a wildcard for either.
Routes declare `Depends(require("sales", "create"))`; list queries add `scope_filter(user)`.
"""

import time

from fastapi import Depends, HTTPException

from app.core.db import db
from app.core.auth import current_user

# One tab per module (PLT-01). Order is the sidebar order. Labels are JB Elite One's own names (P14A); the plain names live
# in frontend/src/lib/brand.js (keep the two in step).
MODULES = [
    ("dashboard", "Command Deck"),
    ("sales", "Deal Room"),
    ("field", "Fieldwork"),
    ("inventory", "Stockroom"),
    ("purchasing", "Sourcing"),
    ("logistics", "Freight Hub"),
    ("finance", "Treasury"),
    ("expenses", "Expenses"),
    ("hr", "People Hub"),
    ("kpi", "Scoreboard"),
    ("service", "Service Bay"),
    ("intel", "Radar"),
    ("marketing", "Spotlight"),
    ("comms", "The Desk"),
    ("support", "Care Line"),
    ("ai", "JB AI"),
    ("approvals", "Sign-off Desk"),
    ("admin", "Control Room"),
]
MODULE_KEYS = [m for m, _ in MODULES]
ACTIONS = ["view", "create", "edit", "approve", "delete", "export"]


def _allows(perms: dict, module: str, action: str) -> bool:
    for key in (module, "*"):
        acts = perms.get(key) or []
        if "*" in acts or action in acts:
            return True
    return False


def perms_privileged(perms: dict) -> bool:
    """P28 (SEC4-1): the one definition of a privileged role: it holds every module, any Control Room action, or
    `approve` on any module. Only a super admin grants, edits or resets anything privileged."""
    if "*" in perms:
        return True
    if perms.get("admin"):
        return True
    return any(a in ("approve", "*") for acts in perms.values() for a in (acts or []))


def perms_within(perms: dict, mine: dict) -> bool:
    """True when every module and action in `perms` is one the holder of `mine` has too."""
    for module, acts in (perms or {}).items():
        for a in acts or []:
            if module == "*" or a == "*":
                if not (_allows(mine, "*", "*") or (module != "*" and _allows(mine, module, "*") and a == "*")):
                    return False
            elif not _allows(mine, module, a):
                return False
    return True


async def roles_privileged(role_ids: list[str]) -> bool:
    if "super_admin" in (role_ids or []):
        return True
    async for role in db.roles.find({"_id": {"$in": role_ids or []}}, {"permissions": 1}):
        if perms_privileged(role.get("permissions") or {}):
            return True
    return False


async def load_permissions(user: dict) -> dict:
    """Merge every role's permission map into one {module: set(actions)}."""
    if "_perms" in user:
        return user["_perms"]
    merged: dict[str, set] = {}
    async for role in db.roles.find({"_id": {"$in": user.get("role_ids", [])}}):
        for module, acts in (role.get("permissions") or {}).items():
            merged.setdefault(module, set()).update(acts)
    user["_perms"] = merged
    return merged


async def can(user: dict, module: str, action: str) -> bool:
    """Role allows it and the module isn't switched off (PLT-03), so routes that check `can()` directly
    (export, approvals, files) close with the feature flag like `require()` routes do."""
    return _allows(await load_permissions(user), module, action) and await module_enabled(module)


# PLT-03 feature flags: a module switched off in the `feature_flags` rule is closed in the API too, not only hidden
# from the sidebar. Cached briefly per process; the admin rule editor clears it on save. Super Admin is never flagged.
FLAG_CACHE_SECONDS = 5.0
_flags: tuple[float, dict] = (0.0, {})


def clear_flag_cache():
    global _flags
    _flags = (0.0, {})


async def feature_flags() -> dict:
    global _flags
    if time.monotonic() - _flags[0] >= FLAG_CACHE_SECONDS:
        doc = await db.rules.find_one({"_id": "feature_flags"}, {"value": 1})
        _flags = (time.monotonic(), (doc or {}).get("value") or {})
    return _flags[1]


async def module_enabled(module: str) -> bool:
    return module == "admin" or (await feature_flags()).get(module, True) is not False


def require(module: str, action: str = "view"):
    async def dep(user: dict = Depends(current_user)) -> dict:
        if not _allows(await load_permissions(user), module, action):
            raise HTTPException(403, f"You don't have {action} access to {module}")
        if not await module_enabled(module):
            raise HTTPException(403, "This part of the system is switched off")
        return user

    dep.rbac = (module, action)  # read by the AI agent's tool catalog (app/ai/agent/catalog.py)
    return dep


def scope_filter(user: dict, company_field: str = "company_id", country_field: str | None = None) -> dict:
    """Mongo filter limiting documents to the user's companies (and countries)."""
    out = {}
    companies = user.get("company_ids") or []
    if "*" not in companies:
        out[company_field] = {"$in": companies}
    countries = user.get("countries") or ["*"]
    if country_field and "*" not in countries:
        out[country_field] = {"$in": countries}
    return out


def in_scope(user: dict, doc: dict, company_field: str = "company_id") -> bool:
    companies = user.get("company_ids") or []
    return "*" in companies or doc.get(company_field) in companies


async def visible_modules(user: dict) -> list[dict]:
    perms = await load_permissions(user)
    flags = await feature_flags()
    return [{"key": k, "label": label} for k, label in MODULES
            if _allows(perms, k, "view") and (k == "admin" or flags.get(k, True))]


async def permissions_payload(user: dict) -> dict:
    perms = await load_permissions(user)
    return {m: sorted(a) for m, a in perms.items()}
