from fastapi import APIRouter, Depends

from app.core.rbac import ACTIONS, MODULES, permissions_payload, visible_modules
from app.modules.auth.deps import current_user

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/nav")
async def nav(user: dict = Depends(current_user)):
    return {"modules": await visible_modules(user), "permissions": await permissions_payload(user)}


@router.get("/modules")
async def modules(user: dict = Depends(current_user)):
    return {"modules": [{"key": k, "label": label} for k, label in MODULES], "actions": ACTIONS}
