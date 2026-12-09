"""P21 I: period facts behind the lead's intelligent summary. Each fact counts one thing in a window and in the window
before it, in the person's company scope, and only when they may open the module. The summary is built from these by
a template; a model may rewrite the headline but never the numbers. Every fact cites the records it counted."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Awaitable, Callable

from app.core.dates import TZ, local_today
from app.core.db import db
from app.core.rbac import can, scope_filter

PERIODS = {"day": (1, "today", "yesterday"), "week": (7, "the last 7 days", "the 7 days before"),
           "month": (30, "the last 30 days", "the 30 days before")}


def window(period: str) -> tuple[datetime, datetime, datetime]:
    """(previous start, start, end): end is tonight's local midnight, so "day" is today so far against yesterday."""
    days = PERIODS[period][0]
    end = datetime.combine(local_today() + timedelta(days=1), datetime.min.time(), TZ)
    start = end - timedelta(days=days)
    return start - timedelta(days=days), start, end


@dataclass(frozen=True)
class Fact:
    key: str
    label: str  # "Deals won"
    module: str
    good: str  # "up" when a rise is good news, "down" when a fall is
    count: Callable[[dict, datetime, datetime], Awaitable[tuple[int, list[dict]]]]
    link: str


async def _count(coll, q: dict, label_of, link_of, kind: str, limit: int = 3) -> tuple[int, list[dict]]:
    n = await coll.count_documents(q)
    rows = [d async for d in coll.find(q).sort("_id", -1).limit(limit)] if n else []
    return n, [{"type": kind, "id": d["_id"], "label": label_of(d), "link": link_of(d)} for d in rows]


def _opp_link(o):
    return f"/sales/customers/{o['customer_code']}" if o.get("customer_code") else "/sales"


async def deals_won(user, s, e):
    return await _count(db.opportunities, {**scope_filter(user), "stage": "won", "stage_changed_at": {"$gte": s, "$lt": e}},
                        lambda o: o.get("title") or o.get("number") or "Deal", _opp_link, "opportunity")


async def deals_lost(user, s, e):
    return await _count(db.opportunities, {**scope_filter(user), "stage": "lost", "stage_changed_at": {"$gte": s, "$lt": e}},
                        lambda o: o.get("title") or o.get("number") or "Deal", _opp_link, "opportunity")


async def quotes_sent(user, s, e):
    return await _count(db.quotations, {**scope_filter(user), "sent_at": {"$gte": s, "$lt": e}},
                        lambda q: f"{q['number']}: {q.get('customer_name') or ''}".strip(),
                        lambda q: f"/sales/quotations/{q['_id']}", "quotation")


async def visits_done(user, s, e):
    return await _count(db.visits, {**scope_filter(user), "status": "completed", "checkout_at": {"$gte": s, "$lt": e}},
                        lambda v: v.get("customer_name") or "Visit", lambda v: f"/field/visits/{v['_id']}", "visit")


async def tickets_opened(user, s, e):
    return await _count(db.tickets, {**scope_filter(user), "created_at": {"$gte": s, "$lt": e}},
                        lambda t: t.get("number") or t.get("subject") or "Ticket", lambda t: f"/service/tickets/{t['_id']}", "ticket")


async def tickets_resolved(user, s, e):
    return await _count(db.tickets, {**scope_filter(user), "resolved_at": {"$gte": s, "$lt": e}},
                        lambda t: t.get("number") or t.get("subject") or "Ticket", lambda t: f"/service/tickets/{t['_id']}", "ticket")


async def tasks_done(user, s, e):
    return await _count(db.tasks, {"assigned_to.id": user["_id"], "done_at": {"$gte": s, "$lt": e}},
                        lambda t: t["title"], lambda t: f"/comms/tasks?task={t['_id']}", "task")


async def approvals_decided(user, s, e):
    q = {"steps": {"$elemMatch": {"decided_by.id": user["_id"], "decided_at": {"$gte": s, "$lt": e}}}}
    return await _count(db.approvals, q, lambda a: a["title"], lambda a: f"/approvals/{a['_id']}", "approval")


FACTS = [
    Fact("deals_won", "Deals won", "sales", "up", deals_won, "/sales"),
    Fact("deals_lost", "Deals lost", "sales", "down", deals_lost, "/sales"),
    Fact("quotes_sent", "Quotations sent", "sales", "up", quotes_sent, "/sales/quotations?status=sent"),
    Fact("visits_done", "Visits done", "field", "up", visits_done, "/field"),
    Fact("tickets_opened", "Service tickets opened", "service", "down", tickets_opened, "/service/tickets"),
    Fact("tickets_resolved", "Service tickets resolved", "service", "up", tickets_resolved, "/service/tickets"),
    Fact("tasks_done", "Tasks you finished", "comms", "up", tasks_done, "/comms/tasks?status=done"),
    Fact("approvals_decided", "Sign-offs you decided", "approvals", "up", approvals_decided, "/approvals"),
]


async def gather(user: dict, period: str) -> list[dict]:
    prev_s, s, e = window(period)
    out = []
    for f in FACTS:
        if not await can(user, f.module, "view"):
            continue
        now_n, sources = await f.count(user, s, e)
        prev_n, _ = await f.count(user, prev_s, s)
        out.append({"key": f.key, "label": f.label, "module": f.module, "good": f.good, "value": now_n, "prev": prev_n,
                    "delta": now_n - prev_n, "link": f.link, "sources": sources})
    return out
