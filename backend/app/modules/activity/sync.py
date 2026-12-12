"""/api/sync (P13a, SquadZip offline posting): send a whole offline queue in one request, and back the queue up.

`POST /sync/batch` takes items in capture order, each with a client-made `client_uuid`. Every item is processed once:
`outbox_receipts` remembers the answer per uuid, so a phone that resends after a dropped connection gets the same
result without a second post. Kinds: story (JSON, no files), comment, clock (JSON clock-in or out, roles that need
no photo). P20 adds reaction, task_done, visit_check_in, visit_check_out and wo_check_in. Every item carries
`captured_at` (the device time it happened); the server keeps it as the record's time (core/offline.py). A write that
no longer fits is kept flagged and answered `sent` with a `conflict` text, never refused. Check-ins in a batch have no
photo (kept, flagged `no_photo`). Files still go through their own endpoints with an Idempotency-Key.

`POST /sync/backup` stores an encrypted snapshot of the device's queue (SquadZip's "Cloud Backup for Offline Posts"),
so a lost phone does not lose unsent work; `GET /sync/backup` returns the newest one for the signed-in person."""

import json
from datetime import datetime

from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from starlette.datastructures import FormData

from app.core.auth import current_user
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import can
from app.core.security import decrypt, encrypt

router = APIRouter(prefix="/sync", tags=["sync"])
KINDS = {"story", "comment", "clock", "reaction", "task_done", "visit_check_in", "visit_check_out", "wo_check_in"}
NEEDS = {"task_done": "comms", "visit_check_in": "field", "visit_check_out": "field", "wo_check_in": "service"}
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

    def __init__(self, data: dict, state=None):
        self._data = data
        self.headers = {"content-type": "application/json"}  # no X-Step-Up: a queued clock carries `step_up` in its data
        self.state = state or SimpleNamespace()  # the batch's own request state (its session id, for P22)

    async def json(self):
        return self._data

    async def form(self):
        return FormData()


async def _run(item: Item, user: dict, state=None) -> dict:
    from fastapi.encoders import jsonable_encoder
    cap = item.captured_at.isoformat() if item.captured_at else None
    d = item.data
    if item.kind in NEEDS and not await can(user, NEEDS[item.kind], "edit"):  # direct calls skip the route's require()
        raise HTTPException(403, "You do not have access to do this")
    if item.kind == "story":
        from app.modules.activity.router import create_story
        res = await create_story(user=user, body=d.get("body"), template_key=d.get("template_key"),
                                 answers=json.dumps(d["answers"]) if isinstance(d.get("answers"), dict) else d.get("answers"),
                                 customer_code=d.get("customer_code"), mentions=json.dumps(d.get("mentions") or []),
                                 tags=json.dumps(d.get("tags") or []), skus=json.dumps(d.get("skus") or []),
                                 events=json.dumps(d.get("events") or []),
                                 visibility=d.get("visibility") or "everyone", lat=d.get("lat"), lng=d.get("lng"),
                                 accuracy_m=d.get("accuracy_m"), via=d.get("via") or "web", captured_at=cap or d.get("captured_at"),
                                 photos=[])
        return _result(res["id"], res)
    if item.kind == "comment":
        from app.modules.activity.router import CommentIn, add_comment
        data = {k: v for k, v in d.items() if k != "post_id"}
        res = await add_comment(d.get("post_id", ""), CommentIn(**{**data, **({"captured_at": cap} if cap else {})}), user)
        return _result(res["id"], res)
    if item.kind == "reaction":
        from app.modules.activity.router import ReactionIn, react
        res = await react(d.get("post_id", ""), ReactionIn(type=d.get("type") or "like", on=d.get("on"), captured_at=cap), user)
        return _result(d.get("post_id"), res)
    if item.kind == "clock":
        from app.modules.hr.me import my_clock
        data = {**d, **({"captured_at": cap} if cap else {})}
        res = await my_clock(_FakeRequest(jsonable_encoder(data), state), user)
        return _result(res.get("id"), res)
    from app.core import offline
    occ = await offline.when(cap, item.kind)
    if item.kind == "task_done":
        from app.modules.comms import tasks as task_ops
        from app.modules.common import get_scoped
        task = await get_scoped("tasks", d.get("task_id", ""), user, "Task")
        if user["_id"] not in ((task.get("assigned_to") or {}).get("id"), (task.get("created_by") or {}).get("id")) \
                and not await can(user, "comms", "approve"):
            raise HTTPException(403, "Only the person the task is assigned to, its creator or a manager can change it")
        res = await task_ops.complete(task, user, occ)
        return _result(d.get("task_id"), res)
    if item.kind in ("visit_check_in", "visit_check_out"):
        from app.modules.field import visits
        v = await visits._visit(d.get("visit_id", ""), user)
        visits._own(v, user)
        if item.kind == "visit_check_out":
            res = await visits.do_check_out(v, user, occ)
        else:
            try:
                lat, lng = float(d["lat"]), float(d["lng"])
            except (KeyError, TypeError, ValueError):
                raise HTTPException(422, "A check-in needs lat and lng")
            res = await visits.do_check_in(v, user, None, lat, lng, d.get("accuracy_m"), occ)
        return _result(d.get("visit_id"), res)
    if item.kind == "wo_check_in":
        from app.modules.service import workorders
        wo = await workorders.get_wo(d.get("work_order_id", ""), user)
        if wo["engineer"]["id"] != user["_id"]:
            raise HTTPException(403, f"Only {wo['engineer']['name']} can check in on this job")
        try:
            lat, lng = float(d["lat"]), float(d["lng"])
        except (KeyError, TypeError, ValueError):
            raise HTTPException(422, "A check-in needs lat and lng")
        res = await workorders.do_check_in(wo, user, None, lat, lng, d.get("accuracy_m"), occ)
        return _result(d.get("work_order_id"), res)
    raise HTTPException(422, f"Unknown kind {item.kind}")


