"""Sections about the person's own work, used by every role screen (P21 21.0). Each reads the module's own
definition (`comms/tasks.ACTIVE`, `sales/pipeline.OPEN_STAGES`, `sales/quotations.REPORT_OPEN`,
`core/approvals.waiting_on`, `service/common.WO_OPEN`), never a copy."""

from datetime import date, datetime, timedelta

from app.core import approvals as approvals_core
from app.core.dates import TZ
from app.core.db import db
from app.core.ids import now
from app.core.rbac import scope_filter
from app.modules.today.registry import register_screen, section, shortcut

APPROVAL_KIND = {"expense": "Expense claim", "cash_advance": "Cash advance", "leave": "Leave", "overtime": "Overtime",
                 "purchase": "Purchase order", "payment": "Payment", "discount": "Discount", "journal": "Journal entry",
                 "payroll": "Payroll run", "commission": "Commission run", "admin_request": "Request",
                 "pm_parts_quote": "Parts quotation", "purchase_request": "Purchase request"}


def _day(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, datetime.min.time(), TZ)
    return start, start + timedelta(days=1)


def _time(dt) -> str:
    from datetime import timezone
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(TZ).strftime("%-I:%M %p") if dt else ""


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


@section("my_open_tasks", "My open tasks", "figure", "comms", help="Tasks assigned to you that are not done",
         keywords=("task", "tasks", "to do", "todo"))
async def my_open_tasks(user: dict, day: date):
    from app.modules.comms.tasks import ACTIVE
    me = user["_id"]
    n = await db.tasks.count_documents({"assigned_to.id": me, "status": {"$in": ACTIVE}})
    late = await db.tasks.count_documents({"assigned_to.id": me, "status": {"$in": ACTIVE}, "due_at": {"$ne": None, "$lt": now()}})
    return {"count": n, "sub": f"{late} overdue" if late else "none overdue", "tone": "red" if late else None,
            "link": "/comms/tasks?mine=1&status=open"}


@section("waiting_on_me", "Waiting for your approval", "figure", "approvals",
         help="Approvals where you decide the current step", keywords=("approval", "approvals", "sign-off", "sign off"))
async def waiting_on_me(user: dict, day: date):
    rows = await approvals_core.waiting_on(user, scope_filter(user))
    return {"count": len(rows), "sub": "nothing to sign" if not rows else "oldest first on the Sign-off Desk",
            "link": "/approvals"}


@section("my_open_deals", "My open deals", "figure", "sales", help="Your deals not yet won or lost",
         keywords=("deal", "deals", "pipeline", "opportunit"))
async def my_open_deals(user: dict, day: date):
    from app.modules.activity import service as activity
    from app.modules.sales.pipeline import OPEN_STAGES
    stale_days = int((await activity.feed_rule()).get("stale_deal_days") or 14)
    q = {"owner.id": user["_id"], "stage": {"$in": list(OPEN_STAGES)}}
    n = await db.opportunities.count_documents(q)
    quiet = await db.opportunities.count_documents({**q, "updated_at": {"$lt": now() - timedelta(days=stale_days)}})
    return {"count": n, "sub": f"{quiet} gone quiet" if quiet else "all moving", "tone": "amber" if quiet else None,
            "link": "/sales?mine=1"}


@section("my_open_quotes", "My open quotations", "figure", "sales", help="Quotations you prepared that a customer can still accept",
         keywords=("quote", "quotes", "quotation"))
async def my_open_quotes(user: dict, day: date):
    from app.modules.sales.quotations import REPORT_OPEN
    q = {"created_by.id": user["_id"], "status": {"$in": list(REPORT_OPEN)}}
    n = await db.quotations.count_documents(q)
    drafts = await db.quotations.count_documents({**q, "status": "draft"})
    return {"count": n, "sub": f"{drafts} not sent yet" if drafts else "all sent or waiting",
            "link": "/sales/quotations?mine=1&open=1"}


@section("my_visits_today", "My visits today", "figure", "field", help="Customer visits planned for you today",
         keywords=("visit", "visits", "field", "itinerary"))
async def my_visits_today(user: dict, day: date):
    from app.modules.field.visits import is_overdue
    start, end = _day(day)
    rows = [v async for v in db.visits.find({"rep.id": user["_id"], "planned_at": {"$gte": start, "$lt": end},
                                             "status": {"$ne": "cancelled"}}, {"status": 1, "planned_at": 1})]
    t = now()
    late = sum(is_overdue(v, t) for v in rows)
    done = sum(v["status"] in ("checked_in", "completed") for v in rows)
    return {"count": len(rows), "sub": f"{late} overdue" if late else f"{done} done",
            "tone": "red" if late else None, "link": "/field"}


@section("my_open_jobs", "My open jobs", "figure", "service", help="Your open jobs: tickets assigned to you and work orders without a ticket",
         keywords=("job", "jobs", "work order", "service"))
async def my_open_jobs(user: dict, day: date):
    from app.modules.service.common import WO_OPEN
    from app.modules.service.dispatch import open_jobs  # FLOW3-4: the one definition of an engineer's open jobs
    start, end = _day(day)
    n = await open_jobs(user["_id"])
    today = await db.work_orders.count_documents({"engineer.id": user["_id"], "status": {"$in": list(WO_OPEN)},
                                                  "scheduled_start": {"$gte": start, "$lt": end}})
    return {"count": n, "sub": f"{today} today", "link": "/service/my"}


