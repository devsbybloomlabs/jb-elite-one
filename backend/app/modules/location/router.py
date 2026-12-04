"""/api/location: background location from the mobile app (MOB-06).

Field staff opt in once (`POST /location/consent`); the app then sends batches of points while they are at work. A point
is kept only when the person has consented, has a role in the `location_tracking` rule, and the point falls inside
work hours: clocked in today (HR attendance) or, without a clock-in, inside the shift from the `attendance_policy`
rule on a work day, plus a short grace after the shift. Everything else is dropped and counted, never stored.
Points live in `location_pings` for `retention_days` (TTL); the newest one also goes to `engineer_positions`, so the
service dispatch map keeps showing where engineers are.

A point is stored once per (user, time): a batch the phone sends again (lost answer, retry) adds nothing, and points
closer than half the rule's interval to one already stored (from any batch) are thinned. The phone also sends an
Idempotency-Key per batch."""

from bisect import bisect_left

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import BulkWriteError, OperationFailure
from pydantic import BaseModel, Field

from app import rules
from app.core import audit
from app.core.db import db
from app.core.ids import new_id, now
from app.modules.auth.deps import current_user
from app.modules.devices.rules import DEFAULT_LOCATION
from app.modules.hr.common import TZ, attendance_policy

router = APIRouter(prefix="/location", tags=["location"])
CONSENT_VERSION = "2026-12-05.2"  # bump when the consent text changes; older consents must be renewed
CONSENT_TEXT = ("JB Elite records your phone's location only while you are clocked in, to show dispatch where field "
                "staff are during work hours and to log visits and jobs. Nothing is recorded when you are clocked out, "
                "and points from outside your work hours are not kept. You can turn this off at any time in the app.")


async def _drop_duplicate_pings():
    """Older builds could store the same point twice; keep the first so the unique index can be built."""
    dupes = db.location_pings.aggregate([
        {"$group": {"_id": {"u": "$user_id", "at": "$at"}, "ids": {"$push": "$_id"}, "n": {"$sum": 1}}},
        {"$match": {"n": {"$gt": 1}}}], allowDiskUse=True)
    async for g in dupes:
        await db.location_pings.delete_many({"_id": {"$in": g["ids"][1:]}})


async def ensure_indexes():
    info = await db.location_pings.index_information()
    if "user_at_unique" not in info:
        if "user_id_1_at_-1" in info:  # the earlier non-unique index on the same keys
            await db.location_pings.drop_index("user_id_1_at_-1")
        try:
            await db.location_pings.create_index([("user_id", 1), ("at", -1)], unique=True, name="user_at_unique")
        except OperationFailure:
            await _drop_duplicate_pings()
            await db.location_pings.create_index([("user_id", 1), ("at", -1)], unique=True, name="user_at_unique")
    await db.location_consents.create_index("user_id", unique=True)


async def _cfg() -> dict:
    return {**DEFAULT_LOCATION, **(await rules.get("location_tracking", {}) or {})}


async def _retention_index(days: int):
    """TTL follows the rule; Mongo needs the index rebuilt when the number changes."""
    want = int(days) * 86400
    info = await db.location_pings.index_information()
    cur = info.get("at_1")
    if cur and cur.get("expireAfterSeconds") == want:
        return
    if cur:
        await db.location_pings.drop_index("at_1")
    await db.location_pings.create_index("at", expireAfterSeconds=want)


def _eligible(user: dict, cfg: dict) -> bool:
    return bool(set(user.get("role_ids") or []) & set(cfg.get("roles") or []))


class ConsentIn(BaseModel):
    granted: bool
    version: str = Field(CONSENT_VERSION, max_length=20)


@router.get("/consent")
async def get_consent(user: dict = Depends(current_user)):
    cfg = await _cfg()
    c = await db.location_consents.find_one({"user_id": user["_id"]})
    current = bool(c and c.get("granted") and c.get("version") == CONSENT_VERSION)
    return {"eligible": _eligible(user, cfg), "granted": current, "version": CONSENT_VERSION, "text": CONSENT_TEXT,
            "decided_at": c.get("at") if c else None, "min_interval_s": cfg["min_interval_s"], "max_batch": cfg["max_batch"]}


@router.post("/consent")
async def set_consent(body: ConsentIn, user: dict = Depends(current_user)):
    cfg = await _cfg()
    if body.granted and not _eligible(user, cfg):
        raise HTTPException(403, "Location sharing is only for field roles")
    if body.granted and body.version != CONSENT_VERSION:
        raise HTTPException(409, "The consent text changed; update the app and read it again")
    t = now()
    await db.location_consents.update_one({"user_id": user["_id"]}, {
        "$set": {"granted": body.granted, "version": body.version, "at": t},
        "$push": {"history": {"granted": body.granted, "version": body.version, "at": t}}}, upsert=True)
    await audit.log(user, "location.consent_granted" if body.granted else "location.consent_withdrawn", "user", user["_id"],
                    meta={"version": body.version})
    return await get_consent(user)


