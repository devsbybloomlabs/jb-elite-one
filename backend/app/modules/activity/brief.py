"""AI morning brief on Home (P18B): a short per-person note for today built from real records (visits and jobs, tasks due
or overdue, approvals waiting, deals going quiet, clock state) with one suggested first action. The facts are gathered
and phrased by a deterministic template; when a live model is configured it rewrites the note in a warmer voice but may
only use those facts. Every line cites a record in `sources`. Cached per person per day; the Regenerate button
rebuilds it."""

from datetime import datetime, timedelta, timezone

from app.ai import llm
from app.ai import router as ai_router
from app.core.dates import TZ, local_now, local_today
from app.core.db import db
from app.core.ids import now
from app.core.rbac import scope_filter

SYSTEM = ("You write a short, calm morning note for one staff member of a company, in plain words, 3 to 4 sentences, "
          "no greeting, no em dashes, no markdown. Use only the facts given. Mention the single suggested first action last.")


BRIEF_VERSION = 3  # bump when the note's content changes, so briefs cached earlier today are rebuilt


def _t(dt) -> str:
    """'1:59 AM' in company time (SALES-30: the app writes times on a 12-hour clock). Naive times are UTC."""
    if not dt:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ).strftime("%I:%M %p").lstrip("0")


async def _facts(user: dict, home: dict, stale_days: int) -> dict:
    me = user["_id"]
    today = local_today()
    day_start = datetime.combine(today, datetime.min.time(), TZ)
    day_end = day_start + timedelta(days=1)
    lines: list[dict] = []  # {kind, text, link, source}

    def add(kind: str, text: str, link: str, stype: str, sid: str, label: str):
        lines.append({"kind": kind, "text": text, "link": link, "source": {"type": stype, "id": sid, "label": label, "link": link}})

    visits = [v async for v in db.visits.find({"rep.id": me, "planned_at": {"$gte": day_start, "$lt": day_end},
                                              "status": {"$in": ["planned", "checked_in"]}}).sort("planned_at", 1).limit(5)]
    for v in visits:
        add("visit", f"Visit at {_t(v['planned_at'])}: {v.get('customer_name')}", f"/field/visits/{v['_id']}", "visit", v["_id"],
            v.get("customer_name") or "Visit")
    jobs = [w async for w in db.work_orders.find({"engineer.id": me, "status": {"$in": ["scheduled", "in_progress"]},
                                                  "scheduled_start": {"$gte": day_start, "$lt": day_end}}).sort("scheduled_start", 1).limit(5)]
    for w in jobs:
        label = w.get("number") or w.get("customer_name") or "Job"
        add("job", f"Job {label}" + (f" at {_t(w['scheduled_start'])}" if w.get("scheduled_start") else ""), f"/service/work-orders/{w['_id']}",
            "work_order", w["_id"], label)
    t = now()
    late = [x async for x in db.tasks.find({"assigned_to.id": me, "status": {"$in": ["open", "in_progress", "on_hold"]},
                                           "due_at": {"$ne": None, "$lt": t}}).sort("due_at", 1).limit(3)]
    for x in late:
        add("overdue", f"Overdue task: {x['title']}", "/comms/tasks", "task", x["_id"], x["title"])
    due = [x async for x in db.tasks.find({"assigned_to.id": me, "status": {"$in": ["open", "in_progress", "on_hold"]},
                                          "due_at": {"$gte": t, "$lt": day_end}}).sort("due_at", 1).limit(3)]
    for x in due:
        add("due", f"Task due at {_t(x['due_at'])}: {x['title']}", "/comms/tasks", "task", x["_id"], x["title"])
    roles = user.get("role_ids") or []
    waiting = []
    async for d in db.approvals.find({"status": "pending", **scope_filter(user)}).sort("step_started_at", 1):
        step = (d.get("steps") or [{}])[d.get("current", 0)]
        if (step.get("role") in roles or "super_admin" in roles) and d["requester"]["id"] != me:
            waiting.append(d)
    for d in waiting[:3]:
        add("approval", f"Waiting for your sign-off: {d['title']}", f"/approvals/{d['_id']}", "approval", d["_id"], d["title"])
    quiet = [o async for o in db.opportunities.find({"owner.id": me, "stage": {"$nin": ["won", "lost"]},
                                                     "updated_at": {"$lt": t - timedelta(days=stale_days)}}).sort("updated_at", 1).limit(3)]
    for o in quiet:
        label = o.get("title") or o.get("customer_name") or "Deal"
        add("deal", f"Deal going quiet: {label} ({o.get('customer_name')})", f"/sales/customers/{o.get('customer_code')}" if o.get("customer_code") else "/sales/pipeline",
            "opportunity", o["_id"], label)
    return {"lines": lines, "visits": len(visits), "jobs": len(jobs), "late": len(late), "due": len(due),
            "waiting": len(waiting), "quiet": len(quiet)}


