"""Super admin API (PLT-03): JB Elite manages users, roles, rules and settings itself."""

import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from typing import Any

from pydantic import BaseModel, Field

from app import rules
from app.core import jobs
from app.core.db import db
from app.core.rbac import clear_flag_cache, require
from app.modules.common import out

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/roles")
async def list_roles(user: dict = Depends(require("admin", "view"))):
    return {"items": [out(r) async for r in db.roles.find().sort("name")]}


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
        q["action"] = {"$regex": f"^{re.escape(action)}"}
    else:
        q["action"] = {"$ne": "auth.demo_login"}  # one-click demo sign-ins bury real changes; ask for them by name
    if since or until:
        q["at"] = {k: v for k, v in (("$gte", since), ("$lte", until)) if v}
    total = await db.audit_log.count_documents(q)
    items = [out(e) async for e in db.audit_log.find(q).sort("at", -1).skip(skip).limit(limit)]
    return {"items": items, "total": total}


@router.get("/jobs")
async def list_jobs(user: dict = Depends(require("admin", "view"))):
    rows = []
    for name, job in jobs.JOBS.items():
        last = await db.job_runs.find_one({"job": name}, {"_id": 0}, sort=[("started_at", -1)])
        rows.append({"name": name, "description": job["description"], "trigger": job["trigger"], "last_run": last})
    return {"items": rows}


@router.post("/jobs/{name}/run")
async def run_job_now(name: str, user: dict = Depends(require("admin", "edit"))):
    if name not in jobs.JOBS:
        raise HTTPException(404, "Unknown job")
    return await jobs.run_job(name, triggered_by=user["_id"])


@router.get("/rules")
async def list_rules(user: dict = Depends(require("admin", "view")), category: str | None = None):
    q = {"category": category} if category else {}
    return {"items": [out(r) async for r in db.rules.find(q).sort([("category", 1), ("_id", 1)])]}


@router.get("/rules/{key}")
async def get_rule(key: str, user: dict = Depends(require("admin", "view"))):
    r = await db.rules.find_one({"_id": key})
    if not r:
        raise HTTPException(404, "Unknown rule")
    history = [h async for h in db.rules_history.find({"key": key}, {"_id": 0}).sort("replaced_at", -1).limit(20)]
    return {**out(r), "history": history}


class RuleIn(BaseModel):
    value: Any
    # PLT-03 / PLT-07: every rule change says why; the reason goes in the audit trail, so it is required (blank is refused)
    reason: str = Field(min_length=1, max_length=500)
    placeholder: bool | None = None


# P25 (SEC-B2-3): rules that decide who signs off, how people prove who they are, what the AI may do and what customers
# see. Only a super admin changes these.
SUPER_ONLY_RULES = {"authority_matrix", "automation_matrix", "department_heads", "feature_flags", "ai_routing", "ai_redaction",
                    "ai_confidence_threshold", "clock_reauth", "attendance_capture", "privacy_notice", "clockin_face_check",
                    "portal_access", "portal_visibility", "website_inquiry", "finance_lock_date", "appearance_backgrounds",
                    "location_tracking", "support_matrix", "teams_notifications"}


@router.put("/rules/{key}")
async def put_rule(key: str, body: RuleIn, user: dict = Depends(require("admin", "edit"))):
    if key in SUPER_ONLY_RULES and "super_admin" not in (user.get("role_ids") or []):
        raise HTTPException(403, "Only a super admin can change this rule")
    if not body.reason.strip():
        raise HTTPException(422, "Say why you are changing this rule")
    try:
        r = await rules.put(key, body.value, user, reason=body.reason.strip(), placeholder=body.placeholder)
    except KeyError:
        raise HTTPException(404, "Unknown rule")
    except ValueError as e:
        raise HTTPException(400, str(e))
    if key == "feature_flags":
        clear_flag_cache()  # a module switched on or off takes effect at once (PLT-03)
    return out(r)
