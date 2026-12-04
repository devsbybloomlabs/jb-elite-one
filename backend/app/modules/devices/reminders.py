"""Visit reminders to the rep's phone (MOB-04): a planned visit starting within `visit_reminder_minutes` sends one
notification (entity "visit", so the `mobile_push` rule pushes it). The reminded flag is set with a conditional update,
so two scheduler runs never remind twice."""

from datetime import timedelta

from app import rules
from app.core import jobs
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.modules.devices.rules import DEFAULT_PUSH
from app.modules.hr.common import TZ


async def visit_reminders() -> dict:
    cfg = {**DEFAULT_PUSH, **(await rules.get("mobile_push", {}) or {})}
    t = now()
    horizon = t + timedelta(minutes=int(cfg.get("visit_reminder_minutes") or 60))
    sent = 0
    async for v in db.visits.find({"status": "planned", "reminded_at": None, "planned_at": {"$gte": t, "$lte": horizon}}):
        claim = await db.visits.update_one({"_id": v["_id"], "reminded_at": None}, {"$set": {"reminded_at": t}})
        if claim.modified_count != 1 or not (v.get("rep") or {}).get("id"):
            continue
        at = v["planned_at"].astimezone(TZ).strftime("%H:%M")
        await notify(title=f"Visit at {at}: {v['customer_name']}", body=v.get("purpose") or "Check in when you arrive.",
                     user_ids=[v["rep"]["id"]], link=f"/field/visits/{v['_id']}", entity="visit", entity_id=v["_id"])
        sent += 1
    return {"reminded": sent}


jobs.register("visit_reminders", visit_reminders, description="Push reminders before planned field visits (MOB-04)",
              minute="*/5")
