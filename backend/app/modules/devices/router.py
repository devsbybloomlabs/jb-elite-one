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
