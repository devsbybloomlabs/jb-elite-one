"""Task statuses, task creation and the Task Score Card (P11, Squadzip reference; KPI-06 task completion).

Tasks keep their original `open` / `done` statuses (KPI-06, routing and the inbox read them) and gain `in_progress`,
`on_hold` and `abandoned`. A task is "late" when it is still active after its due time; that is computed, not stored.
Times kept for the score card: `started_at` (first move to in progress), `hold_seconds` (total time on hold) and
`done_at`."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.core import audit, offline
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import can, require, scope_filter
from app.modules.activity import service as activity
from app.modules.common import actor, get_scoped, out

router = APIRouter(prefix="/comms/tasks", tags=["comms"])

ACTIVE = ["open", "in_progress", "on_hold"]
STATUSES = ACTIVE + ["done", "abandoned"]
LABELS = {"open": "Not started", "in_progress": "In progress", "on_hold": "On hold", "done": "Completed",
          "abandoned": "Abandoned", "late": "Late"}


class TaskIn(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    note: str | None = Field(None, max_length=4000)
    customer_code: str | None = None
    assignee_id: str | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    priority: str = Field("normal", pattern="^(low|normal|high)$")
    status: str = Field("open", pattern="^(open|in_progress)$")

    @field_validator("title", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


@router.post("")
async def create_task(body: TaskIn, user: dict = Depends(require("comms", "create"))):
    cust = None
    if body.customer_code:
        cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)}, {"code": 1, "name": 1, "company_id": 1})
        if not cust:
            raise HTTPException(404, "Customer not found")
    assignee = {"id": user["_id"], "name": user.get("name")}
    if body.assignee_id and body.assignee_id != user["_id"]:
        u = await db.users.find_one({"_id": body.assignee_id, "kind": {"$ne": "customer"}, "active": {"$ne": False}},
                                    {"name": 1, "company_ids": 1})
        if not u:
            raise HTTPException(404, "Assignee not found")
        mine_c, theirs = set(user.get("company_ids") or []), set(u.get("company_ids") or [])
        if "*" not in mine_c and "*" not in theirs and not mine_c & theirs:
            raise HTTPException(403, f"{u.get('name')} works in another company")
        assignee = {"id": u["_id"], "name": u.get("name")}
    if body.start_at and body.due_at and body.due_at < body.start_at:
        raise HTTPException(422, "The due date is before the start")
    t = now()
    company_id = (cust or {}).get("company_id") or next((c for c in user.get("company_ids") or [] if c != "*"), None)
    doc = {"_id": new_id("tsk"), "title": body.title.strip(), "note": body.note, "kind": "manual",
           "customer_code": (cust or {}).get("code"), "department": (user.get("department") or "").lower() or None,
           "assigned_to": assignee, "priority": body.priority, "status": body.status, "start_at": body.start_at,
           "due_at": body.due_at, "company_id": company_id, "created_by": actor(user), "created_at": t, "updated_at": t,
           "started_at": t if body.status == "in_progress" else None, "hold_seconds": 0}
    await db.tasks.insert_one(doc)
    await audit.log(user, "task.created", "task", doc["_id"], company_id=company_id)
    if assignee["id"] != user["_id"]:
        await activity.post("task_assigned", user=user, module="comms", company_id=company_id,
                            title=f"Assigned a task to {assignee['name']}: {doc['title']}", customer=cust,
                            mentions=[assignee], refs=[{"type": "task", "id": doc["_id"], "label": doc["title"], "link": "/comms/tasks"}],
                            key=f"task_assigned:{doc['_id']}")
    return out(doc)


class StatusIn(BaseModel):
    status: str = Field(..., pattern="^(open|in_progress|on_hold|done|abandoned)$")
    captured_at: datetime | None = None  # P20: when it was done, if it waited offline


class DoneIn(BaseModel):
    captured_at: datetime | None = None


def _aware_dt(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=now().tzinfo)


async def _late_done(task: dict, user: dict, occ, why: str) -> dict:
    """An offline "done" for a task that is already finished (or abandoned). Keep the first done, note this one on the
    task and for the owner, and answer 200 with `conflict`."""
    note = {"action": "done", "by": actor(user), "at": occ.at, "offline": occ.stamp("conflict"), "kept_at": now()}
    await db.tasks.update_one({"_id": task["_id"]}, {"$push": {"offline_notes": note}})
    await audit.log(user, "task.done_conflict", "task", task["_id"], company_id=task.get("company_id"), reason=why)
    await offline.review(occ, user, module="comms", entity="task", entity_id=task["_id"],
                         summary=f"{user.get('name')} ticked off \"{task['title']}\" offline, but {why}",
                         link="/comms/tasks", company_id=task.get("company_id"), conflict=why,
                         route_to_role=None)
    return {**out(await db.tasks.find_one({"_id": task["_id"]})), "conflict": why.capitalize() + ". The first one was kept.",
            "offline": note["offline"]}


async def complete(task: dict, user: dict, occ) -> dict:
    """Mark a task done at `occ.at`. Shared by `/status` (done) and `/{tid}/done`. An offline write for a task that is
    already done keeps whichever was first and notes the other (200 with `conflict`); online keeps the plain 409."""
    tid, t = task["_id"], occ.at
    if task["status"] in ("done", "abandoned"):
        if not occ.offline:
            raise HTTPException(409, f"Task is already {LABELS[task['status']].lower()}")
        prev = task.get("done_at")
        if task["status"] == "done" and prev and occ.at < _aware_dt(prev):  # the offline one happened first
            await db.tasks.update_one({"_id": tid, "status": "done"}, {"$set": {"done_at": t, "done_by": actor(user),
                                      "offline": occ.stamp(), "received_at": occ.received_at},
                                      "$push": {"offline_notes": {"action": "done", "by": task.get("done_by"), "at": prev,
                                                                  "note": "a later done, replaced by an earlier offline one"}}})
            return {**out(await db.tasks.find_one({"_id": tid})), "conflict": "Someone else had already finished this task, "
                    "but your tick happened first, so your time was kept."}
        return await _late_done(task, user, occ, f"it was already {LABELS[task['status']].lower()}")
    sets = {"status": "done", "done_at": t, "done_by": actor(user), "updated_at": occ.received_at,
            "started_at": task.get("started_at") or t, **occ.sets(), **({"received_at": occ.received_at} if occ.stamp() else {})}
    res = await db.tasks.update_one({"_id": tid, "status": {"$in": ACTIVE}}, {"$set": sets})
    if not res.modified_count:
        fresh = await db.tasks.find_one({"_id": tid}) or task
        if occ.offline:
            return await _late_done(fresh, user, occ, "it had just been finished by someone else")
        raise HTTPException(409, "Task is already done")
    await audit.log(user, "task.done", "task", tid, company_id=task.get("company_id"))
    cust = await db.customers.find_one({"code": task["customer_code"]}, {"code": 1, "name": 1}) if task.get("customer_code") else None
    await activity.post("task", user=user, module="comms", company_id=task.get("company_id"),
                        title=f"Completed: {task['title']}", customer=cust, at=t, offline=occ.stamp(),
                        refs=[{"type": "task", "id": tid, "label": task["title"], "link": "/comms/tasks"}],
                        key=f"task_done:{tid}")
    await offline.review(occ, user, module="comms", entity="task", entity_id=tid,
                         summary=f"{user.get('name')} ticked off \"{task['title']}\" offline", link="/comms/tasks",
                         company_id=task.get("company_id"))
    return out(await db.tasks.find_one({"_id": tid}))


@router.post("/{tid}/status")
async def set_status(tid: str, body: StatusIn, user: dict = Depends(require("comms", "edit"))):
    task = await get_scoped("tasks", tid, user, "Task")
    if user["_id"] not in ((task.get("assigned_to") or {}).get("id"), (task.get("created_by") or {}).get("id")) \
            and not await can(user, "comms", "approve"):
        raise HTTPException(403, "Only the person the task is assigned to, its creator or a manager can change it")
    occ = await offline.when(body.captured_at, f"task_{body.status}")
    if body.status == "done":
        return await complete(task, user, occ)
    if task["status"] in ("done", "abandoned"):
        raise HTTPException(409, f"Task is already {LABELS[task['status']].lower()}")
    if body.status == task["status"]:
        return out(task)
    t = occ.at
    sets: dict = {"status": body.status, "updated_at": occ.received_at, **occ.sets()}
    inc = {}
    if task["status"] == "on_hold" and task.get("hold_since"):
        held = t - (task["hold_since"] if task["hold_since"].tzinfo else task["hold_since"].replace(tzinfo=t.tzinfo))
        inc["hold_seconds"] = int(held.total_seconds())
        sets["hold_since"] = None
    if body.status == "on_hold":
        sets["hold_since"] = t
    if body.status == "in_progress" and not task.get("started_at"):
        sets["started_at"] = t
    if body.status == "abandoned":
        sets.update(abandoned_at=t, abandoned_by=actor(user))
    res = await db.tasks.update_one({"_id": tid, "status": task["status"]}, {"$set": sets, **({"$inc": inc} if inc else {})})
    if not res.modified_count:
        raise HTTPException(409, "The task changed meanwhile; reload it")
    await audit.log(user, f"task.{body.status}", "task", tid, company_id=task.get("company_id"))
    await offline.review(occ, user, module="comms", entity="task", entity_id=tid,
                         summary=f"{user.get('name')} changed \"{task['title']}\" to {LABELS[body.status].lower()} offline",
                         link="/comms/tasks", company_id=task.get("company_id"))
    return out(await db.tasks.find_one({"_id": tid}))


def _hours(seconds: float | None) -> float | None:
    return round(seconds / 3600, 1) if seconds is not None else None


def _aware(d: datetime | None, ref: datetime) -> datetime | None:
    if d is None:
        return None
    return d if d.tzinfo else d.replace(tzinfo=ref.tzinfo)


@router.get("/scorecard")
async def scorecard(user: dict = Depends(require("comms")), mine: bool = True, days: int = Query(30, ge=1, le=366),
                    assignee: str | None = None):
    """Task Score Card: tasks created in the window, by status (late computed), completion rate and average times."""
    t = now()
    f = {**scope_filter(user), "created_at": {"$gte": t - timedelta(days=days)}}
    if assignee:
        f["assigned_to.id"] = assignee
    elif mine:
        f["assigned_to.id"] = user["_id"]
    counts = {k: 0 for k in ["open", "in_progress", "on_hold", "done", "abandoned", "late"]}
    resp, resol, complete, hold = [], [], [], []
    total = 0
    async for d in db.tasks.find(f, {"status": 1, "due_at": 1, "created_at": 1, "started_at": 1, "done_at": 1,
                                     "hold_seconds": 1}):
        total += 1
        st = d.get("status") if d.get("status") in counts else "open"
        due = _aware(d.get("due_at"), t)
        if st in ACTIVE and due and due < t:
            counts["late"] += 1
        else:
            counts[st] += 1
        created, started, done = (_aware(d.get(k), t) for k in ("created_at", "started_at", "done_at"))
        if started and created:
            resp.append((started - created).total_seconds())
        if done and created:
            complete.append((done - created).total_seconds())
            if started:
                resol.append((done - started).total_seconds())
        if d.get("hold_seconds"):
            hold.append(d["hold_seconds"])
    avg = (lambda xs: sum(xs) / len(xs) if xs else None)
    pct = (lambda n: round(100 * n / total, 1) if total else None)
    return {"days": days, "total": total, "counts": counts, "labels": LABELS,
            "completion_rate": pct(counts["done"]), "on_hold_rate": pct(counts["on_hold"]),
            "abandoned_rate": pct(counts["abandoned"]), "late_rate": pct(counts["late"]),
            "avg_complete_hours": _hours(avg(complete)), "avg_response_hours": _hours(avg(resp)),
            "avg_resolution_hours": _hours(avg(resol)), "avg_hold_hours": _hours(avg(hold))}
