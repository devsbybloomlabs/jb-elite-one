"""P21 A: the sales and field rep's first screen. Today's visits in time order with an Overdue flag (SALES-19), deals and
quotations waiting on the rep's next step, tasks due, and the month against target (SALES-7). Each reads the module's
own definitions (`REPORT_OPEN`, `OPEN_STAGES`, `ACTIVE`, `is_overdue`, the KPI sales facts), never a copy."""

from datetime import date, timedelta, timezone

from app.core.dates import TZ, local_today, plural
from app.core.db import db
from app.core.ids import now
from app.modules.today.registry import register_screen, resolver, section, shortcut
from app.modules.today.sections.personal import _day
from app.rules import get

STATUS_WORD = {"checked_in": ("Checked in", "green"), "completed": ("Done", "green")}


def _aware(dt):
    """Mongo hands back naive UTC datetimes."""
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _time(dt) -> str:
    return _aware(dt).astimezone(TZ).strftime("%-I:%M %p") if dt else ""


@section("visits_today", "Today's visits", "list", "field", help="Your visits planned for today, earliest first",
         keywords=("visit", "visits", "itinerary", "route", "field"))
async def visits_today(user: dict, day: date):
    from app.modules.field.visits import is_overdue
    start, end = _day(day)
    rows = [v async for v in db.visits.find({"rep.id": user["_id"], "planned_at": {"$gte": start, "$lt": end},
                                             "status": {"$ne": "cancelled"}}).sort("planned_at", 1).limit(12)]
    t = now()
    items = []
    for v in rows:
        badge, tone = STATUS_WORD.get(v["status"], (None, None))
        if is_overdue(v, t):
            badge, tone = "Overdue", "red"
        items.append({"key": f"visit:{v['_id']}", "meta": _time(v.get("planned_at")),
                      "title": v.get("customer_name") or "Visit", "detail": v.get("purpose") or None,
                      "badge": badge, "tone": tone, "link": f"/field/visits/{v['_id']}"})
    return {"items": items, "empty": "No visits planned today.", "more_link": "/field", "more_label": "All visits"}


async def _follow_up_due(qt: dict, schedule: list[int], today: date) -> bool:
    if qt.get("status") != "sent" or not qt.get("sent_at"):
        return False
    age = (today - qt["sent_at"].date()).days
    done = {f["day"] for f in qt.get("follow_ups", [])}
    return any(d <= age and d not in done for d in schedule)


async def next_steps(user: dict, limit: int = 6) -> list[dict]:
    """Deals and quotations whose next move is the rep's: a draft not sent for approval or to the customer, an approved
    quote not yet sent, a sent quote with a follow-up due, a quoted deal gone quiet. Oldest first."""
    from app.modules.activity import service as activity
    from app.modules.sales.pipeline import OPEN_STAGES
    from app.modules.sales.quotations import REPORT_OPEN
    today = local_today()
    schedule = sorted(await get("quote_follow_up_days", [3, 7, 14]) or [3, 7, 14])
    out = []
    async for qt in db.quotations.find({"created_by.id": user["_id"], "status": {"$in": list(REPORT_OPEN)}}).sort("created_at", 1):
        step = None
        if qt["status"] == "draft":
            step, badge = ("Request approval", "Needs approval") if qt.get("needs_approval") else ("Send it to the customer", "To send")
            detail = "Draft not sent yet"
        elif qt["status"] == "approved":
            step, badge, detail = "Send it to the customer", "To send", "Approved, not sent yet"
        elif qt["status"] == "sent" and qt.get("portal_po"):  # P28 (FLOW4-7)
            step, badge = "Record the customer's PO", "PO received"
            detail = f"Customer PO {qt['portal_po'].get('number')} sent from the portal"
        elif await _follow_up_due(qt, schedule, today):
            step, badge, detail = "Follow up with the customer", "Follow up", f"Sent {plural((today - qt['sent_at'].date()).days, 'day')} ago"
        if step:
            out.append({"key": f"quote:{qt['_id']}", "title": f"{qt['number']}: {qt.get('customer_name') or ''}".strip(),
                        "detail": f"{detail}. Next: {step.lower()}.", "badge": badge, "tone": "amber",
                        "link": f"/sales/quotations/{qt['_id']}", "at": qt.get("created_at"),
                        "source": {"type": "quotation", "id": qt["_id"], "label": qt["number"],
                                   "link": f"/sales/quotations/{qt['_id']}"}})
    stale_days = int((await activity.feed_rule()).get("stale_deal_days") or 14)
    quiet_before = now() - timedelta(days=stale_days)
    async for o in db.opportunities.find({"owner.id": user["_id"], "stage": "quoted",
                                          "updated_at": {"$lt": quiet_before}}).sort("updated_at", 1).limit(limit):
        if o["stage"] not in OPEN_STAGES:
            continue
        link = f"/sales/customers/{o['customer_code']}" if o.get("customer_code") else "/sales?mine=1"
        out.append({"key": f"deal:{o['_id']}", "title": o.get("title") or o.get("number") or "Deal",
                    "detail": f"{o.get('customer_name') or 'Customer'}: quoted, quiet for {stale_days}+ days. Next: check in with them.",
                    "badge": "Quiet", "tone": "amber", "link": link, "at": o.get("updated_at"),
                    "source": {"type": "opportunity", "id": o["_id"], "label": o.get("number") or o.get("title") or "Deal",
                               "link": link}})
    out.sort(key=lambda it: it.get("badge") != "PO received")  # P28 (FLOW4-7): a customer's PO comes first
    return out[:limit]


