"""P21 B "Your department today": the first screen of the department heads (sales, service, purchasing, logistics and
finance managers).

- Figures: the department's open work, counted with the same filters as the module list each one links to (and as
  Command Deck: `dashboard/common.OPEN_PO` / `OPEN_SO`, `sales/pipeline.OPEN_STAGES`, `sales/quotations.REPORT_OPEN`,
  `service/sla.counts`, `finance/queries.overdue_filter`).
- Needs: the department's issues, one record each (late POs, late customer orders, tickets past the SLA, overdue
  invoices, quiet deals and approved quotes not sent), plus the shared `approvals_waiting`.
- Lists: team KPIs against target (`kpi/router.department_dashboard` for the department the person heads) and the
  team's workload (`today/team.workload`, also `GET /api/today/team/workload`).

Purchasing and logistics heads have no Scoreboard (kpi) access, so their team numbers come from their own modules and
the KPI card is left off by the registry's RBAC check (decision 2026-12-10: no RBAC change)."""

import calendar
from datetime import date, timedelta

from app.core.db import db
from app.core.ids import now
from app.core.money import from_minor
from app.core.rbac import can, scope_filter
from app.modules.today import team
from app.modules.today.registry import register_screen, section, shortcut

URGENT_DAYS = 7  # an issue this many days late goes above the sign-offs in "What needs you"


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _days(n: int) -> str:
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n} days ago"


def _money(minor: int | None, currency: str | None) -> str:
    cur = currency or "PHP"
    return f"{cur} {from_minor(minor or 0, cur):,.0f}"


def _src(kind: str, rid: str, label: str, link: str) -> dict:
    return {"type": kind, "id": rid, "label": label, "link": link}


def _late_by(day: date, iso: str | None) -> int:
    try:
        return (day - date.fromisoformat(str(iso)[:10])).days
    except (TypeError, ValueError):
        return 0


def _aware(d):
    from datetime import timezone
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


# ---------- figures: the department's open work ----------

@section("team_open_deals", "Open deals", "figure", "sales", help="Deals in your companies not yet won or lost",
         keywords=("deal", "deals", "pipeline", "team"))
async def team_open_deals(user: dict, day: date):
    from app.modules.activity import service as activity
    from app.modules.sales.pipeline import OPEN_STAGES
    stale = int((await activity.feed_rule()).get("stale_deal_days") or 14)
    q = {**scope_filter(user), "stage": {"$in": list(OPEN_STAGES)}}
    n = await db.opportunities.count_documents(q)
    quiet = await db.opportunities.count_documents({**q, "updated_at": {"$lt": now() - timedelta(days=stale)}})
    return {"count": n, "sub": f"{quiet} gone quiet" if quiet else "all moving", "tone": "amber" if quiet else None,
            "link": "/sales?all=1"}


@section("team_open_quotes", "Open quotations", "figure", "sales",
         help="Quotations a customer can still accept: draft, waiting for approval, approved or sent",
         keywords=("quote", "quotes", "quotation", "team"))
async def team_open_quotes(user: dict, day: date):
    from app.modules.sales.quotations import REPORT_OPEN
    q = {**scope_filter(user), "status": {"$in": list(REPORT_OPEN)}}
    n = await db.quotations.count_documents(q)
    pending = await db.quotations.count_documents({**q, "status": "pending_approval"})
    return {"count": n, "sub": f"{pending} waiting for approval", "link": f"/sales/quotations?status={','.join(REPORT_OPEN)}"}


@section("team_open_tickets", "Open service tickets", "figure", "service",
         help="Service tickets not yet resolved, with how many are past or near the SLA", keywords=("ticket", "sla", "service"))
async def team_open_tickets(user: dict, day: date):
    from app.modules.service import sla
    from app.modules.service.common import ticket_filter
    c = await sla.counts(ticket_filter(user))
    return {"count": c["open"], "sub": f"{c['breached']} past SLA, {c['at_risk']} at risk",
            "tone": "red" if c["breached"] else "amber" if c["at_risk"] else None, "link": "/service/tickets"}


