"""P21 B: the departments a person heads, their members and each member's workload. Used by the department sections
(`sections/department.py`) and `GET /api/today/team/workload`.

A person heads the departments the `department_heads` rule gives their role (Sales -> sales_manager, ...), narrowed by
`kpi/metrics.visible_departments` (the KPI-01 scope). Everyone else heads nothing, so a rep sees no team. Members are
the active people `kpi/metrics.people` returns for those departments (HR record first, then the user's own department;
the viewer's companies only), so the workload and Scoreboard list the same people.

The counts use each module's own definition: active tasks `comms/tasks.ACTIVE`, open jobs
`service/dispatch.open_jobs` (what dispatch ranks on) and open deals `sales/pipeline.OPEN_STAGES`."""

from app.core.db import db
from app.core.ids import now
from app.rules import get
from app.rules.authority import DEFAULT_DEPT_HEADS


async def managed_departments(user: dict) -> list[str]:
    """The departments this person heads (empty for everyone who heads none)."""
    from app.modules.kpi.metrics import visible_departments
    heads = await get("department_heads", DEFAULT_DEPT_HEADS) or {}
    roles = user.get("role_ids") or []
    mine = [d for d, role in heads.items() if role in roles]
    if not mine:
        return []
    visible = await visible_departments(user)
    return [d for d in mine if visible is None or d in visible]


async def members(user: dict, departments: list[str]) -> list[dict]:
    """Active people in these departments that the viewer may see ({id, name, department, roles, group, ...})."""
    from app.modules.kpi.metrics import people
    if not departments:
        return []
    return [p for p in await people(user) if p["department"] in departments]


async def workload(user: dict, departments: list[str]) -> list[dict]:
    """Per member: active tasks (and how many are overdue), open jobs and open deals, busiest first."""
    from app.modules.comms.tasks import ACTIVE
    from app.modules.sales.pipeline import OPEN_STAGES
    from app.modules.service.dispatch import open_jobs
    t = now()
    rows = []
    for p in await members(user, departments):
        uid = p["id"]
        tq = {"assigned_to.id": uid, "status": {"$in": ACTIVE}}
        rows.append({
            "id": uid, "name": p["name"], "department": p["department"], "position": p.get("position"),
            "group": p["group"],
            "tasks": await db.tasks.count_documents(tq),
            "tasks_overdue": await db.tasks.count_documents({**tq, "due_at": {"$ne": None, "$lt": t}}),
            "jobs": await open_jobs(uid),
            "deals": await db.opportunities.count_documents({"owner.id": uid, "stage": {"$in": list(OPEN_STAGES)}}),
        })
    rows.sort(key=lambda r: (-(r["tasks"] + r["jobs"] + r["deals"]), r["name"] or ""))
    return rows
