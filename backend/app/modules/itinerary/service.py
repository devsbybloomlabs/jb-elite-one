"""P23 the SOP day (JBE-ADM-008): one person's day in facts, shared by the itinerary page, the end-of-day check before
clock-out and the managers' Day check.

A day's plan is the person's own itinerary entries plus, as before P23, their planned field visits and the tasks due that
day. An entry of kind `visit` made by someone who may plan field visits also plans the visit (`visit_id`), so checking
in at the customer ticks it."""

from datetime import date, datetime, time, timedelta

from app.core.dates import TZ
from app.core.db import db

DONE_VISIT = ("checked_in", "completed")
OPEN_STATUSES = ("planned",)
KIND_LABELS = {"visit": "Customer visit", "meeting": "Meeting", "activity": "Activity"}


def day_bounds(d: date) -> tuple[datetime, datetime]:
    start = datetime.combine(d, time.min, TZ)
    return start, start + timedelta(days=1)


def entry_out(e: dict, visit: dict | None = None) -> dict:
    """An itinerary row for the page: `done` is ticked, or the linked visit was checked in."""
    v_done = bool(visit and visit.get("status") in DONE_VISIT)
    status = "done" if v_done and e.get("status") == "planned" else e.get("status", "planned")
    if status == "planned" and (visit or {}).get("status") == "cancelled":
        status = "cancelled"  # P25 (FLOW2-8): the visit was cancelled in Fieldwork, so the plan row is too
    return {"id": e["_id"], "source": "entry", "kind": e.get("kind"), "kind_label": KIND_LABELS.get(e.get("kind"), "Activity"),
            "title": e.get("title"), "customer_code": e.get("customer_code"), "customer_name": e.get("customer_name"),
            "location": e.get("location"), "lat": e.get("lat"), "lng": e.get("lng"), "start": e.get("start"),
            "end": e.get("end"), "description": e.get("description"), "status": status, "done": status == "done",
            "done_at": e.get("done_at") or ((visit or {}).get("checkin") or {}).get("at") if status == "done" else None,
            "visit_id": e.get("visit_id"), "visit_status": (visit or {}).get("status"),
            "link": f"/field/visits/{e['visit_id']}" if e.get("visit_id") else None,
            "history": e.get("history") or [], "created_at": e.get("created_at"), "updated_at": e.get("updated_at"),
            "offline": e.get("offline")}


def _hhmm(t: datetime | None) -> str | None:
    return t.astimezone(TZ).strftime("%H:%M") if t else None


async def day_items(uid: str, d: date) -> list[dict]:
    """Everything planned for one person on one day, in time order: entries, unlinked field visits, tasks due."""
    start, end = day_bounds(d)
    entries = [e async for e in db.itinerary.find({"user_id": uid, "date": d.isoformat()})]
    linked = [e["visit_id"] for e in entries if e.get("visit_id")]
    visits = {v["_id"]: v async for v in db.visits.find({"_id": {"$in": linked}}, {"status": 1, "checkin": 1})} if linked else {}
    items = [entry_out(e, visits.get(e.get("visit_id"))) for e in entries]
    async for v in db.visits.find({"rep.id": uid, "planned_at": {"$gte": start, "$lt": end}, "_id": {"$nin": linked},
                                   "status": {"$ne": "cancelled"}}).sort("planned_at", 1).limit(100):
        done = v["status"] in DONE_VISIT
        items.append({"id": v["_id"], "source": "visit", "kind": "visit", "kind_label": "Customer visit",
                      "title": v.get("customer_name"), "customer_code": v.get("customer_code"),
                      "customer_name": v.get("customer_name"), "start": _hhmm(v.get("planned_at")),
                      "description": v.get("purpose"), "status": "done" if done else "planned", "done": done,
                      "visit_id": v["_id"], "visit_status": v["status"], "link": f"/field/visits/{v['_id']}"})
    # FLOW3-4: an engineer's jobs for the day are part of the plan (a day with jobs is a planned day)
    async for w in db.work_orders.find({"engineer.id": uid, "scheduled_start": {"$gte": start, "$lt": end},
                                        "status": {"$ne": "cancelled"}}).sort("scheduled_start", 1).limit(100):
        done = w["status"] == "completed"
        items.append({"id": w["_id"], "source": "work_order", "kind": "job", "kind_label": "Service job",
                      "title": w.get("customer_name") or w["number"], "customer_code": w.get("customer_code"),
                      "customer_name": w.get("customer_name"), "start": _hhmm(w.get("scheduled_start")),
                      "description": f"{w['number']} · {w.get('type') or 'job'}", "status": "done" if done else "planned",
                      "done": done, "link": f"/service/work-orders/{w['_id']}"})
    from app.modules.comms.tasks import missing_for_done  # late import: comms imports activity, which reads this module
    async for t in db.tasks.find({"assigned_to.id": uid, "due_at": {"$gte": start, "$lt": end},
                                  "status": {"$ne": "abandoned"}}).sort("due_at", 1).limit(100):
        items.append({"id": t["_id"], "source": "task", "kind": "task", "kind_label": "Task", "title": t["title"],
                      "customer_code": t.get("customer_code"), "customer_name": t.get("customer_name"),
                      "start": _hhmm(t.get("due_at")), "status": "done" if t["status"] == "done" else "planned",
                      "task_status": t["status"], "done": t["status"] == "done", "link": f"/comms/tasks?task={t['_id']}",
                      # P24 (FLOW-5): requirements or a photo still missing, so a tick opens the task instead
                      "needs_more": t["status"] != "done" and bool(missing_for_done(t))})
    rank = {"cancelled": 2, "skipped": 1}
    items.sort(key=lambda i: (rank.get(i["status"], 0), i.get("start") or "99:99", str(i.get("created_at") or "")))
    return items