def _first_action(f: dict) -> tuple[str, str]:
    # clocking in is not part of the brief: Home has one clock card for that, and the brief would go stale when it changes
    for kind, verb in (("approval", "Sign off"), ("overdue", "Finish"), ("visit", "Get ready for"), ("job", "Get ready for"),
                       ("due", "Finish"), ("deal", "Follow up on")):
        ln = next((x for x in f["lines"] if x["kind"] == kind), None)
        if ln:
            return f"{verb}: {ln['text'].split(': ', 1)[-1]}", ln["link"]
    return "Nothing is waiting on you. Post a quick update or check the feed.", "/home"


def _template(f: dict) -> str:
    bits = []
    plan = f["visits"] + f["jobs"]
    if plan:
        bits.append(f"You have {plan} visit{'s' if f['visits'] + f['jobs'] != 1 else ''} or job{'s' if plan != 1 else ''} today")
    if f["late"] or f["due"]:
        n = f["late"] + f["due"]
        bits.append(f"{n} task{'s' if n != 1 else ''} to look at" + (f", {f['late']} overdue" if f["late"] else ""))
    if f["waiting"]:
        bits.append(f"{f['waiting']} approval{'s' if f['waiting'] != 1 else ''} waiting on you")
    if f["quiet"]:
        bits.append(f"{f['quiet']} deal{'s' if f['quiet'] != 1 else ''} going quiet")
    if not bits:
        return "A light day so far: nothing is due and nothing is waiting on you."
    text = "; ".join(bits)
    return text[0].upper() + text[1:] + "."


async def build(user: dict, home: dict, stale_days: int) -> dict:
    f = await _facts(user, home, stale_days)
    # the tile on Home and the sign-off badge count approvals one way; say the same number here
    tile_n = (home.get("tiles") or {}).get("approvals")
    if isinstance(tile_n, int):
        f["waiting"] = tile_n
    action, action_link = _first_action(f)
    summary = _template(f)
    used_ai = False
    if f["lines"] and not await ai_router.chat_is_mock():
        facts_txt = "\n".join(f"- {x['text']}" for x in f["lines"]) + f"\nSuggested first action: {action}"
        text = await llm.complete("morning_brief", SYSTEM, facts_txt, fast=True, ref=f"brief:{user['_id']}")
        if text and text.strip():
            summary, used_ai = text.strip().replace("—", ","), True
    first = (user.get("name") or "").split(" ")[0]
    hour = local_now().hour
    greet = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    return {"date": local_today().isoformat(), "v": BRIEF_VERSION, "approvals": f["waiting"],
            "greeting": f"{greet}{', ' + first if first else ''}",
            "summary": summary, "highlights": [{"kind": x["kind"], "text": x["text"], "link": x["link"]} for x in f["lines"][:6]],
            "first_action": {"text": action, "link": action_link}, "sources": [x["source"] for x in f["lines"]],
            "ai": used_ai, "generated_at": now()}


async def get_or_build(user: dict, home: dict, stale_days: int, refresh: bool = False) -> dict:
    key = f"{user['_id']}:{local_today().isoformat()}"
    if not refresh:
        hit = await db.morning_briefs.find_one({"_id": key})
        # rebuild when the approvals count moved since it was written, so the note never contradicts the tile
        tile_n = (home.get("tiles") or {}).get("approvals")
        if hit and hit.get("v") == BRIEF_VERSION and (not isinstance(tile_n, int) or hit.get("approvals") == tile_n):
            return {k: v for k, v in hit.items() if k not in ("_id", "user_id")}
    doc = await build(user, home, stale_days)
    await db.morning_briefs.replace_one({"_id": key}, {"_id": key, "user_id": user["_id"], **doc}, upsert=True)
    return doc
