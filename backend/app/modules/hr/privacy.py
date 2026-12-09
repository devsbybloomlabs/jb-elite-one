"""Data Privacy Act (RA 10173) for clock-ins (P13e). Clock-in photos and locations are personal data, so:

- a notice says what is collected, who sees it and how long it is kept; the person accepts it before their first clock-in
  with a photo or location (re-asked when the notice version changes)
- a daily job deletes clock-in photos older than the retention period and keeps only the stamp facts (time, accuracy)

Rule `privacy_notice` (PLACEHOLDER until JB Elite's DPO approves the wording and the retention period)."""

from datetime import timedelta

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import audit, jobs
from app.core.auth import current_user
from app.core.db import db
from app.core.files import bucket
from app.core.ids import now
from app.rules import get, seed

router = APIRouter(prefix="/me/privacy", tags=["hr"])

OLD_TEXT = ("When you clock in, JB Elite One saves a photo of you and your location with its accuracy. We use them only to "
            "confirm attendance for payroll. You, HR and your managers can see them; your colleagues see only that you "
            "are clocked in. Clock-in photos are deleted after 2 years. You can ask HR for a copy or a correction at any "
            "time (Data Privacy Act of 2012).")
FACE_SENTENCE = (" Your clock-in photo may be checked against your profile photo by an AI service to catch mix-ups; the "
                 "photos are sent only to that service, and a person at HR always decides on a doubtful match.")
DEFAULT_NOTICE = {
    "version": "2026-12-09",
    "retention_days": 730,
    "text": OLD_TEXT + FACE_SENTENCE,
}


async def seed_rules(db_):
    await seed(db_, "privacy_notice", DEFAULT_NOTICE, category="hr", label="Clock-in privacy notice",
               description="What clock-in collects, who sees it and how long photos are kept (RA 10173, P13e). Change the "
                           "version to ask everyone again.", placeholder=True)
    # P18C: the stored default notice gains the selfie-check sentence (a notice an admin edited is left alone)
    await db_.rules.update_one({"_id": "privacy_notice", "value.text": OLD_TEXT},
                               {"$set": {"value.text": DEFAULT_NOTICE["text"], "value.version": DEFAULT_NOTICE["version"]}})


async def notice() -> dict:
    return {**DEFAULT_NOTICE, **(await get("privacy_notice", {}) or {})}


async def accepted(user_id: str) -> bool:
    n = await notice()
    u = await db.users.find_one({"_id": user_id}, {"privacy": 1})
    return ((u or {}).get("privacy") or {}).get("version") == n["version"]


async def record(user: dict, version: str):
    await db.users.update_one({"_id": user["_id"]}, {"$set": {"privacy": {"version": version, "accepted_at": now()}}})
    await audit.log(user, "privacy.accepted", "user", user["_id"], meta={"version": version})


@router.get("")
async def get_notice(user: dict = Depends(current_user)):
    n = await notice()
    return {**n, "accepted": await accepted(user["_id"])}


class AcceptIn(BaseModel):
    version: str


@router.post("/accept")
async def accept(body: AcceptIn, user: dict = Depends(current_user)):
    n = await notice()
    if body.version != n["version"]:
        raise HTTPException(409, "The notice has changed. Read the new one and accept again.")
    await record(user, body.version)
    return {"accepted": True, "version": body.version}


async def retention_job() -> dict:
    n = await notice()
    cutoff = (now() - timedelta(days=int(n["retention_days"]))).date().isoformat()
    removed = 0
    async for a in db.attendance.find({"date": {"$lt": cutoff}, "$or": [{"clock_in_photo.id": {"$exists": True}},
                                                                          {"clock_out_photo.id": {"$exists": True}}]}):
        sets = {}
        for k in ("clock_in_photo", "clock_out_photo"):
            ref = a.get(k)
            if ref and ref.get("id"):
                try:
                    await bucket.delete(ObjectId(ref["id"]))
                except Exception:  # already gone
                    pass
                sets[k] = {"deleted": True, "deleted_at": now(), "taken_at": ref.get("uploaded_at")}
                removed += 1
        if sets:
            await db.attendance.update_one({"_id": a["_id"]}, {"$set": sets})
    return {"photos_deleted": removed, "cutoff": cutoff}


jobs.register("attendance_photo_retention", retention_job,
              description="Delete clock-in photos older than the privacy retention period (RA 10173, P13e)", hour=2, minute=15)