async def day_doc(uid: str, d: date) -> dict | None:
    return await db.itinerary_days.find_one({"_id": f"{uid}:{d.isoformat()}"})


async def facts(uid: str, d: date) -> dict:
    """Counts the end-of-day check and the Day check read: plan, tasks, stories, reports and deals for one day."""
    from app.modules.comms.tasks import ACTIVE  # late imports: these modules import activity, which this one reads
    from app.modules.sales.pipeline import OPEN_STAGES
    start, end = day_bounds(d)
    items = await day_items(uid, d)
    plan = [i for i in items if i["source"] != "task" and i["status"] not in ("cancelled",)]
    open_plan = [i for i in plan if i["status"] == "planned"]
    tasks_open = [t async for t in db.tasks.find({"assigned_to.id": uid, "status": {"$in": ACTIVE}, "due_at": {"$lt": end}},
                                                 {"title": 1, "due_at": 1, "status": 1}).sort("due_at", 1).limit(50)]
    tasks_updated = await db.tasks.count_documents({"assigned_to.id": uid, "updated_at": {"$gte": start, "$lt": end}})
    posts = {"$gte": start, "$lt": end}
    stories = await db.activity.count_documents({"actor.id": uid, "kind": "story", "at": posts, "report": None})
    reports = await db.activity.count_documents({"actor.id": uid, "kind": "story", "at": posts, "report": {"$ne": None}})
    owns_deals = await db.opportunities.count_documents({"owner.id": uid, "stage": {"$in": list(OPEN_STAGES)}})
    deals_updated = await db.opportunities.count_documents({"owner.id": uid, "updated_at": {"$gte": start, "$lt": end}})
    doc = await day_doc(uid, d)
    return {"date": d.isoformat(), "plan": len(plan), "plan_open": [{"id": i["id"], "title": i["title"], "start": i.get("start"),
                                                                     "kind_label": i["kind_label"], "link": i.get("link")} for i in open_plan],
            "submitted_at": (doc or {}).get("submitted_at"), "updated_after_submit": (doc or {}).get("updated_after_submit", 0),
            "tasks_open": [{"id": t["_id"], "title": t["title"], "due_at": t.get("due_at"), "status": t["status"]} for t in tasks_open],
            "tasks_updated": tasks_updated, "stories": stories, "reports": reports, "owns_deals": owns_deals,
            "deals_updated": deals_updated}


async def eod_wanted(user: dict, wanted: list[str]) -> list[str]:
    """P25 (FLOW2-9): only rows the person can act on (no "Tasks due today" for a role without tasks)."""
    from app.core.rbac import can
    return [w for w in wanted if w != "tasks" or await can(user, "comms", "edit")]


def eod_items(f: dict, wanted: list[str]) -> list[dict]:
    """The end-of-day list, each with whether it is done and where to go to finish it."""
    rows = []
    if "itinerary" in wanted:
        n = len(f["plan_open"])
        rows.append({"key": "itinerary", "label": "Itinerary updated", "ok": f["plan"] > 0 and n == 0, "count": n,
                     "detail": ("No itinerary for today. Add what you did." if not f["plan"] else
                                "Every item is ticked or skipped." if not n else f"{n} item{'s' if n != 1 else ''} not ticked or skipped"),
                     "items": f["plan_open"][:5], "link": "/itinerary", "action": "Update itinerary"})
    if "tasks" in wanted:
        n = len(f["tasks_open"])
        rows.append({"key": "tasks", "label": "Tasks due today", "ok": n == 0, "count": n,
                     "detail": "Nothing due is left open." if not n else f"{n} task{'s' if n != 1 else ''} due today or earlier still open",
                     "items": [{"id": t["id"], "title": t["title"]} for t in f["tasks_open"][:5]],
                     "link": "/comms/tasks?status=open", "action": "Open tasks"})
    if "stories" in wanted:
        rows.append({"key": "stories", "label": "Stories posted", "ok": f["stories"] > 0, "count": f["stories"],
                     "detail": f"{f['stories']} today" if f["stories"] else "No story yet today", "link": "/home?compose=story",
                     "action": "Write a story"})
    if "reports" in wanted:
        rows.append({"key": "reports", "label": "Reports filed (templates)", "ok": f["reports"] > 0, "count": f["reports"],
                     "detail": f"{f['reports']} today" if f["reports"] else "No report filed today", "link": "/templates",
                     "action": "File a report"})
    if "deals" in wanted and f["owns_deals"]:
        rows.append({"key": "deals", "label": "Pipeline updated", "ok": f["deals_updated"] > 0, "count": f["deals_updated"],
                     "detail": f"{f['deals_updated']} deal{'s' if f['deals_updated'] != 1 else ''} updated today" if f["deals_updated"]
                     else f"None of your {f['owns_deals']} open deals were updated today", "link": "/sales",
                     "action": "Update a deal"})
    return rows
