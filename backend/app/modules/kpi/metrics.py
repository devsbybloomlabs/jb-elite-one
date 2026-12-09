"""KPI measurements (KPI-01/02/03/06). Every figure is gathered per (company, person) so the same facts roll up to a
person, a department and a company without drifting apart. Money is in PHP minor units at today's BSP rate (the
same basis as SAL-12), so companies in four currencies can be compared.

Sources: visits, opportunities (RFQs), quotations, sales_orders (POs, `deal.rep` and `deal.type`), invoices (revenue:
issued invoices net of tax by issue date, credited to the order's rep), journal_entries (COGS: the `delivery` entries'
5000 lines by entry date), tickets (engineers; P6 service tickets plug into `ticket_rows`), attendance (HR),
comms tasks."""

from collections import defaultdict
from datetime import date, timedelta

from app.core.db import db
from app.core.rbac import can
from app.modules.common import pct, PhpConverter
from app.core.dates import local_midnight, period_range, utc_midnight
from app.modules.field.common import DEFAULT_TARGETS
from app.modules.finance import queries as books
from app.modules.kpi.rules import DEFAULT_KPI_TARGETS, LOWER_IS_BETTER
from app.rules import get
from app.rules.authority import DEFAULT_DEPT_HEADS

SALES_ROLES = {"sales_rep", "sales_manager"}
SERVICE_ROLES = {"service_engineer", "service_manager"}
INVOICED = ["issued", "partially_paid", "paid"]
SALES_KEYS = ("visits", "rfqs", "quotes", "quotes_won", "quotes_lost", "pos", "po_php_minor", "worked_php_minor",
              "windfall_php_minor", "revenue_php_minor", "cogs_php_minor")






def parse_period(period: str | None) -> dict:
    start, end, months, label = period_range(period)
    return {"start": start, "end": end, "months": months, "label": label,
            "last_day": (date.fromisoformat(end) - timedelta(days=1)).isoformat()}


MIN_YEAR, MAX_YEAR = 2000, 2100


def check_period(period: str | None) -> dict:
    """parse_period for a period a caller asked for: also keeps the year in a sane range, with readable errors."""
    if period and period.strip()[:4].isdigit() and not MIN_YEAR <= int(period.strip()[:4]) <= MAX_YEAR:
        raise ValueError(f"period must be between {MIN_YEAR} and {MAX_YEAR}")
    try:
        return parse_period(period)
    except (ValueError, OverflowError):
        raise ValueError("period must look like 2026-11, 2026-Q4 or 2026")


def month_periods(label: str, n: int = 6) -> list[str]:
    """The n months ending with the period's last month (trend lines)."""
    p = parse_period(label)
    d = date.fromisoformat(p["last_day"]).replace(day=1)
    out = []
    for _ in range(n):
        out.append(f"{d.year}-{d.month:02d}")
        d = (d - timedelta(days=1)).replace(day=1)
    return out[::-1]


def role_group(user: dict) -> str:
    roles = set(user.get("role_ids") or [])
    if roles & SALES_ROLES:
        return "sales"
    if roles & SERVICE_ROLES:
        return "service"
    return "staff"


def home_company(user: dict) -> str | None:
    cos = [c for c in user.get("company_ids") or [] if c != "*"]
    return cos[0] if cos else None


# ---------- who a viewer may see ----------

async def visible_departments(user: dict) -> list[str] | None:
    """None = every department. Department heads with only KPI view see their own department(s) (KPI-01)."""
    if await can(user, "kpi", "approve") or "hr_officer" in (user.get("role_ids") or []):
        return None
    heads = await get("department_heads", DEFAULT_DEPT_HEADS) or {}
    mine = [d for d, role in heads.items() if role in (user.get("role_ids") or [])]
    return mine or [user.get("department") or "Unassigned"]


