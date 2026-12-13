from fastapi import APIRouter, Depends

from app.core.db import db
from app.core.org import DEPARTMENTS
from app.core.rbac import ACTIONS, MODULES, permissions_payload, visible_modules
from app.rules import get
from app.core.auth import current_user
from app.modules.common import out

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/nav")
async def nav(user: dict = Depends(current_user)):
    return {"modules": await visible_modules(user), "permissions": await permissions_payload(user)}


@router.get("/modules")
async def modules(user: dict = Depends(current_user)):
    return {"modules": [{"key": k, "label": label} for k, label in MODULES], "actions": ACTIONS}


@router.get("/branding")
async def branding():
    """Public: the login page needs it before sign-in."""
    return await get("branding", {})


@router.get("/runtime-config")
async def runtime_config(user: dict = Depends(current_user)):
    """Non-secret settings the web app reads at run time (map tiles, Bloom embed addresses), saved in Integrations."""
    from app.integrations.registrations import public_config
    return public_config()


@router.get("/companies")
async def companies(user: dict = Depends(current_user)):
    # only the businesses this person works in (P24, SEC-B-23); CEO and group roles have "*"
    mine = [c for c in (user.get("company_ids") or []) if c != "*"]
    f = {} if "*" in (user.get("company_ids") or []) else {"_id": {"$in": mine}}
    return {"items": [out(c) async for c in db.companies.find(f).sort("_id")]}


@router.get("/departments")
async def departments(user: dict = Depends(current_user)):
    return {"items": DEPARTMENTS}