async def _work_window(user: dict, day_local) -> tuple[datetime, datetime] | None:
    """(start, end) in UTC for the user's working time on a local day, or None when they don't work that day."""
    cfg = await _cfg()
    grace = timedelta(minutes=int(cfg.get("after_hours_grace_min") or 0))
    emp = await db.employees.find_one({"user_id": user["_id"]}, {"_id": 1})
    if emp:
        att = await db.attendance.find_one({"employee_id": emp["_id"], "date": day_local.isoformat()})
        if att and att.get("status") == "leave":
            return None
        if att and att.get("time_in"):
            start = att["time_in"] if att["time_in"].tzinfo else att["time_in"].replace(tzinfo=timezone.utc)
            end = att.get("time_out")
            end = (end if end.tzinfo else end.replace(tzinfo=timezone.utc)) + grace if end else now() + timedelta(minutes=5)
            return start, end
    pol = await attendance_policy()
    if day_local.weekday() not in (pol.get("work_days") or [0, 1, 2, 3, 4]):
        return None
    hh, mm = (int(x) for x in str(pol.get("shift_start") or "08:30").split(":"))
    start = datetime(day_local.year, day_local.month, day_local.day, hh, mm, tzinfo=TZ)
    end = start + timedelta(hours=float(pol.get("hours_per_day") or 8) + 1) + grace  # +1 h lunch
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


class PointIn(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0, le=100_000)
    at: datetime


class PingsIn(BaseModel):
    points: list[PointIn] = Field(..., min_length=1, max_length=500)


@router.post("/pings")
async def pings(body: PingsIn, user: dict = Depends(current_user)):
    cfg = await _cfg()
    if not _eligible(user, cfg):
        raise HTTPException(403, "Location sharing is only for field roles")
    c = await db.location_consents.find_one({"user_id": user["_id"]})
    if not (c and c.get("granted") and c.get("version") == CONSENT_VERSION):
        raise HTTPException(403, "Location consent is needed first")
    if len(body.points) > int(cfg["max_batch"]):
        raise HTTPException(422, f"Send at most {cfg['max_batch']} points at a time")
    await _retention_index(cfg["retention_days"])
    t = now()
    floor = t - timedelta(days=int(cfg["retention_days"]))
    gap = int(cfg["min_interval_s"]) * 0.5
    pts = sorted(body.points, key=lambda x: x.at)
    aware = [p.at if p.at.tzinfo else p.at.replace(tzinfo=timezone.utc) for p in pts]
    # points already stored around this batch (earlier batches, or this one sent again)
    near = [d["at"] if d["at"].tzinfo else d["at"].replace(tzinfo=timezone.utc) async for d in db.location_pings.find(
        {"user_id": user["_id"], "at": {"$gte": aware[0] - timedelta(seconds=gap), "$lte": aware[-1] + timedelta(seconds=gap)}},
        {"at": 1}).sort("at", 1)]

    def crowded(at: datetime) -> bool:
        i = bisect_left(near, at)
        return any(0 <= j < len(near) and abs((near[j] - at).total_seconds()) < gap for j in (i - 1, i))

    windows: dict = {}
    keep, dropped = [], 0
    for p, at in zip(pts, aware):
        if at > t + timedelta(minutes=5) or at < floor or at < (c.get("at") or floor).replace(tzinfo=timezone.utc):
            dropped += 1
            continue
        day = at.astimezone(TZ).date()
        if day not in windows:
            windows[day] = await _work_window(user, day)
        w = windows[day]
        if not w or not (w[0] <= at <= w[1]):
            dropped += 1
            continue
        if crowded(at):
            dropped += 1  # a duplicate, or closer than the rule allows to a point already kept
            continue
        near.insert(bisect_left(near, at), at)
        keep.append({"_id": new_id("lpg"), "user_id": user["_id"], "lat": p.lat, "lng": p.lng,
                     "accuracy_m": p.accuracy_m, "at": at, "received_at": t})
    stored = keep
    if keep:
        try:
            await db.location_pings.insert_many(keep, ordered=False)
        except BulkWriteError as e:  # a parallel send of the same points won the race
            failed = {err["index"] for err in e.details.get("writeErrors", [])}
            stored = [k for i, k in enumerate(keep) if i not in failed]
            dropped += len(failed)
    if stored:
        newest = stored[-1]
        await db.engineer_positions.insert_one({
            "_id": new_id("epos"), "user_id": user["_id"], "name": user.get("name"),
            "company_id": (user.get("company_ids") or [None])[0], "lat": newest["lat"], "lng": newest["lng"],
            "accuracy_m": newest["accuracy_m"], "at": newest["at"], "source": "background"})
    return {"stored": len(stored), "dropped": dropped}


@router.get("/me")
async def my_points(user: dict = Depends(current_user), hours: int = 24):
    """What has been recorded about me (transparency for the consent screen)."""
    since = now() - timedelta(hours=max(1, min(hours, 24 * 31)))
    items = [{"lat": d["lat"], "lng": d["lng"], "accuracy_m": d.get("accuracy_m"), "at": d["at"]}
             async for d in db.location_pings.find({"user_id": user["_id"], "at": {"$gte": since}}).sort("at", -1).limit(500)]
    return {"items": items, "count": len(items)}