async def people(user: dict, company_id: str | None = None, department: str | None = None) -> list[dict]:
    """Active people the viewer may see, with their department (HR record first, then the user's own)."""
    q = {"active": True, "role_ids": {"$nin": ["super_admin"], "$ne": []}}
    viewer_cos = user.get("company_ids") or []
    if company_id:
        q["company_ids"] = company_id
    elif "*" not in viewer_cos:
        q["company_ids"] = {"$in": viewer_cos}
    users = [u async for u in db.users.find(q, {"name": 1, "email": 1, "role_ids": 1, "company_ids": 1,
                                                "department": 1}).sort("name", 1)]
    emps = {e["user_id"]: e async for e in db.employees.find({"user_id": {"$in": [u["_id"] for u in users]}},
                                                             {"user_id": 1, "department": 1, "position": 1,
                                                              "employee_no": 1})}
    allowed = await visible_departments(user)
    rows = []
    for u in users:
        e = emps.get(u["_id"]) or {}
        dept = e.get("department") or u.get("department") or "Unassigned"
        if allowed is not None and dept not in allowed and u["_id"] != user["_id"]:
            continue
        if department and dept != department:
            continue
        rows.append({"id": u["_id"], "name": u.get("name"), "email": u.get("email"), "department": dept,
                     "position": e.get("position"), "employee_no": e.get("employee_no"),
                     "company_id": home_company(u), "roles": u.get("role_ids") or [], "group": role_group(u)})
    return rows


def company_filter(company_ids: list[str] | None, field: str = "company_id") -> dict:
    return {field: {"$in": company_ids}} if company_ids is not None else {}


# ---------- sales facts (KPI-01/02/03) ----------

async def so_reps(so_ids: list[str]) -> dict[str, str | None]:
    return {s["_id"]: ((s.get("deal") or {}).get("rep") or {}).get("id")
            async for s in db.sales_orders.find({"_id": {"$in": list(so_ids)}}, {"deal.rep.id": 1})}


async def sales_facts(start: str, end: str, company_ids: list[str] | None) -> dict[tuple, dict]:
    """{(company_id, rep_id or None): {visits, rfqs, quotes, ..., revenue_php_minor, cogs_php_minor}}."""
    facts: dict[tuple, dict] = defaultdict(lambda: dict.fromkeys(SALES_KEYS, 0))
    php = PhpConverter()
    cf = company_filter(company_ids)
    async for r in db.visits.aggregate([
            {"$match": {**cf, "status": {"$in": ["checked_in", "completed"]},
                        "checkin.at": {"$gte": utc_midnight(start), "$lt": utc_midnight(end)}}},
            {"$group": {"_id": {"c": "$company_id", "r": "$rep.id"}, "n": {"$sum": 1}}}]):
        facts[(r["_id"]["c"], r["_id"].get("r"))]["visits"] += r["n"]
    async for r in db.opportunities.aggregate([
            {"$match": {**cf, "rfq": {"$ne": None}, "rfq.received_at": {"$gte": start, "$lt": end}}},
            {"$group": {"_id": {"c": "$company_id", "r": "$owner.id"}, "n": {"$sum": 1}}}]):
        facts[(r["_id"]["c"], r["_id"].get("r"))]["rfqs"] += r["n"]
    async for r in db.quotations.aggregate([
            {"$match": {**cf, "sent_at": {"$gte": utc_midnight(start), "$lt": utc_midnight(end)}}},
            {"$group": {"_id": {"c": "$company_id", "r": "$created_by.id"}, "n": {"$sum": 1},
                        "won": {"$sum": {"$cond": [{"$eq": ["$status", "accepted"]}, 1, 0]}},
                        "lost": {"$sum": {"$cond": [{"$eq": ["$status", "lost"]}, 1, 0]}}}}]):
        f = facts[(r["_id"]["c"], r["_id"].get("r"))]
        f["quotes"] += r["n"]
        f["quotes_won"] += r["won"]
        f["quotes_lost"] += r["lost"]
    async for r in db.sales_orders.aggregate([
            {"$match": {**cf, "status": {"$ne": "cancelled"}, "po_date": {"$gte": start, "$lt": end}}},
            {"$group": {"_id": {"c": "$company_id", "r": "$deal.rep.id", "cur": "$currency", "t": "$deal.type"},
                        "n": {"$sum": 1}, "v": {"$sum": "$total_minor"}}}]):
        f = facts[(r["_id"]["c"], r["_id"].get("r"))]
        v = await php(r["v"], r["_id"].get("cur"))
        f["pos"] += r["n"]
        f["po_php_minor"] += v
        f["windfall_php_minor" if r["_id"].get("t") == "windfall" else "worked_php_minor"] += v
    inv_rows = [r async for r in db.invoices.aggregate([
        {"$match": {**cf, "status": {"$in": INVOICED}, "issue_date": {"$gte": start, "$lt": end}}},
        {"$group": {"_id": {"c": "$company_id", "so": "$so_id", "cur": "$currency"}, "v": {"$sum": "$subtotal_minor"}}}])]
    cogs_rows = await books.delivery_cogs(cf, start, end)
    reps = await so_reps({r["_id"].get("so") for r in inv_rows + cogs_rows if r["_id"].get("so")})
    for r in inv_rows:
        facts[(r["_id"]["c"], reps.get(r["_id"].get("so")))]["revenue_php_minor"] += await php(r["v"], r["_id"].get("cur"))
    for r in cogs_rows:
        facts[(r["_id"]["c"], reps.get(r["_id"].get("so")))]["cogs_php_minor"] += await php(r["v"], r["_id"].get("cur"))
    return facts


