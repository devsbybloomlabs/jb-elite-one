"""/api/sync (P13a, SquadZip offline posting): send a whole offline queue in one request, and back the queue up.

`POST /sync/batch` takes items in capture order, each with a client-made `client_uuid`. Every item is processed once:
`outbox_receipts` remembers the answer per uuid, so a phone that resends after a dropped connection gets the same
result without a second post. Kinds: story (JSON, no files), comment, clock (JSON clock-in or out, roles that need
no photo). Files still go through their own endpoints with an Idempotency-Key.

`POST /sync/backup` stores an encrypted snapshot of the device's queue (SquadZip's "Cloud Backup for Offline Posts"),
so a lost phone does not lose unsent work; `GET /sync/backup` returns the newest one for the signed-in person."""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from starlette.datastructures import FormData

from app.core.auth import current_user
from app.core.db import db
from app.core.ids import new_id, now
from app.core.security import decrypt, encrypt

router = APIRouter(prefix="/sync", tags=["sync"])
KINDS = {"story", "comment", "clock"}
MAX_ITEMS = 100
MAX_BACKUP_BYTES = 512 * 1024


class Item(BaseModel):
    client_uuid: str = Field(..., min_length=8, max_length=80)
    kind: str
    data: dict = {}
    captured_at: datetime | None = None


class BatchIn(BaseModel):
    items: list[Item] = Field(..., max_length=MAX_ITEMS)


class _FakeRequest:
    """Lets the clock endpoint read a batch item as if it were its own JSON request."""

    def __init__(self, data: dict):
        self._data = data
        self.headers = {"content-type": "application/json"}

    async def json(self):
        return self._data

    async def form(self):
        return FormData()


async def _run(item: Item, user: dict) -> dict:
    from fastapi.encoders import jsonable_encoder
    if item.kind == "story":
        from app.modules.activity.router import create_story
        d = item.data
        res = await create_story(user=user, body=d.get("body"), template_key=d.get("template_key"),
                                 answers=json.dumps(d["answers"]) if isinstance(d.get("answers"), dict) else d.get("answers"),
                                 customer_code=d.get("customer_code"), mentions=json.dumps(d.get("mentions") or []),
                                 tags=json.dumps(d.get("tags") or []), skus=json.dumps(d.get("skus") or []),
                                 visibility=d.get("visibility") or "everyone", lat=d.get("lat"), lng=d.get("lng"),
                                 accuracy_m=d.get("accuracy_m"), via=d.get("via") or "web", photos=[])
        return {"server_id": res["id"]}
    if item.kind == "comment":
        from app.modules.activity.router import CommentIn, add_comment
        res = await add_comment(item.data.get("post_id", ""), CommentIn(**{k: v for k, v in item.data.items() if k != "post_id"}), user)
        return {"server_id": res["id"]}
    if item.kind == "clock":
        from app.modules.hr.me import my_clock
        data = {**item.data, **({"captured_at": item.captured_at.isoformat()} if item.captured_at else {})}
        res = await my_clock(_FakeRequest(jsonable_encoder(data)), user)
        return {"server_id": res["id"]}
    raise HTTPException(422, f"Unknown kind {item.kind}")


@router.post("/batch")
async def batch(body: BatchIn, user: dict = Depends(current_user)):
    """Process an offline queue in order. Each item answers sent (with server_id), duplicate (already sent) or failed
    (with the reason); one failure never stops the rest."""
    out = []
    for it in body.items:
        if it.kind not in KINDS:
            out.append({"client_uuid": it.client_uuid, "status": "failed", "error": f"Unknown kind {it.kind}"})
            continue
        prev = await db.outbox_receipts.find_one({"client_uuid": it.client_uuid})
        if prev:
            if prev.get("user_id") != user["_id"]:
                out.append({"client_uuid": it.client_uuid, "status": "failed", "error": "This item belongs to someone else"})
            else:
                out.append({"client_uuid": it.client_uuid, "status": "duplicate", "server_id": prev.get("server_id")})
            continue
        try:
            await db.outbox_receipts.insert_one({"_id": new_id("obr"), "client_uuid": it.client_uuid, "user_id": user["_id"],
                                                 "kind": it.kind, "status": "sending", "at": now()})
        except DuplicateKeyError:
            out.append({"client_uuid": it.client_uuid, "status": "duplicate"})
            continue
        try:
            res = await _run(it, user)
            await db.outbox_receipts.update_one({"client_uuid": it.client_uuid},
                                                {"$set": {"status": "sent", "server_id": res["server_id"]}})
            out.append({"client_uuid": it.client_uuid, "status": "sent", **res})
        except HTTPException as e:  # refused: free the uuid so a corrected retry can go through
            await db.outbox_receipts.delete_one({"client_uuid": it.client_uuid})
            out.append({"client_uuid": it.client_uuid, "status": "failed", "error": e.detail if isinstance(e.detail, str) else str(e.detail)})
    return {"items": out, "sent": sum(o["status"] == "sent" for o in out)}


class BackupIn(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=80)
    items: list[dict] = Field(..., max_length=500)


@router.post("/backup")
async def backup(body: BackupIn, user: dict = Depends(current_user)):
    raw = json.dumps(body.items, default=str)
    if len(raw) > MAX_BACKUP_BYTES:
        raise HTTPException(413, "The queue is too large to back up; send it first")
    await db.outbox_backups.update_one({"user_id": user["_id"], "device_id": body.device_id},
                                       {"$set": {"blob": encrypt(raw), "count": len(body.items), "at": now()}}, upsert=True)
    return {"ok": True, "count": len(body.items)}


@router.get("/backup")
async def get_backup(user: dict = Depends(current_user), device_id: str | None = None):
    q = {"user_id": user["_id"], **({"device_id": device_id} if device_id else {})}
    b = await db.outbox_backups.find_one(q, sort=[("at", -1)])
    if not b:
        return {"items": [], "at": None}
    return {"items": json.loads(decrypt(b["blob"])), "at": b["at"], "device_id": b["device_id"], "count": b["count"]}
