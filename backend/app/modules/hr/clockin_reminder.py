"""Shift-start clock-in nudge (P18B). A job runs every few minutes; `clockin_reminder.minutes` after the attendance
policy's shift start plus grace, each active employee who has not clocked in gets one push, once a day. Rest days, days
off (leave, holiday rows) and approved leave are skipped. The day's claim is an insert keyed on person and date, so two
scheduler runs never send twice."""

from datetime import datetime, time, timedelta

from pymongo.errors import DuplicateKeyError

from app import rules
from app.core import jobs
from app.core.dates import local_now
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.modules.hr.common import attendance_policy
from app.modules.hr.rules import DEFAULT_CLOCKIN_REMINDER

WINDOW = timedelta(hours=4)  # never nudge long after the shift began (e.g. right after a restart in the afternoon)


async def clockin_reminders() -> dict:
    cfg = {**DEFAULT_CLOCKIN_REMINDER, **(await rules.get("clockin_reminder", {}) or {})}
    if not cfg.get("enabled"):
        return {"skipped": "off"}
    pol = await attendance_policy()
    t = local_now()
    if t.weekday() not in pol.get("work_days", [0, 1, 2, 3, 4]):
        return {"skipped": "rest day"}
    hh, mm = (int(x) for x in str(pol.get("shift_start", "08:30")).split(":"))
    due = datetime.combine(t.date(), time(hh, mm), tzinfo=t.tzinfo) + timedelta(
        minutes=int(pol.get("grace_minutes") or 0) + int(cfg.get("minutes") or 0))
    if not (due <= t < due + WINDOW):
        return {"skipped": "not yet" if t < due else "too late"}
    today = t.date().isoformat()
    sent = 0
    async for emp in db.employees.find({"status": "active", "user_id": {"$ne": None}}, {"user_id": 1, "name": 1}):
        att = await db.attendance.find_one({"employee_id": emp["_id"], "date": today}, {"time_in": 1, "status": 1})
        if att and (att.get("time_in") or att.get("status") in ("leave", "holiday", "rest_day")):
            continue
        if await db.leave_requests.find_one({"employee_id": emp["_id"], "status": "approved",
                                             "start": {"$lte": today}, "end": {"$gte": today}}, {"_id": 1}):
            continue
        try:
            await db.clockin_reminders.insert_one({"_id": f"{emp['user_id']}:{today}", "at": now()})
        except DuplicateKeyError:
            continue
        await notify(title="You haven't clocked in yet", body="Open JB Elite One and clock in when you are ready.",
                     user_ids=[emp["user_id"]], link="/home", entity="clockin_reminder", channels=["in_app", "push"])
        sent += 1
    return {"reminded": sent}


jobs.register("clockin_reminders", clockin_reminders, description="Push a clock-in reminder after shift start (P18B)",
              minute="*/5")
