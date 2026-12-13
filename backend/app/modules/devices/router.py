"""/api/devices: the mobile app registers its Expo push token after sign-in and removes it on sign-out (MOB-04).
One row per token; a token that moves to another user (shared phone) follows the latest sign-in."""

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.core.auth import current_user

router = APIRouter(prefix="/devices", tags=["devices"])
TOKEN_RX = re.compile(r"^(ExponentPushToken|ExpoPushToken)\[[A-Za-z0-9_\-]{10,200}\]$")
MAX_PER_USER = 10


async def ensure_indexes():
    await db.devices.create_index("token", unique=True)
    await db.devices.create_index([("user_id", 1), ("last_seen", -1)])
    await db.web_push_subscriptions.create_index("endpoint", unique=True)
    await db.web_push_subscriptions.create_index([("user_id", 1), ("last_seen", -1)])


class DeviceIn(BaseModel):
    token: str = Field(..., max_length=260)
    platform: str = Field(..., pattern="^(ios|android|web)$")
    app_version: str | None = Field(None, max_length=40)


def _out(d: dict) -> dict:
    return {"id": d["_id"], "platform": d["platform"], "app_version": d.get("app_version"),
            "registered_at": d["registered_at"], "last_seen": d["last_seen"]}


@router.post("")
async def register(body: DeviceIn, user: dict = Depends(current_user)):
    if not TOKEN_RX.match(body.token):
        raise HTTPException(422, "Not an Expo push token")
    t = now()
    await db.devices.update_one(
        {"token": body.token},
        {"$set": {"user_id": user["_id"], "platform": body.platform, "app_version": body.app_version, "last_seen": t},
         "$setOnInsert": {"_id": new_id("dev"), "registered_at": t}},
        upsert=True)
    # keep the newest few devices per user
    old = [d["_id"] async for d in db.devices.find({"user_id": user["_id"]}, {"_id": 1}).sort("last_seen", -1).skip(MAX_PER_USER)]
    if old:
        await db.devices.delete_many({"_id": {"$in": old}})
    d = await db.devices.find_one({"token": body.token})
    await audit.log(user, "device.registered", "device", d["_id"], meta={"platform": body.platform})
    return _out(d)


class TokenIn(BaseModel):
    token: str = Field(..., max_length=260)


class WebKeys(BaseModel):
    p256dh: str = Field(..., max_length=200)
    auth: str = Field(..., max_length=100)


class WebPushIn(BaseModel):
    endpoint: str = Field(..., max_length=1000, pattern="^https://")
    keys: WebKeys
    user_agent: str | None = Field(None, max_length=300)


# P24 (SEC-B-9): the server posts to every subscription, so only the browsers' own push services are accepted
PUSH_HOSTS = ("fcm.googleapis.com", "android.googleapis.com", "updates.push.services.mozilla.com",
              "push.services.mozilla.com", "web.push.apple.com")
PUSH_HOST_SUFFIXES = (".notify.windows.com", ".push.apple.com")  # P25 (SEC-B2-15): not every *.googleapis.com host


def push_endpoint_ok(endpoint: str) -> bool:
    from urllib.parse import urlparse
    u = urlparse(endpoint)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and not u.port and (host in PUSH_HOSTS or host.endswith(PUSH_HOST_SUFFIXES))


@router.post("/web-push")
async def web_push_subscribe(body: WebPushIn, user: dict = Depends(current_user)):
    """P18B: a browser or the installed web app subscribes. One row per endpoint; it follows the latest sign-in."""
    if not push_endpoint_ok(body.endpoint):
        raise HTTPException(400, "That is not a browser push service address")
    t = now()
    await db.web_push_subscriptions.update_one(
        {"endpoint": body.endpoint},
        {"$set": {"user_id": user["_id"], "keys": body.keys.model_dump(), "user_agent": body.user_agent, "last_seen": t},
         "$setOnInsert": {"_id": new_id("wps"), "created_at": t}},
        upsert=True)
    old = [d["_id"] async for d in db.web_push_subscriptions.find({"user_id": user["_id"]}, {"_id": 1}).sort("last_seen", -1).skip(MAX_PER_USER)]
    if old:
        await db.web_push_subscriptions.delete_many({"_id": {"$in": old}})
    await audit.log(user, "device.web_push_subscribed", "device", body.endpoint[-24:])
    return {"ok": True}


@router.delete("/web-push")
async def web_push_unsubscribe(body: dict, user: dict = Depends(current_user)):
    r = await db.web_push_subscriptions.delete_one({"endpoint": str(body.get("endpoint") or ""), "user_id": user["_id"]})
    return {"removed": r.deleted_count}


@router.post("/unregister")
async def unregister(body: TokenIn, user: dict = Depends(current_user)):
    r = await db.devices.delete_one({"token": body.token, "user_id": user["_id"]})
    return {"removed": r.deleted_count}


@router.get("/mine")
async def mine(user: dict = Depends(current_user)):
    return {"items": [_out(d) async for d in db.devices.find({"user_id": user["_id"]}).sort("last_seen", -1)]}


@router.delete("/{device_id}")
async def remove(device_id: str, user: dict = Depends(current_user)):
    """Stop alerts to one of my own phones. Someone else's device id answers 404, the same as a missing one."""
    r = await db.devices.delete_one({"_id": device_id, "user_id": user["_id"]})
    if not r.deleted_count:
        raise HTTPException(404, "That phone is already removed")
    await audit.log(user, "device.removed", "device", device_id)
    return {"ok": True}