def finish_sales(f: dict) -> dict:
    """Derived rates on a summed fact row: GP, margin, win rate and the funnel conversions."""
    d = dict(f)
    d["gp_php_minor"] = d["revenue_php_minor"] - d["cogs_php_minor"]
    d["gp_margin_pct"] = pct(d["gp_php_minor"], d["revenue_php_minor"])
    decided = d["quotes_won"] + d["quotes_lost"]
    d["quote_win_rate_pct"] = pct(d["quotes_won"], decided)
    d["conversion"] = {"visit_to_rfq_pct": pct(d["rfqs"], d["visits"]), "rfq_to_quote_pct": pct(d["quotes"], d["rfqs"]),
                       "quote_to_po_pct": pct(d["pos"], d["quotes"]),
                       "po_to_revenue_pct": pct(d["revenue_php_minor"], d["po_php_minor"]),
                       "revenue_to_gp_pct": d["gp_margin_pct"]}
    return d


CONVERSION_DEFINITIONS = {
    "visit_to_rfq_pct": "Visits checked in during the period that raised at least one quotation request, out of all those visits",
    "rfq_to_quote_pct": "Quotation requests received in the period that have been quoted, out of all those requests",
    "quote_to_po_pct": "Of those quoted requests, the share that became a customer PO",
    "quote_win_rate_pct": "Quotations sent in the period that were accepted, out of those accepted or lost",
}


async def cohort_conversion(start: str, end: str, company_ids: list[str] | None) -> dict:
    """SVC-04: the one funnel conversion, as cohorts so every ratio is bounded by 100% (each numerator is a subset of
    its denominator: distinct visits and opportunities), unlike raw activity counts where quotes made without an RFQ
    inflate it. Scoreboard (/kpi/funnel) and Command Deck both read this. `end` is exclusive."""
    cf = company_filter(company_ids)
    visits = with_rfq = 0
    async for v in db.visits.find({**cf, "status": {"$in": ["checked_in", "completed"]},
                                   "checkin.at": {"$gte": utc_midnight(start), "$lt": utc_midnight(end)}},
                                  {"created_items.opportunity_ids": 1}):
        visits += 1
        with_rfq += bool(((v.get("created_items") or {}).get("opportunity_ids")))
    rfqs = quoted = won = 0
    async for o in db.opportunities.find({**cf, "rfq": {"$ne": None}, "rfq.received_at": {"$gte": start, "$lt": end}},
                                         {"stage": 1, "quotation_ids": 1, "sales_order_id": 1}):
        rfqs += 1
        is_won = o.get("stage") == "won" or bool(o.get("sales_order_id"))
        is_quoted = is_won or o.get("stage") == "quoted" or bool(o.get("quotation_ids"))
        quoted += is_quoted
        won += is_won and is_quoted
    return {"visits": visits, "visits_with_rfq": with_rfq, "rfqs": rfqs, "rfqs_quoted": quoted, "rfqs_won": won,
            "visit_to_rfq_pct": pct(with_rfq, visits), "rfq_to_quote_pct": pct(quoted, rfqs),
            "quote_to_po_pct": pct(won, quoted), "definitions": CONVERSION_DEFINITIONS}