def _say(detail) -> str:
    """A refusal in words for the phone's outbox (never a raw validation report)."""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, dict) and isinstance(detail.get("message"), str):
        return detail["message"]
    if isinstance(detail, list):
        fields = sorted({str(x.get("loc", [""])[-1]).replace("_", " ") for x in detail if isinstance(x, dict) and x.get("loc")})
        if fields:
            return f"Some details were missing or not valid: {', '.join(fields)}."
    return "It could not be sent as it was. Check it and try again."


def _result(server_id, res: dict) -> dict:
    """What the batch answers per item: the new record's id plus, when it applies, `conflict` (plain reason, the write
    was kept but did not fit) and `offline` ({captured_at, received_at, age_s, flags})."""
    return {"server_id": server_id, **{k: res[k] for k in ("conflict", "offline", "review") if res.get(k)}}


@router.post("/batch")
async def batch(body: BatchIn, request: Request, user: dict = Depends(current_user)):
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
                out.append({"client_uuid": it.client_uuid, "status": "duplicate", "server_id": prev.get("server_id"),
                            **{k: prev[k] for k in ("conflict", "offline", "review") if prev.get(k)}})
            continue
        try:
            await db.outbox_receipts.insert_one({"_id": new_id("obr"), "client_uuid": it.client_uuid, "user_id": user["_id"],
                                                 "kind": it.kind, "status": "sending", "at": now()})
        except DuplicateKeyError:
            out.append({"client_uuid": it.client_uuid, "status": "duplicate"})
            continue
        try:
            res = await _run(it, user, request.state)
            await db.outbox_receipts.update_one({"client_uuid": it.client_uuid},
                                                {"$set": {"status": "sent", **{k: v for k, v in res.items() if v is not None}}})
            out.append({"client_uuid": it.client_uuid, "status": "sent", **res})
        except HTTPException as e:  # refused: free the uuid so a corrected retry can go through
            await db.outbox_receipts.delete_one({"client_uuid": it.client_uuid})
            out.append({"client_uuid": it.client_uuid, "status": "failed", "error": _say(e.detail)})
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