@section("team_open_pos", "Open purchase orders", "figure", "purchasing",
         help="Purchase orders not yet fully received, with how many are past the supplier's date",
         keywords=("purchase order", "po", "supplier", "late po"))
async def team_open_pos(user: dict, day: date):
    from app.modules.dashboard.common import OPEN_PO
    q = {**scope_filter(user), "status": {"$in": OPEN_PO}}
    n = await db.purchase_orders.count_documents(q)
    late = await db.purchase_orders.count_documents({**q, "committed_date": {"$lt": day.isoformat()}})
    return {"count": n, "sub": f"{late} past supplier date" if late else "none late", "tone": "red" if late else None,
            "link": "/purchasing/orders"}


@section("team_open_orders", "Open customer orders", "figure", "logistics",
         help="Customer orders not yet delivered, with how many are past the date promised to the customer",
         keywords=("order", "orders", "delivery", "deliveries", "late order"))
async def team_open_orders(user: dict, day: date):
    from app.modules.dashboard.common import OPEN_SO
    q = {**scope_filter(user), "status": {"$in": OPEN_SO}}
    n = await db.sales_orders.count_documents(q)
    late = await db.sales_orders.count_documents({**q, "committed_date": {"$lt": day.isoformat()}})
    return {"count": n, "sub": f"{late} late" if late else "none late", "tone": "red" if late else None,
            "link": f"/logistics?status={','.join(OPEN_SO)}"}


@section("team_overdue_invoices", "Overdue sales invoices", "figure", "finance",
         help="Sales invoices still owed after their due date", keywords=("overdue", "invoice", "receivable", "collection"))