def add(into: dict, f: dict, keys=SALES_KEYS):
    for k in keys:
        into[k] = into.get(k, 0) + (f.get(k) or 0)


def roll_up(facts: dict[tuple, dict], persons: list[dict], by: str, restrict: bool) -> list[dict]:
    """Sum facts by 'rep', 'department' or 'company'. restrict=True keeps only the listed people's rows
    (a department view); otherwise company rows also hold work nobody in the list owns ("Unassigned")."""
    pmap = {p["id"]: p for p in persons}
    groups: dict[str, dict] = {}
    for (co, rep), f in facts.items():
        p = pmap.get(rep)
        if restrict and not p:
            continue
        if by == "rep":
            if not p:
                continue
            key, label = p["id"], p["name"]
        elif by == "department":
            key = label = p["department"] if p else "Unassigned"
        else:
            key = label = co
        g = groups.setdefault(key, {"key": key, "label": label, **dict.fromkeys(SALES_KEYS, 0)})
        add(g, f)
    if by == "rep":  # people with nothing yet still show
        for p in persons:
            if p["group"] == "sales":
                groups.setdefault(p["id"], {"key": p["id"], "label": p["name"], **dict.fromkeys(SALES_KEYS, 0)})
        for g in groups.values():
            g["department"] = pmap[g["key"]]["department"]
            g["company_id"] = pmap[g["key"]]["company_id"]
    return sorted((finish_sales(g) for g in groups.values()), key=lambda g: (-g["po_php_minor"], g["label"] or ""))


# ---------- targets (KPI-02) ----------

async def sales_target(uid: str, months: int) -> int:
    tgt = {**DEFAULT_TARGETS, **(await get("sales_targets", DEFAULT_TARGETS) or {})}
    return int((tgt.get("by_user") or {}).get(uid, tgt["monthly_php_minor"])) * months


async def kpi_targets_for(roles: list[str]) -> dict:
    rule = await get("kpi_targets", DEFAULT_KPI_TARGETS) or DEFAULT_KPI_TARGETS
    out = dict(rule.get("*") or {})
    for r in roles:
        out.update(rule.get(r) or {})
    return out


def judge(metric: str, actual, target) -> dict:
    if actual is None or target is None:
        return {"metric": metric, "actual": actual, "target": target, "met": None}
    met = actual <= target if metric in LOWER_IS_BETTER else actual >= target
    return {"metric": metric, "actual": actual, "target": target, "met": met}


# ---------- engineers (KPI-06) ----------

async def ticket_rows(uids: list[str], start: str, end: str) -> list[dict]:
    """Seam for service work. P2 support `tickets` carry the engineer in `assigned_to` (or `engineer`) and the
    clock in `first_response_at` / `resolved_at`; P6 service tickets should be added here in the same shape."""
    rows = []
    async for t in db.tickets.find({"$or": [{"assigned_to.id": {"$in": uids}}, {"engineer.id": {"$in": uids}}],
                                    "status": {"$ne": "cancelled"},  # same population as /service/metrics
                                    "created_at": {"$gte": local_midnight(start), "$lt": local_midnight(end)}},
                                   {"assigned_to": 1, "engineer": 1, "created_at": 1, "first_response_at": 1,
                                    "resolved_at": 1, "status": 1, "company_id": 1}):
        who = (t.get("assigned_to") or t.get("engineer") or {}).get("id")
        resp = (t["first_response_at"] - t["created_at"]).total_seconds() if t.get("first_response_at") else None
        res = (t["resolved_at"] - t["created_at"]).total_seconds() if t.get("resolved_at") else None
        rows.append({"user_id": who, "company_id": t.get("company_id"), "response_s": resp, "resolution_s": res,
                     "resolved": bool(t.get("resolved_at")) or t.get("status") in ("resolved", "closed")})
    return rows


def engineer_summary(rows: list[dict]) -> dict:
    resp = [r["response_s"] for r in rows if r["response_s"] is not None]
    res = [r["resolution_s"] for r in rows if r["resolution_s"] is not None]
    return {"tickets": len(rows), "resolved": sum(1 for r in rows if r["resolved"]),
            "response_minutes": round(sum(resp) / len(resp) / 60, 1) if resp else None,
            "resolution_hours": round(sum(res) / len(res) / 3600, 1) if res else None,
            "resolution_rate_pct": pct(sum(1 for r in rows if r["resolved"]), len(rows))}


