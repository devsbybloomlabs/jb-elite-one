"""Admin > Integrations API (P14D): status, test now, history. Super admin / admin RBAC (`admin` module)."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core import audit, integrations
from app.core.rbac import require
from app.integrations import registrations as _registrations  # noqa: F401  registers every adapter

router = APIRouter(prefix="/admin/integrations", tags=["admin"])


def _spec(key: str):
    if key not in integrations.REGISTRY:
        raise HTTPException(404, "Unknown integration")


@router.get("")
async def list_integrations(user: dict = Depends(require("admin", "view"))):
    return {**await integrations.status_all(), "monitoring": await integrations.monitoring_config()}


@router.get("/{key}")
async def one(key: str, user: dict = Depends(require("admin", "view"))):
    _spec(key)
    return await integrations.status(key)


@router.post("/{key}/test")
async def test_now(key: str, user: dict = Depends(require("admin", "edit"))):
    _spec(key)
    res = await integrations.run_check(key, "manual")
    await audit.log(user, "integration.test", "integration", key, meta={"ok": res["ok"], "mode": res["mode"]})
    return {"result": res, "status": await integrations.status(key)}


@router.get("/{key}/history")
async def history(key: str, limit: int = Query(100, le=500), user: dict = Depends(require("admin", "view"))):
    _spec(key)
    return {"items": await integrations.history(key, limit)}