@section("deal_next_steps", "Deals waiting on you", "list", "sales",
         help="Quotations and quoted deals where the next move is yours", keywords=("deal", "quote", "next step", "follow up"))
async def deal_next_steps(user: dict, day: date):
    items = [{k: v for k, v in it.items() if k not in ("at", "source")} for it in await next_steps(user)]
    return {"items": items, "empty": "Every deal and quotation is with the customer or an approver.",
            "more_link": "/sales/quotations?mine=1&open=1", "more_label": "My open quotations"}


@section("quotes_need_you", "Quotations waiting on you", "needs", "sales",
         help="The oldest quotations whose next step is yours", keywords=("quote", "follow up"),
         more="/sales/quotations?mine=1&open=1")
async def quotes_need_you(user: dict, day: date):
    rows = await next_steps(user, 3)
    return [{"key": it["key"], "title": it["title"], "detail": it["detail"], "link": it["link"], "urgency": 3,
             "source": it["source"]} for it in rows]


@section("tasks_due", "Tasks due", "list", "comms", help="Your unfinished tasks due today or already late",
         keywords=("task", "tasks", "due", "to do"))
async def tasks_due(user: dict, day: date):
    from app.modules.comms.tasks import ACTIVE
    _, end = _day(day)
    t = now()
    rows = [x async for x in db.tasks.find({"assigned_to.id": user["_id"], "status": {"$in": ACTIVE},
                                            "due_at": {"$ne": None, "$lt": end}}).sort("due_at", 1).limit(8)]
    items = []
    for x in rows:
        late = _aware(x["due_at"]) < t
        when = _aware(x["due_at"]).astimezone(TZ)
        meta = _time(x["due_at"]) if when.date() == day else when.strftime("%b %-d")
        items.append({"key": f"task:{x['_id']}", "meta": meta, "title": x["title"],
                      "detail": x.get("customer_name") or None, "badge": "Late" if late else None,
                      "tone": "red" if late else None, "link": f"/comms/tasks?task={x['_id']}"})
    return {"items": items, "empty": "Nothing due today.", "more_link": "/comms/tasks", "more_label": "All my tasks"}


@section("my_month", "Target this month", "figure", "field",
         help="Your PO value this month against your sales target", keywords=("target", "kpi", "attainment", "quota"))
async def my_month(user: dict, day: date):
    from app.modules.kpi import metrics as m
    if "sales_rep" not in (user.get("role_ids") or []):
        return None
    start = day.replace(day=1)
    end = (start + timedelta(days=32)).replace(day=1)
    facts = await m.sales_facts(start.isoformat(), end.isoformat(), None)
    po = sum(f.get("po_php_minor", 0) for (_, rep), f in facts.items() if rep == user["_id"])
    target = await m.sales_target(user["_id"], 1)
    pct = round(po * 100 / target) if target else None
    return {"count": None, "display": f"{pct}%" if pct is not None else "No target",
            "sub": "over target" if pct and pct > 100 else ("on target" if pct == 100 else "of your PO target"),
            "tone": None, "link": "/account/work/kpis"}


@resolver("next_visit")
async def next_visit(user: dict, day: date):
    """The rep's next visit still to check in to today (earliest planned first)."""
    start, end = _day(day)
    v = await db.visits.find_one({"rep.id": user["_id"], "status": "planned", "planned_at": {"$gte": start, "$lt": end}},
                                 sort=[("planned_at", 1)])
    return f"/field/visits/{v['_id']}" if v else None


REP_SCREEN = {
    "title": "Your day",
    "figures": ["my_visits_today", "my_open_deals", "my_open_quotes", "my_month"],
    "needs": ["overdue_visits", "quotes_need_you", "overdue_tasks", "approvals_waiting"],
    "lists": ["visits_today", "deal_next_steps", "tasks_due"],
    "shortcuts": [shortcut("clock", "Clock in", None, do="clock"),
                  shortcut("check_in", "Check in to my next visit", "field", "create", resolve="next_visit"),
                  shortcut("new_quote", "New quotation", "sales", "create", link="/sales/quotations/new"),
                  shortcut("find_customer", "Find a customer", "sales", do="search", q="customer ")],
}

register_screen(("sales_rep",), REP_SCREEN, priority=50)