async def team_overdue_invoices(user: dict, day: date):
    from app.modules.finance import queries as books
    n, rows = await books.overdue_invoices(scope_filter(user), day.isoformat(), limit=1)
    sub_text = f"oldest due {_days(_late_by(day, rows[0]['due_date']))}" if rows else "none overdue"
    link = "/finance/sales-invoices?status=overdue"
    # P28 (FLOW4-10): Treasury lists one business at a time, so over several businesses the figure says where the count
    # sits and the link opens the business with the most, so the list is never shorter than the number without saying so
    per = [(r["_id"], r["n"]) async for r in db.invoices.aggregate([
        {"$match": books.overdue_filter(scope_filter(user), day.isoformat())},
        {"$group": {"_id": "$company_id", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}])]
    if len(per) > 1:
        names = {c["_id"]: c.get("country") or c["_id"] async for c in db.companies.find({}, {"country": 1})}
        sub_text += "; " + ", ".join(f"{names.get(cid, cid)} {k}" for cid, k in per)
        link += f"&company={per[0][0]}"
    return {"count": n, "sub": sub_text, "tone": "red" if n else None, "link": link}


# ---------- needs: the department's issues, one record each ----------

@section("late_pos", "Late purchase orders", "needs", "purchasing",
         help="Purchase orders past the date the supplier promised", keywords=("late po", "supplier delay", "late purchase"))
async def late_pos(user: dict, day: date):
    from app.modules.dashboard.common import OPEN_PO
    rows = [p async for p in db.purchase_orders.find(
        {**scope_filter(user), "status": {"$in": OPEN_PO}, "committed_date": {"$lt": day.isoformat()}},
        {"number": 1, "supplier_name": 1, "committed_date": 1}).sort("committed_date", 1).limit(3)]
    out = []
    for p in rows:
        late, link = _late_by(day, p["committed_date"]), f"/purchasing/orders/{p['_id']}"
        out.append({"key": f"po:{p['_id']}", "title": f"{p['number']} from {p.get('supplier_name') or 'the supplier'} is late",
                    "detail": f"The supplier promised it {_days(late)}. Chase them before it delays a customer order.",
                    "link": link, "urgency": 0 if late >= URGENT_DAYS else 2,
                    "source": _src("purchase_order", p["_id"], p["number"], link)})
    return out


@section("late_orders", "Late customer orders", "needs", "logistics",
         help="Customer orders past the date promised to the customer", keywords=("late order", "late delivery", "delay"))
async def late_orders(user: dict, day: date):
    from app.modules.dashboard.common import OPEN_SO
    rows = [s async for s in db.sales_orders.find(
        {**scope_filter(user), "status": {"$in": OPEN_SO}, "committed_date": {"$lt": day.isoformat()}},
        {"number": 1, "customer_name": 1, "committed_date": 1}).sort("committed_date", 1).limit(3)]
    out = []
    for s in rows:
        late, link = _late_by(day, s["committed_date"]), f"/logistics/orders/{s['_id']}"
        out.append({"key": f"so:{s['_id']}", "title": f"Order {s['number']} for {s.get('customer_name') or 'a customer'} is late",
                    "detail": f"It was promised for {_days(late)}. Check what is holding it and update the customer.",
                    "link": link, "urgency": 0 if late >= URGENT_DAYS else 2,
                    "source": _src("sales_order", s["_id"], s["number"], link)})
    return out


@section("tickets_past_sla", "Tickets past the SLA", "needs", "service",
         help="Open service tickets whose response or resolution time has passed", keywords=("sla", "breach", "ticket"))
async def tickets_past_sla(user: dict, day: date):
    from app.modules.service import sla
    from app.modules.service.common import ticket_filter
    rows = [(t, s) for t, s in await sla.open_states(ticket_filter(user)) if s["state"] == "breached"]
    rows.sort(key=lambda r: r[1]["minutes_left"] if r[1]["minutes_left"] is not None else 0)
    out = []
    for t, _s in rows[:3]:
        label, link = t.get("number") or "Ticket", f"/service/tickets/{t['_id']}"
        who = (t.get("assigned_to") or {}).get("name")
        out.append({"key": f"ticket:{t['_id']}", "title": f"{label} for {t.get('customer_name') or 'a customer'} is past the SLA",
                    "detail": f"{who} has it." if who else "Nobody is assigned yet.",
                    "link": link, "urgency": 0, "source": _src("ticket", t["_id"], label, link)})
    return {"items": out, "more_link": "/service/tickets?sla=breached"}


@section("overdue_invoices", "Overdue invoices", "needs", "finance",
         help="Sales invoices still owed after their due date, oldest first", keywords=("overdue", "unpaid", "collection"))
async def overdue_invoices(user: dict, day: date):
    from app.modules.finance import queries as books
    _n_all, rows = await books.overdue_invoices(scope_filter(user), day.isoformat(), limit=3)
    out = []
    for i in rows:
        late, link = _late_by(day, i["due_date"]), f"/finance/sales-invoices/{i['_id']}"
        label = i.get("number") or "Invoice"
        out.append({"key": f"invoice:{i['_id']}", "title": f"{label} for {i.get('customer_name') or 'a customer'} is overdue",
                    "detail": f"{_money(i.get('balance_minor'), i.get('currency'))} still owed, due {_days(late)}.",
                    "link": link, "urgency": 0 if late >= 30 else 2, "source": _src("invoice", i["_id"], label, link)})
    return {"items": out, "more_link": "/finance/sales-invoices?status=overdue"}


async def _team_ids(user: dict) -> list[str]:
    return [p["id"] for p in await team.members(user, await team.managed_departments(user))]


@section("quiet_deals", "Quiet deals", "needs", "sales",
         help="Your team's open deals nobody has changed for a while", keywords=("quiet", "stale", "stalled deal"))
async def quiet_deals(user: dict, day: date):
    from app.modules.activity import service as activity
    from app.modules.sales.pipeline import OPEN_STAGES
    ids = await _team_ids(user)
    if not ids:
        return None
    stale = int((await activity.feed_rule()).get("stale_deal_days") or 14)
    t = now()
    rows = [o async for o in db.opportunities.find(
        {**scope_filter(user), "owner.id": {"$in": ids}, "stage": {"$in": list(OPEN_STAGES)},
         "updated_at": {"$lt": t - timedelta(days=stale)}},
        {"title": 1, "number": 1, "customer_name": 1, "owner": 1, "updated_at": 1}).sort("updated_at", 1).limit(3)]
    out = []
    for o in rows:
        quiet = (t - _aware(o["updated_at"])).days
        label, link = o.get("title") or o.get("number") or "Deal", f"/sales?deal={o['_id']}"
        owner = (o.get("owner") or {}).get("name") or "Nobody"
        out.append({"key": f"deal:{o['_id']}", "title": f"{label} ({o.get('customer_name') or 'no customer'}) has gone quiet",
                    "detail": f"{owner}'s deal, no change for {quiet} days.", "link": link, "urgency": 3,
                    "source": _src("opportunity", o["_id"], label, link)})
    return out


@section("quotes_not_sent", "Approved quotations not sent", "needs", "sales",
         help="Your team's approved quotations that have not gone to the customer yet", keywords=("quote", "not sent", "approved"))
async def quotes_not_sent(user: dict, day: date):
    ids = await _team_ids(user)
    if not ids:
        return None
    q = {**scope_filter(user), "status": "approved", "created_by.id": {"$in": ids}}
    rows = [x async for x in db.quotations.find(q, {"number": 1, "customer_name": 1, "created_by": 1, "updated_at": 1})
            .sort("updated_at", 1).limit(3)]
    t = now()
    out = []
    for x in rows:
        link = f"/sales/quotations/{x['_id']}"
        waited = (t - _aware(x["updated_at"])).days if x.get("updated_at") else 0
        who = (x.get("created_by") or {}).get("name") or "Someone"
        out.append({"key": f"quote:{x['_id']}", "title": f"{x['number']} for {x.get('customer_name') or 'a customer'} is approved but not sent",
                    "detail": f"{who} prepared it. Approved {_days(waited)}.", "link": link, "urgency": 2,
                    "source": _src("quotation", x["_id"], x["number"], link)})
    return {"items": out, "more_link": "/sales/quotations?status=approved"}


# ---------- lists: team KPIs and workload ----------

def _pct(v) -> str:
    return f"{round(v)}%" if v is not None else "no data"


@section("team_kpis", "Team KPIs vs target", "list", "kpi",
         help="This month's team figures against their targets, from Scoreboard", keywords=("kpi", "target", "scoreboard", "team"))
async def team_kpis(user: dict, day: date):
    from app.modules.kpi.metrics import kpi_targets_for
    from app.modules.kpi.router import department_dashboard
    depts = await team.managed_departments(user)
    if not depts:
        return None
    dept = depts[0]  # each seeded head runs one department; the rule could give a role several
    d = await department_dashboard(user, None, None, dept)
    base, eng = await kpi_targets_for([]), await kpi_targets_for(["service_engineer"])
    pace = day.day / calendar.monthrange(day.year, day.month)[1] * 100  # how far through the month we are
    items = []
    s = d.get("sales") or {}
    if s.get("target_php_minor"):
        att = s.get("attainment_pct") or 0
        items.append({"key": "sales", "title": "Bookings this month",
                      "detail": f"{_money(s.get('po_php_minor'), 'PHP')} of {_money(s['target_php_minor'], 'PHP')} target",
                      "badge": _pct(att), "tone": "green" if att >= pace else "amber", "link": "/kpi"})
    sv = d.get("service") or {}
    if sv.get("engineers"):
        items.append({"key": "tickets", "title": "Tickets resolved",
                      "detail": f"{sv['resolved']} of {_n(sv['tickets'], 'ticket')} opened this month",
                      "badge": f"{sv['resolved']}/{sv['tickets']}", "tone": "blue", "link": "/kpi/performance"})
        for key, title, unit in (("response_minutes", "Response time", "minutes"), ("resolution_hours", "Resolution time", "hours")):
            v, tg = sv.get(key), eng.get(key)
            if v is None or tg is None:
                continue
            items.append({"key": key, "title": title, "detail": f"{v} {unit} on average, target {tg} {unit} or less",
                          "badge": "On target" if v <= tg else "Over target", "tone": "green" if v <= tg else "red",
                          "link": "/kpi/performance"})
    pp = d.get("people") or {}
    for key, title, what in (("attendance_rate_pct", "Attendance", "present"), ("task_completion_pct", "Tasks done", "done")):
        v, tg = pp.get(key), base.get(key)
        if v is None or tg is None or (key == "attendance_rate_pct" and not pp.get("has_attendance")):
            continue
        items.append({"key": key, "title": title, "detail": f"{_pct(v)} {what}, target {tg}%",
                      "badge": "On target" if v >= tg else "Below target", "tone": "green" if v >= tg else "amber",
                      "link": "/kpi/performance"})
    return {"items": items, "department": dept, "empty": f"No {dept} figures yet this month.",
            "more_link": "/kpi", "more_label": "Open Scoreboard"}


@section("team_workload", "Team workload", "list", "comms",
         help="Open tasks, jobs and deals per person in the department you head", keywords=("workload", "team", "who has what"))
async def team_workload(user: dict, day: date):
    depts = await team.managed_departments(user)
    if not depts:
        return None
    link_kpi = await can(user, "kpi", "view")
    items = []
    for r in await team.workload(user, depts):
        parts = [_n(r["tasks"], "open task")]
        if r["jobs"] or r["group"] == "service":
            parts.append(_n(r["jobs"], "open job"))
        if r["deals"] or r["group"] == "sales":
            parts.append(_n(r["deals"], "open deal"))
        items.append({"key": f"user:{r['id']}", "title": r["name"] or "Unnamed", "detail": " · ".join(parts),
                      "badge": f"{r['tasks_overdue']} late" if r["tasks_overdue"] else None,
                      "tone": "red" if r["tasks_overdue"] else None,
                      "link": f"/kpi/people/{r['id']}" if link_kpi else None})
    return {"items": items, "departments": depts, "empty": "Nobody in your department yet."}


# ---------- the screens ----------

def _screen(dept: str, figures: list[str], needs: list[str], extra: list) -> dict:
    return {
        "title": "Your department today",
        "intro": f"{dept}: the team's numbers, what is late and who has what.",
        "figures": figures[:3] + ["waiting_on_me"],
        "needs": needs + ["approvals_waiting"],
        "lists": ["team_kpis", "team_workload"],
        "shortcuts": extra + [shortcut("approvals", "Sign-off Desk", "approvals", link="/approvals"),
                              shortcut("search", "Search", None, do="search")],
    }


register_screen(("sales_manager",), _screen(
    "Sales", ["team_open_deals", "team_open_quotes", "my_open_tasks"], ["quiet_deals", "quotes_not_sent"],
    [shortcut("pipeline", "Pipeline", "sales", link="/sales?all=1"),
     shortcut("new_quote", "New quote", "sales", "create", link="/sales/quotations/new"),
     shortcut("scoreboard", "Scoreboard", "kpi", link="/kpi")]), priority=10)

register_screen(("service_manager",), _screen(
    "Service", ["team_open_tickets", "my_open_tasks"], ["tickets_past_sla"],
    [shortcut("dispatch", "Dispatch map", "service", link="/service/map"),
     shortcut("tickets", "Tickets", "service", link="/service/tickets")]), priority=10)

register_screen(("purchasing_manager",), _screen(
    "Purchasing", ["team_open_pos", "my_open_tasks"], ["late_pos"],
    [shortcut("purchase_orders", "Purchase orders", "purchasing", link="/purchasing/orders"),
     shortcut("suppliers", "Suppliers", "purchasing", link="/purchasing/suppliers")]), priority=10)

register_screen(("logistics_manager",), _screen(
    "Logistics", ["team_open_orders", "my_open_tasks"], ["late_orders"],
    [shortcut("orders", "Customer orders", "logistics", link="/logistics"),
     shortcut("shipments", "Shipments", "logistics", link="/logistics/shipments")]), priority=10)

register_screen(("finance_manager",), _screen(
    "Finance", ["team_overdue_invoices", "my_open_tasks"], ["overdue_invoices"],
    [shortcut("invoices", "Sales invoices", "finance", link="/finance/sales-invoices"),
     shortcut("receipts", "Receipts", "finance", link="/finance/receipts")]), priority=10)
