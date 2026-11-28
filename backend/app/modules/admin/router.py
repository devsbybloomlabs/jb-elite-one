"""Super admin API (PLT-03): JB Elite manages users, roles, rules and settings itself."""

from fastapi import APIRouter, Depends

from app.core.db import db
from app.core.rbac import require

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/roles")
async def list_roles(user: dict = Depends(require("admin", "view"))):
    return {"items": [{**r, "id": r.pop("_id")} async for r in db.roles.find().sort("name")]}
