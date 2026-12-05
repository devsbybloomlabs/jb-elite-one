"""In-process scheduled jobs (APScheduler) with a Mongo lock so only one instance runs each job.

Emergent has no separate worker process, so jobs live inside the API process.
"""

import logging
import os
import socket
from datetime import timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from pymongo.errors import DuplicateKeyError

from app.core import config
from app.core.db import db
from app.core.ids import new_id, now

log = logging.getLogger("jobs")
OWNER = f"{socket.gethostname()}:{os.getpid()}"
scheduler = AsyncIOScheduler(timezone=config.TIMEZONE)
JOBS: dict[str, dict] = {}


async def _acquire(name: str, ttl_seconds: int) -> str | None:
    """Take the job's lock if it is free or expired. Returns a token for _release, or None when held.
    The lock is not re-entrant: a manual "run now" during the scheduled run (same process) is skipped."""
    t = now()
    token = new_id("lock")
    try:
        await db.locks.find_one_and_update(
            {"_id": f"job:{name}", "until": {"$lt": t}},
            {"$set": {"owner": OWNER, "token": token, "until": t + timedelta(seconds=ttl_seconds)}},
            upsert=True,
        )
        return token
    except DuplicateKeyError:
        return None


async def _release(name: str, token: str):
    await db.locks.update_one({"_id": f"job:{name}", "token": token}, {"$set": {"until": now()}})


async def run_job(name: str, triggered_by: str = "schedule") -> dict:
    job = JOBS[name]
    token = await _acquire(name, job["ttl"])
    if not token:
        return {"status": "skipped", "reason": "another instance holds the lock"}
    run = {"_id": new_id("run"), "job": name, "started_at": now(), "triggered_by": triggered_by, "owner": OWNER}
    try:
        run["result"] = await job["func"]()
        run["status"] = "ok"
    except Exception as e:  # keep the scheduler alive; the failure is recorded
        log.exception("job %s failed", name)
        run["status"], run["error"] = "error", repr(e)
    finally:
        run["finished_at"] = now()
        await db.job_runs.insert_one(run)
        await _release(name, token)
    return {k: v for k, v in run.items() if k != "_id"}


def register(name: str, func, *, description: str, ttl: int = 600, **trigger):
    """trigger kwargs go to APScheduler's cron trigger, e.g. hour=18, minute=30."""
    JOBS[name] = {"func": func, "ttl": ttl, "description": description, "trigger": trigger}


def start():
    if not config.JOBS_ENABLED:
        return
    for name, job in JOBS.items():
        scheduler.add_job(run_job, "cron", args=[name], id=name, replace_existing=True, **job["trigger"])
    scheduler.start()


def stop():
    if scheduler.running:
        scheduler.shutdown(wait=False)