# ---------- everyone: attendance and tasks (KPI-06) ----------

async def attendance(uids: list[str], start: str, end: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    async for r in db.attendance.aggregate([
            {"$match": {"user_id": {"$in": uids}, "date": {"$gte": start, "$lt": end}}},
            {"$group": {"_id": "$user_id",
                        "present": {"$sum": {"$cond": [{"$in": ["$status", ["present", "late"]]}, 1, 0]}},
                        "absent": {"$sum": {"$cond": [{"$eq": ["$status", "absent"]}, 1, 0]}},
                        "late": {"$sum": {"$cond": [{"$or": [{"$eq": ["$status", "late"]},
                                                             {"$gt": ["$late_minutes", 0]}]}, 1, 0]}},
                        "late_minutes": {"$sum": {"$ifNull": ["$late_minutes", 0]}},
                        "leave": {"$sum": {"$cond": [{"$eq": ["$status", "leave"]}, 1, 0]}},
                        "hours": {"$sum": {"$ifNull": ["$hours", 0]}}}}]):
        worked = r["present"] + r["absent"]
        out[r["_id"]] = {"days_present": r["present"], "days_absent": r["absent"], "late_count": r["late"],
                         "late_minutes": r["late_minutes"], "leave_days": r["leave"], "hours": round(r["hours"], 1),
                         "attendance_rate_pct": pct(r["present"], worked)}
    return out


async def tasks(uids: list[str], start: str, end: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    async for r in db.tasks.aggregate([
            {"$match": {"assigned_to.id": {"$in": uids}, "created_at": {"$gte": utc_midnight(start), "$lt": utc_midnight(end)}}},
            {"$group": {"_id": "$assigned_to.id", "n": {"$sum": 1},
                        "done": {"$sum": {"$cond": [{"$eq": ["$status", "done"]}, 1, 0]}},
                        "on_time": {"$sum": {"$cond": [{"$and": [{"$eq": ["$status", "done"]},
                                                                 {"$lte": ["$done_at", "$due_at"]}]}, 1, 0]}}}}]):
        out[r["_id"]] = {"tasks": r["n"], "tasks_done": r["done"], "task_completion_pct": pct(r["done"], r["n"]),
                         "on_time_pct": pct(r["on_time"], r["done"])}
    return out


async def performance_rows(persons: list[dict], start: str, end: str, months: int) -> list[dict]:
    """KPI-06: per person, engineer clock (service people), attendance and task completion, judged against kpi_targets."""
    uids = [p["id"] for p in persons]
    att, tsk = await attendance(uids, start, end), await tasks(uids, start, end)
    tix = defaultdict(list)
    for r in await ticket_rows(uids, start, end):
        tix[r["user_id"]].append(r)
    rows = []
    for p in persons:
        a, t = att.get(p["id"]) or {}, tsk.get(p["id"]) or {}
        eng = engineer_summary(tix.get(p["id"], [])) if p["group"] == "service" else None
        tg = await kpi_targets_for(p["roles"])
        checks = [judge("attendance_rate_pct", a.get("attendance_rate_pct"), tg.get("attendance_rate_pct")),
                  judge("late_count_max", a.get("late_count") if a else None,
                        tg["late_count_max"] * months if "late_count_max" in tg else None),
                  judge("task_completion_pct", t.get("task_completion_pct"), tg.get("task_completion_pct"))]
        if eng:
            checks += [judge("tickets_per_month", eng["tickets"],
                             tg["tickets_per_month"] * months if "tickets_per_month" in tg else None),
                       judge("response_minutes", eng["response_minutes"], tg.get("response_minutes")),
                       judge("resolution_hours", eng["resolution_hours"], tg.get("resolution_hours"))]
        scored = [c for c in checks if c["met"] is not None]
        rows.append({**p, "attendance": a or None, "tasks": t or None, "engineer": eng, "checks": checks,
                     "score_pct": pct(sum(1 for c in scored if c["met"]), len(scored))})
    return rows
