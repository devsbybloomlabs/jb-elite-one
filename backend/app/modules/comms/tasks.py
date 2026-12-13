"""Task statuses, task creation and the Task Score Card (P11, Squadzip reference; KPI-06 task completion).

Tasks keep their original `open` / `done` statuses (KPI-06, routing and the inbox read them) and gain `in_progress`,
`on_hold` and `abandoned`. A task is "late" when it is still active after its due time; that is computed, not stored.
Times kept for the score card: `started_at` (first move to in progress), `hold_seconds` (total time on hold) and
`done_at`."""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from app.core import audit, files, offline
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import can, require, scope_filter
from app.modules.activity import service as activity
from app.modules.common import actor, get_scoped, out

router = APIRouter(prefix="/comms/tasks", tags=["comms"])

ACTIVE = ["open", "in_progress", "on_hold"]
MAX_FILES = 6           # P23: photos and documents on one task
MAX_REQUIREMENTS = 15   # P23: the task's checklist (SOP: "view its details and requirements")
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
    captured_at: datetime | None = None  # P20: when it was written, if it waited offline (the outbox stamps it)
    requirements: list[str] = Field([], max_length=MAX_REQUIREMENTS)  # P23: lines to tick before it can be done
    needs_photo: bool = False  # P23: done only with a photo attached

    @field_validator("title", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("requirements", mode="before")
    @classmethod
    def _reqs(cls, v):
        return _clean_reqs(v)


def _clean_reqs(v):
    if not isinstance(v, list):
        return v
    lines = [str(x).strip()[:200] for x in v if str(x or "").strip()]
    return list(dict.fromkeys(lines))


def _req_rows(lines: list[str], old: list[dict] | None = None) -> list[dict]:
    """Checklist rows; a line that was already there keeps its tick."""
    prev = {r["text"]: r for r in old or []}
    return [prev.get(t) or {"id": new_id("req"), "text": t, "done": False, "done_at": None, "done_by": None} for t in lines]


def missing_for_done(task: dict) -> list[str]:
    """What a task still needs before it can be completed (P23: requirements ticked, a photo when asked)."""
    left = [r["text"] for r in task.get("requirements") or [] if not r.get("done")]
    miss = [f"tick {len(left)} requirement{'s' if len(left) != 1 else ''} ({'; '.join(left[:3])}{'...' if len(left) > 3 else ''})"] if left else []
    if task.get("needs_photo") and not any((f.get("content_type") or "").startswith("image/") for f in task.get("files") or []):
        miss.append("attach a photo")
    return miss


def _history(user: dict, at, status: str | None, remarks: str | None) -> dict:
    return {"at": at, "by": actor(user), "status": status, "remarks": (remarks or "").strip() or None}


async def _assignee(assignee_id: str | None, user: dict) -> dict:
    """The person a task goes to: the signed-in user unless another active colleague of the same company is named."""
    if not assignee_id or assignee_id == user["_id"]:
        return {"id": user["_id"], "name": user.get("name")}
    u = await db.users.find_one({"_id": assignee_id, "kind": {"$ne": "customer"}, "active": {"$ne": False}},
                                {"name": 1, "company_ids": 1, "role_ids": 1})
    if not u:
        raise HTTPException(404, "Assignee not found")
    from app.core.rbac import can
    if not await can(u, "comms", "edit"):  # P25 (FLOW2-9): they could never open or finish it
        raise HTTPException(422, f"{u.get('name')} can't open tasks. Pick someone who works in The Desk.")
    mine_c, theirs = set(user.get("company_ids") or []), set(u.get("company_ids") or [])
    if "*" not in mine_c and "*" not in theirs and not mine_c & theirs:
        raise HTTPException(403, f"{u.get('name')} works in another company")
    return {"id": u["_id"], "name": u.get("name")}


@router.post("")
async def create_task(body: TaskIn, user: dict = Depends(require("comms", "create"))):
    cust = None
    if body.customer_code:
        cust = await db.customers.find_one({"code": body.customer_code, **scope_filter(user)}, {"code": 1, "name": 1, "company_id": 1})
        if not cust:
            raise HTTPException(404, "Customer not found")
    assignee = await _assignee(body.assignee_id, user)
    if body.start_at and body.due_at and body.due_at < body.start_at:
        raise HTTPException(422, "The due date is before the start")
    occ = await offline.when(body.captured_at, "task_create")  # a task written offline keeps the time it was written
    t = occ.at
    company_id = (cust or {}).get("company_id") or next((c for c in user.get("company_ids") or [] if c != "*"), None)
    doc = {"_id": new_id("tsk"), "title": body.title.strip(), "note": body.note, "kind": "manual",
           "customer_code": (cust or {}).get("code"), "department": (user.get("department") or "").lower() or None,
           "assigned_to": assignee, "priority": body.priority, "status": body.status, "start_at": body.start_at,
           "due_at": body.due_at, "company_id": company_id, "created_by": actor(user), "created_at": t, "updated_at": occ.received_at,
           "started_at": t if body.status == "in_progress" else None, "hold_seconds": 0, **occ.sets(),
           "requirements": _req_rows(body.requirements), "needs_photo": body.needs_photo, "files": [], "history": []}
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
    remarks: str | None = Field(None, max_length=2000)  # P23 SOP: "enter remarks or notes when necessary"


class DoneIn(BaseModel):
    captured_at: datetime | None = None
    remarks: str | None = Field(None, max_length=2000)


def _aware_dt(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=now().tzinfo)


def _not_before_created(task: dict, t: datetime) -> datetime:
    """A status time never precedes the task's creation. An offline tick can carry a device time earlier than the
    moment the server recorded the task (it was queued, or the phone clock was behind); the score card would then show
    a negative duration, so the creation time is kept instead (the device time stays in `offline.captured_at`)."""
    created = task.get("created_at")
    return max(t, _aware_dt(created)) if created else t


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


async def complete(task: dict, user: dict, occ, remarks: str | None = None) -> dict:
    """Mark a task done at `occ.at`. Shared by `/status` (done) and `/{tid}/done`. An offline write for a task that is
    already done keeps whichever was first and notes the other (200 with `conflict`); online keeps the plain 409."""
    tid, t = task["_id"], _not_before_created(task, occ.at)
    if task["status"] in ("done", "abandoned"):
        if not occ.offline:
            raise HTTPException(409, f"Task is already {LABELS[task['status']].lower()}")
        prev = task.get("done_at")
        if task["status"] == "done" and prev and t < _aware_dt(prev):  # the offline one happened first
            await db.tasks.update_one({"_id": tid, "status": "done"}, {"$set": {"done_at": t, "done_by": actor(user),
                                      "offline": occ.stamp(), "received_at": occ.received_at},
                                      "$push": {"offline_notes": {"action": "done", "by": task.get("done_by"), "at": prev,
                                                                  "note": "a later done, replaced by an earlier offline one"}}})
            return {**out(await db.tasks.find_one({"_id": tid})), "conflict": "Someone else had already finished this task, "
                    "but your tick happened first, so your time was kept."}
        return await _late_done(task, user, occ, f"it was already {LABELS[task['status']].lower()}")
    miss = missing_for_done(task)
    if miss:  # P23: the SOP marks a task completed "once all requirements are fulfilled"
        raise HTTPException(422, f"Before completing this task, {' and '.join(miss)}.")
    sets = {"status": "done", "done_at": t, "done_by": actor(user), "updated_at": occ.received_at,
            "started_at": task.get("started_at") or t, **occ.sets(), **({"received_at": occ.received_at} if occ.stamp() else {})}
    res = await db.tasks.update_one({"_id": tid, "status": {"$in": ACTIVE}},
                                    {"$set": sets, "$push": {"history": _history(user, t, "done", remarks)}})
    if not res.modified_count:
        fresh = await db.tasks.find_one({"_id": tid}) or task
        if occ.offline:
            return await _late_done(fresh, user, occ, "it had just been finished by someone else")
        raise HTTPException(409, "Task is already done")
    await audit.log(user, "task.done", "task", tid, company_id=task.get("company_id"))
    cust = await db.customers.find_one({"code": task["customer_code"]}, {"code": 1, "name": 1}) if task.get("customer_code") else None
    # P23: the completed post carries the remarks and the task's photos, so the feed shows the proof
    photos = [f for f in task.get("files") or [] if (f.get("content_type") or "").startswith("image/")][:6]
    await activity.post("task", user=user, module="comms", company_id=task.get("company_id"),
                        title=f"Completed: {task['title']}", customer=cust, at=t, offline=occ.stamp(),
                        body=(remarks or "").strip() or None, attachments=photos,
                        refs=[{"type": "task", "id": tid, "label": task["title"], "link": "/comms/tasks"}],
                        key=f"task_done:{tid}")
    await offline.review(occ, user, module="comms", entity="task", entity_id=tid,
                         summary=f"{user.get('name')} ticked off \"{task['title']}\" offline", link="/comms/tasks",
                         company_id=task.get("company_id"))
    return out(await db.tasks.find_one({"_id": tid}))


@router.post("/{tid}/status")
async def set_status(tid: str, body: StatusIn, user: dict = Depends(require("comms", "edit"))):
    task = await get_scoped("tasks", tid, user, "Task")
    await _may_change(task, user)
    occ = await offline.when(body.captured_at, f"task_{body.status}")
    if body.status == "done":
        return await complete(task, user, occ, body.remarks)
    if task["status"] in ("done", "abandoned"):
        raise HTTPException(409, f"Task is already {LABELS[task['status']].lower()}")
    if body.status == task["status"]:
        return out(task)
    t = _not_before_created(task, occ.at)
    sets: dict = {"status": body.status, "updated_at": occ.received_at, **occ.sets()}
    inc = {}
    if task["status"] == "on_hold" and task.get("hold_since"):
        held = t - (task["hold_since"] if task["hold_since"].tzinfo else task["hold_since"].replace(tzinfo=t.tzinfo))
        inc["hold_seconds"] = max(0, int(held.total_seconds()))
        sets["hold_since"] = None
    if body.status == "on_hold":
        sets["hold_since"] = t
    if body.status == "in_progress" and not task.get("started_at"):
        sets["started_at"] = t
    if body.status == "abandoned":
        sets.update(abandoned_at=t, abandoned_by=actor(user))
    res = await db.tasks.update_one({"_id": tid, "status": task["status"]},
                                    {"$set": sets, "$push": {"history": _history(user, t, body.status, body.remarks)},
                                     **({"$inc": inc} if inc else {})})
    if not res.modified_count:
        raise HTTPException(409, "The task changed meanwhile; reload it")
    await audit.log(user, f"task.{body.status}", "task", tid, company_id=task.get("company_id"))
    await offline.review(occ, user, module="comms", entity="task", entity_id=tid,
                         summary=f"{user.get('name')} changed \"{task['title']}\" to {LABELS[body.status].lower()} offline",
                         link="/comms/tasks", company_id=task.get("company_id"))
    return out(await db.tasks.find_one({"_id": tid}))


class ReopenIn(BaseModel):
    remarks: str | None = Field(None, max_length=500)


@router.post("/{tid}/reopen")
async def reopen(tid: str, body: ReopenIn | None = None, user: dict = Depends(require("comms", "edit"))):
    """P28 (FLOW4-19): a task ticked off or abandoned by mistake goes back to Not started, with a history line. The "Completed"
    story it posted stays on the feed (it happened); finishing it again posts a new one."""
    task = await get_scoped("tasks", tid, user, "Task")
    await _may_change(task, user)
    if task["status"] not in ("done", "abandoned"):
        raise HTTPException(409, f"Only a done or abandoned task can be reopened (this one is {LABELS.get(task['status'], task['status']).lower()})")
    t = now()
    res = await db.tasks.update_one({"_id": tid, "status": task["status"]}, {
        "$set": {"status": "open", "updated_at": t},
        "$unset": {"done_at": "", "done_by": "", "abandoned_at": "", "abandoned_by": ""},
        "$push": {"history": _history(user, t, "open", (body.remarks if body else None) or f"Reopened (was {task['status']})")}})
    if not res.modified_count:
        raise HTTPException(409, "The task changed meanwhile; reload it")
    await db.activity.update_many({"key": f"task_done:{tid}"}, {"$unset": {"key": ""}})  # a later done posts a new story
    await audit.log(user, "task.reopened", "task", tid, before={"status": task["status"]}, after={"status": "open"},
                    company_id=task.get("company_id"))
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
        # a duration below zero is a bad row (an older offline tick stamped before the task was recorded): skip it
        # rather than let it drag the averages negative
        if started and created and started >= created:
            resp.append((started - created).total_seconds())
        if done and created and done >= created:
            complete.append((done - created).total_seconds())
        if done and started and done >= started and (not created or started >= created):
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


async def _may_change(task: dict, user: dict):
    if user["_id"] not in ((task.get("assigned_to") or {}).get("id"), (task.get("created_by") or {}).get("id")) \
            and not await can(user, "comms", "approve"):
        raise HTTPException(403, "Only the person the task is assigned to, its creator or a manager can change it")


@router.get("/{tid}")
async def get_task(tid: str, user: dict = Depends(require("comms"))):
    """One task with its customer name, so a manual task (no message or visit behind it) can be opened and read."""
    task = await get_scoped("tasks", tid, user, "Task")
    d = out(task)
    if task.get("customer_code"):
        c = await db.customers.find_one({"code": task["customer_code"]}, {"name": 1})
        d["customer_name"] = (c or {}).get("name")
    d["status_label"] = LABELS.get(task.get("status"), task.get("status"))
    mine = await can(user, "comms", "edit") and (
        user["_id"] in ((task.get("assigned_to") or {}).get("id"), (task.get("created_by") or {}).get("id"))
        or await can(user, "comms", "approve"))
    d["can_edit"] = task.get("status") in ACTIVE and mine
    d["can_reopen"] = task.get("status") in ("done", "abandoned") and mine  # P28 FLOW4-19: the Reopen button
    return d


class TaskEdit(BaseModel):
    """Only the fields sent change. `customer_code` "" clears the customer; due/start null clear the date."""
    title: str | None = Field(None, min_length=2, max_length=160)
    note: str | None = Field(None, max_length=4000)
    customer_code: str | None = None
    assignee_id: str | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    priority: str | None = Field(None, pattern="^(low|normal|high)$")
    requirements: list[str] | None = Field(None, max_length=MAX_REQUIREMENTS)
    needs_photo: bool | None = None

    @field_validator("title", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("requirements", mode="before")
    @classmethod
    def _reqs(cls, v):
        return _clean_reqs(v)


@router.patch("/{tid}")
async def edit_task(tid: str, body: TaskEdit, user: dict = Depends(require("comms", "edit"))):
    """Edit a task that is still active (title, note, customer, owner, dates, priority)."""
    task = await get_scoped("tasks", tid, user, "Task")
    await _may_change(task, user)
    if task["status"] not in ACTIVE:
        raise HTTPException(409, f"Task is already {LABELS[task['status']].lower()}")
    sent = body.model_dump(exclude_unset=True)
    sets: dict = {}
    for k in ("title", "note", "start_at", "due_at", "priority"):
        if k in sent:
            if k in ("title", "priority") and sent[k] is None:
                continue
            sets[k] = sent[k]
    if "customer_code" in sent:
        if sent["customer_code"]:
            cust = await db.customers.find_one({"code": sent["customer_code"], **scope_filter(user)}, {"code": 1})
            if not cust:
                raise HTTPException(404, "Customer not found")
            sets["customer_code"] = cust["code"]
        else:
            sets["customer_code"] = None
    if sent.get("assignee_id"):
        sets["assigned_to"] = await _assignee(sent["assignee_id"], user)
    if sent.get("requirements") is not None:
        sets["requirements"] = _req_rows(sent["requirements"], task.get("requirements"))
    if sent.get("needs_photo") is not None:
        sets["needs_photo"] = sent["needs_photo"]
    start, due = sets.get("start_at", task.get("start_at")), sets.get("due_at", task.get("due_at"))
    if start and due and _aware_dt(due) < _aware_dt(start):
        raise HTTPException(422, "The due date is before the start")
    if not sets:
        return await get_task(tid, user)
    sets["updated_at"] = now()
    res = await db.tasks.update_one({"_id": tid, "status": {"$in": ACTIVE}}, {"$set": sets})
    if not res.modified_count and not res.matched_count:
        raise HTTPException(409, "The task changed meanwhile; reload it")
    await audit.log(user, "task.edited", "task", tid, before={k: task.get(k) for k in sets if k != "updated_at"},
                    after={k: v for k, v in sets.items() if k != "updated_at"}, company_id=task.get("company_id"))
    new_owner = sets.get("assigned_to")
    if new_owner and new_owner["id"] not in (user["_id"], (task.get("assigned_to") or {}).get("id")):
        await activity.post("task_assigned", user=user, module="comms", company_id=task.get("company_id"),
                            title=f"Assigned a task to {new_owner['name']}: {sets.get('title') or task['title']}",
                            mentions=[new_owner], refs=[{"type": "task", "id": tid, "label": sets.get("title") or task["title"],
                                                         "link": "/comms/tasks"}],
                            key=f"task_assigned:{tid}:{new_owner['id']}")
    return await get_task(tid, user)


# ---------- P23 SOP step 3: requirements, remarks and attachments ----------

class ReqTick(BaseModel):
    done: bool = True
    captured_at: datetime | None = None


class RemarksIn(BaseModel):
    remarks: str = Field(..., min_length=1, max_length=2000)
    captured_at: datetime | None = None


async def _active_mine(tid: str, user: dict) -> dict:
    task = await get_scoped("tasks", tid, user, "Task")
    await _may_change(task, user)
    if task["status"] not in ACTIVE:
        raise HTTPException(409, f"Task is already {LABELS[task['status']].lower()}")
    return task


@router.post("/{tid}/requirements/{rid}")
async def tick_requirement(tid: str, rid: str, body: ReqTick, user: dict = Depends(require("comms", "edit"))):
    task = await _active_mine(tid, user)
    if not any(r["id"] == rid for r in task.get("requirements") or []):
        raise HTTPException(404, "Requirement not found")
    occ = await offline.when(body.captured_at, "task_requirement")
    await db.tasks.update_one({"_id": tid, "requirements.id": rid}, {"$set": {
        "requirements.$.done": body.done, "requirements.$.done_at": occ.at if body.done else None,
        "requirements.$.done_by": actor(user) if body.done else None, "updated_at": now()}})
    return await get_task(tid, user)


@router.post("/{tid}/remarks")
async def add_remarks(tid: str, body: RemarksIn, user: dict = Depends(require("comms", "edit"))):
    """A progress note without a status change (SOP: "enter remarks or notes when necessary", then save)."""
    task = await _active_mine(tid, user)
    occ = await offline.when(body.captured_at, "task_remarks")
    await db.tasks.update_one({"_id": tid}, {"$push": {"history": _history(user, occ.at, None, body.remarks)},
                                            "$set": {"updated_at": now()}})
    await audit.log(user, "task.remarks", "task", tid, company_id=task.get("company_id"))
    return await get_task(tid, user)


@router.post("/{tid}/files")
async def add_files(tid: str, files_in: list[UploadFile] = File(..., alias="files"), user: dict = Depends(require("comms", "edit"))):
    """Photos and documents on a task (SOP: "attach supporting photos, or documents if required")."""
    task = await _active_mine(tid, user)
    have = len(task.get("files") or [])
    if have + len(files_in) > MAX_FILES:
        raise HTTPException(422, f"A task holds at most {MAX_FILES} files ({have} attached)")
    refs = [await files.save(f, user=user, module="comms", entity="task", entity_id=tid, kind="task_file",
                             company_id=task.get("company_id")) for f in files_in]
    for r in refs:
        r["by"], r["at"] = actor(user), now()
    await db.tasks.update_one({"_id": tid}, {"$push": {"files": {"$each": refs}}, "$set": {"updated_at": now()}})
    await audit.log(user, "task.files_added", "task", tid, company_id=task.get("company_id"), after={"n": len(refs)})
    return await get_task(tid, user)


@router.delete("/{tid}/files/{fid}")
async def remove_file(tid: str, fid: str, user: dict = Depends(require("comms", "edit"))):
    task = await _active_mine(tid, user)
    if not any(f["id"] == fid for f in task.get("files") or []):
        raise HTTPException(404, "File not found")
    await db.tasks.update_one({"_id": tid}, {"$pull": {"files": {"id": fid}}, "$set": {"updated_at": now()}})
    return await get_task(tid, user)


@router.get("/{tid}/files/{fid}")
async def task_file(tid: str, fid: str, user: dict = Depends(require("comms"))):
    task = await get_scoped("tasks", tid, user, "Task")
    ref = next((f for f in task.get("files") or [] if f["id"] == fid), None)
    if not ref:
        raise HTTPException(404, "File not found")
    media, headers = files.serve_headers(ref.get("name"), ref.get("content_type"))
    return Response(await files.read(fid), media_type=media, headers=headers)
