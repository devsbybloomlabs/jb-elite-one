"""Super admin API (PLT-03): JB Elite manages users, roles, rules and settings itself."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core import jobs
from app.core.db import db
from app.core.rbac import require

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/roles")
async def list_roles(user: dict = Depends(require("admin", "view"))):
    return {"items": [{**r, "id": r.pop("_id")} async for r in db.roles.find().sort("name")]}


@router.get("/audit")
async def list_audit(
    user: dict = Depends(require("admin", "view")),
    entity: str | None = None,
    entity_id: str | None = None,
    actor_id: str | None = None,
    actor_type: str | None = None,
    action: str | None = None,
    kind: str | None = "event",
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(100, le=1000),
    skip: int = 0,
):
    q: dict = {}
    for field, value in (("entity", entity), ("entity_id", entity_id), ("actor.id", actor_id),
                         ("actor.type", actor_type), ("kind", kind)):
        if value:
            q[field] = value
    if action:
        q["action"] = {"$regex": f"^{action}"}
    if since or until:
        q["at"] = {k: v for k, v in (("$gte", since), ("$lte", until)) if v}
    total = await db.audit_log.count_documents(q)
    items = [{**e, "id": e.pop("_id")} async for e in db.audit_log.find(q).sort("at", -1).skip(skip).limit(limit)]
    return {"items": items, "total": total}


@router.get("/jobs")
async def list_jobs(user: dict = Depends(require("admin", "view"))):
    out = []
    for name, job in jobs.JOBS.items():
        last = await db.job_runs.find_one({"job": name}, {"_id": 0}, sort=[("started_at", -1)])
        out.append({"name": name, "description": job["description"], "trigger": job["trigger"], "last_run": last})
    return {"items": out}


@router.post("/jobs/{name}/run")
async def run_job_now(name: str, user: dict = Depends(require("admin", "edit"))):
    if name not in jobs.JOBS:
        raise HTTPException(404, "Unknown job")
    return await jobs.run_job(name, triggered_by=user["_id"])
