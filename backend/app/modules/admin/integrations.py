"""Admin > Integrations API (P14D, P16B): status, saved settings, test now, history. Super admin / admin RBAC (`admin` module).

Settings are saved through `core/settings_store.py`: secrets are encrypted at rest and only ever returned masked.
Saving needs `admin:edit`. The audit log records which settings changed, never their values."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, integrations, settings_store
from app.core.rbac import require
from app.integrations import registrations as _registrations  # noqa: F401  registers every adapter

router = APIRouter(prefix="/admin/integrations", tags=["admin"])


def _spec(key: str) -> dict:
    if key not in integrations.REGISTRY:
        raise HTTPException(404, "Unknown integration")
    return integrations.REGISTRY[key]


@router.get("")
async def list_integrations(user: dict = Depends(require("admin", "view"))):
    return {**await integrations.status_all(), "monitoring": await integrations.monitoring_config()}


@router.get("/{key}")
async def one(key: str, user: dict = Depends(require("admin", "view"))):
    _spec(key)
    return await integrations.status(key)


class SettingsBody(BaseModel):
    values: dict[str, str] = Field(default_factory=dict, max_length=30)  # NAME -> new value (blank secret = keep it)
    clear: list[str] = Field(default_factory=list, max_length=30)  # NAMEs to remove (falls back to the server environment)


@router.put("/{key}/settings")
async def save_settings(key: str, body: SettingsBody, user: dict = Depends(require("admin", "edit"))):
    spec = _spec(key)
    editable = {f["name"]: f for f in spec["fields"] if not f["readonly"]}
    for name in [*body.values, *body.clear]:
        if name not in editable:
            raise HTTPException(400, f"{name} cannot be changed here")
    saved, cleared = [], []
    for name, value in body.values.items():
        f = editable[name]
        value = value.strip()
        if f["secret"] and not value:
            continue  # an empty secret box means "keep the saved one"; clearing is explicit
        if value and f["kind"] == "url" and not value.startswith(("http://", "https://")):
            raise HTTPException(400, f"{f['label']} must start with http:// or https://")
        if value and f["kind"] == "choice" and value not in f["choices"]:
            raise HTTPException(400, f"{f['label']} must be one of: {', '.join(f['choices'])}")
        if value and f["kind"] == "number" and not value.isdigit():
            raise HTTPException(400, f"{f['label']} must be a whole number")
        try:
            if value:
                await settings_store.save(name, value, user)
                saved.append(name)
            elif settings_store.source_of(name) == "saved":
                await settings_store.clear(name, user)
                cleared.append(name)
        except ValueError as e:
            raise HTTPException(400, str(e))
    for name in body.clear:
        if name not in cleared and settings_store.source_of(name) == "saved":
            await settings_store.clear(name, user)
            cleared.append(name)
    if saved or cleared:
        await audit.log(user, "integration.settings", "integration", key, meta={"saved": saved, "cleared": cleared})
    return {"saved": saved, "cleared": cleared, "status": await integrations.status(key)}


@router.post("/web_push/generate-keys")
async def generate_web_push_keys(user: dict = Depends(require("admin", "edit"))):
    """Create a VAPID pair and save both halves. Replaces any pair saved before (browsers must subscribe again)."""
    from app.core.db import db
    from app.integrations import webpush
    keys = webpush.generate_keys()
    await settings_store.save("VAPID_PUBLIC_KEY", keys["public"], user)
    await settings_store.save("VAPID_PRIVATE_KEY", keys["private"], user)
    await db.web_push_subscriptions.delete_many({})  # subscriptions made with the old key can no longer be used
    await audit.log(user, "integration.settings", "integration", "web_push", meta={"saved": ["VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY"]})
    return {"status": await integrations.status("web_push")}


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