@section("jobs_today", "Jobs today", "list", "service", help="Work orders scheduled for you today",
         keywords=("job", "jobs", "work order", "today"))
async def jobs_today(user: dict, day: date):
    from app.modules.service.common import WO_OPEN
    start, end = _day(day)
    rows = [w async for w in db.work_orders.find({"engineer.id": user["_id"], "status": {"$in": list(WO_OPEN)},
                                                  "scheduled_start": {"$gte": start, "$lt": end}}).sort("scheduled_start", 1).limit(8)]
    items = [{"key": f"wo:{w['_id']}", "meta": _time(w["scheduled_start"]), "title": w.get("customer_name") or w["number"],
              "detail": f"{w['number']} · {w.get('type') or 'job'}", "link": f"/service/work-orders/{w['_id']}"} for w in rows]
    return {"items": items, "empty": "No jobs scheduled for today.", "more_link": "/service/my", "more_label": "All my jobs"}


@section("jobs_need_report", "Jobs waiting for your report", "needs", "service",
         help="Jobs you checked in to that still need the after-work report", keywords=("report", "after-work"), more="/service/my")
async def jobs_need_report(user: dict, day: date):
    rows = [w async for w in db.work_orders.find({"engineer.id": user["_id"], "status": "on_site", "report_id": None}).sort("scheduled_start", 1).limit(3)]
    return [{"key": f"wo-report:{w['_id']}", "title": f"{w['number']}: file the report", "detail": w.get("customer_name"),
             "link": f"/service/work-orders/{w['_id']}", "urgency": 1,
             "source": {"type": "work_order", "id": w["_id"], "label": w["number"], "link": f"/service/work-orders/{w['_id']}"}}
            for w in rows]


# ---------- needs you ----------

@section("approvals_waiting", "Waiting for your sign-off", "needs", "approvals",
         help="The oldest approvals where you decide the current step", keywords=("approval", "sign-off"), more="/approvals")
async def approvals_waiting(user: dict, day: date):
    rows = sorted(await approvals_core.waiting_on(user, scope_filter(user)),
                  key=lambda d: d.get("step_started_at") or d["created_at"])
    return [{"key": f"approval:{d['_id']}", "title": d["title"],
             "detail": f"{APPROVAL_KIND.get(d.get('doc_type'), 'Request')} from {d['requester'].get('name') or 'someone'}",
             "link": f"/approvals/{d['_id']}", "urgency": 1,
             "source": {"type": "approval", "id": d["_id"], "label": d["title"], "link": f"/approvals/{d['_id']}"}}
            for d in rows[:3]]


@section("overdue_tasks", "Overdue tasks", "needs", "comms", help="Your tasks past their due time",
         keywords=("overdue", "late task"), more="/comms/tasks")
async def overdue_tasks(user: dict, day: date):
    from app.modules.comms.tasks import ACTIVE
    rows = [t async for t in db.tasks.find({"assigned_to.id": user["_id"], "status": {"$in": ACTIVE},
                                            "due_at": {"$ne": None, "$lt": now()}}).sort("due_at", 1).limit(3)]
    return [{"key": f"task:{t['_id']}", "title": t["title"], "detail": "Overdue task",
             "link": f"/comms/tasks?task={t['_id']}", "urgency": 2,
             "source": {"type": "task", "id": t["_id"], "label": t["title"], "link": f"/comms/tasks?task={t['_id']}"}}
            for t in rows]


@section("overdue_visits", "Overdue visits", "needs", "field", help="Planned visits whose time has passed with no check-in",
         keywords=("overdue visit", "late visit", "missed visit"), more="/field")
async def overdue_visits(user: dict, day: date):
    start, _ = _day(day)
    rows = [v async for v in db.visits.find({"rep.id": user["_id"], "status": "planned",
                                             "planned_at": {"$gte": start - timedelta(days=7), "$lt": now()}}).sort("planned_at", 1).limit(3)]
    return [{"key": f"visit:{v['_id']}", "title": f"Visit to {v.get('customer_name')}",
             "detail": "Planned time has passed and nobody checked in", "link": f"/field/visits/{v['_id']}", "urgency": 0,
             "source": {"type": "visit", "id": v["_id"], "label": v.get("customer_name") or "Visit", "link": f"/field/visits/{v['_id']}"}}
            for v in rows]


# FLOW3-4: the service engineer's day is their jobs (staff priority; a manager's own screen wins for people who hold both)
register_screen(("service_engineer",), {
    "title": "Your day",
    "figures": ["my_open_jobs", "my_open_tasks"],
    "needs": ["jobs_need_report", "overdue_tasks", "approvals_waiting"],
    "lists": ["jobs_today", "tasks_due"],
    "shortcuts": [shortcut("clock", "Clock in", None, do="clock"),
                  shortcut("my_jobs", "My jobs", "service", link="/service/my"),
                  shortcut("search", "Search", None, do="search")],
}, priority=50)
