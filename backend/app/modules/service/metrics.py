"""SVC-07 repair KPIs: response and resolution times, repair hours, first-time fix rate, repeat failures, SLA
performance and jobs per engineer over a date range. Tickets count by `created_at` in the range; repair hours and
jobs by the report's repair end in the range."""

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.rbac import require
from app.modules.common import ensure_company, pct
from app.modules.service.common import is_manager, ticket_filter
from app.modules.service.rules import DEFAULT_REPAIR, DEFAULT_SLA
from app.modules.service.sla import clock, ensure_sla
from app.modules.service.workorders import TZ, utc
from app.rules import get

router = APIRouter()

register(Dataset("service_tickets", "Service tickets", "tickets", "service",
                 [("number", "No."), ("created_at", "Created", "date"), ("customer_name", "Customer"),
                  ("serial_no", "Serial"), ("subject", "Subject"), ("priority", "Priority"), ("status", "Status"),
                  ("source", "Source"), ("assigned_to.name", "Engineer"), ("first_response_at", "First response", "date"),
                  ("resolved_at", "Resolved", "date"), ("first_time_fix", "First-time fix"),
                  ("reopen_count", "Reopened"), ("sla.resolution_due_at", "Resolution due", "date"),
                  ("sla.breached", "SLA breached")],
                 scoped=True, sort=[("created_at", -1)], base_filter={"source": {"$ne": "history"}},
                 user_filter=lambda u: {} if is_manager(u) else {"assigned_to.id": u["_id"]}))


def _avg(xs: list[float], nd: int = 1) -> float | None:
    return round(sum(xs) / len(xs), nd) if xs else None


def _workdays(start: date, end: date) -> int:
    return max(1, sum((start + timedelta(days=i)).weekday() < 5 for i in range((end - start).days + 1)))


def _bucket() -> dict:
    return {"tickets": 0, "resolved": 0, "response": [], "resolution": [], "repair": [], "ftf": [], "jobs": 0}


def _summarise(b: dict, days: int) -> dict:
    return {"tickets": b["tickets"], "resolved": b["resolved"], "response_minutes": _avg(b["response"], 0),
            "resolution_hours": _avg(b["resolution"]), "repair_hours": _avg(b["repair"], 2),
            "first_time_fix_pct": pct(sum(b["ftf"]), len(b["ftf"])), "jobs_completed": b["jobs"],
            "jobs_per_day": round(b["jobs"] / days, 2)}


async def repeat_failures(scope: dict, start: datetime, end: datetime, window_days: int) -> list[dict]:
    """A repeat is a ticket on a serial created within `window_days` after an earlier ticket on it was resolved."""
    serials = await db.tickets.distinct("serial_no", {**scope, "created_at": {"$gte": start, "$lt": end},
                                                      "serial_no": {"$nin": [None, ""]}})
    by_serial: dict[str, list[dict]] = {s: [] for s in serials}
    # one query for every serial (was one per serial: hundreds of round trips on the CEO view, PLT-09)
    async for t in db.tickets.find({"serial_no": {"$in": serials}, "created_at": {"$lt": end},
                                    "status": {"$ne": "cancelled"}},
                                   {"serial_no": 1, "number": 1, "created_at": 1, "resolved_at": 1, "customer_name": 1,
                                    "machine": 1}).sort("created_at", 1):
        by_serial[t["serial_no"]].append(t)
    found = []
    for serial in serials:
        rows = by_serial[serial]
        repeats, involved, earlier = 0, [], []
        for i, t in enumerate(rows):
            if t["created_at"] < start:
                continue
            prev = [p for p in rows[:i] if p.get("resolved_at") and p["resolved_at"] <= t["created_at"]
                    and t["created_at"] - p["resolved_at"] <= timedelta(days=window_days)]
            if prev:
                repeats += 1
                earlier.append(prev[-1].get("number"))
                for x in (prev[-1], t):
                    if x.get("number") not in involved:
                        involved.append(x.get("number"))
        if repeats:
            found.append((serial, rows, repeats, involved, earlier))
    models: dict[str, str | None] = {}
    if found:
        async for e in db.installed_equipment.find({"serial_no": {"$in": [f[0] for f in found]}},
                                                   {"serial_no": 1, "model": 1}):
            models.setdefault(e["serial_no"], e.get("model"))  # first match, as find_one gave
    out = [{"serial_no": serial, "customer_name": rows[-1].get("customer_name"),
            "model": models.get(serial) or (rows[-1].get("machine") or {}).get("model"),
            "count": repeats, "ticket_numbers": involved, "earlier_numbers": earlier}
           for serial, rows, repeats, involved, earlier in found]
    return sorted(out, key=lambda r: -r["count"])


@router.get("/metrics")
async def metrics(user: dict = Depends(require("service")), from_: date | None = Query(None, alias="from"),
                  to: date | None = None, company_id: str | None = None):
    end_d = to or local_today()
    start_d = from_ or (end_d - timedelta(days=29))
    if start_d > end_d:
        raise HTTPException(400, "The start date must be on or before the end date")
    if (end_d - start_d).days > 731:
        raise HTTPException(400, "Pick a range of up to two years")
    start, end = utc(datetime.combine(start_d, time.min)), utc(datetime.combine(end_d + timedelta(days=1), time.min))
    scope = ticket_filter(user)
    if company_id:
        ensure_company(user, company_id)
        scope["company_id"] = company_id
    cfg = await get("service_sla", DEFAULT_SLA)
    warn = float(cfg.get("warn_at_pct", 75))
    policy = await get("repair_policy", DEFAULT_REPAIR)
    days = _workdays(start_d, min(end_d, local_today()) if start_d <= local_today() else end_d)
    total, by_eng = _bucket(), {}
    breaches = met = closed = 0
    rscope = {k: v for k, v in scope.items() if k != "assigned_to.id"} if is_manager(user) else scope
    reps = await repeat_failures(rscope, start, end, int(policy.get("repeat_failure_days", 30)))
    # SVC-05: a fix that failed again soon after is not a first-time fix, whatever the ticket's own flag says
    refailed = {n for r in reps for n in r["earlier_numbers"]}
    # same population as KPI-06 (kpi/metrics.ticket_rows): every non-cancelled ticket, imported history included;
    # history tickets predate the SLA clocks, so they count for response and resolution but not for SLA figures
    async for t in db.tickets.find({**scope, "created_at": {"$gte": start, "$lt": end},
                                    "status": {"$ne": "cancelled"}}, {"events": 0, "notes": 0, "ai": 0}):
        eng = t.get("assigned_to") or None
        buckets = [total] + ([by_eng.setdefault(eng["id"], {"name": eng.get("name"), **_bucket()})] if eng else [])
        history = t.get("source") == "history"
        breached = late = False
        if not history:
            state = clock(t, await ensure_sla(t), datetime.now(TZ), warn)
            breached = state["state"] == "breached" or bool((t.get("sla") or {}).get("breached"))
        for b in buckets:
            b["tickets"] += 1
            if t.get("first_response_at"):
                b["response"].append((t["first_response_at"] - t["created_at"]).total_seconds() / 60)
            if t.get("resolved_at") or t.get("status") in ("resolved", "closed"):  # as KPI-06 counts it
                b["resolved"] += 1
            if t.get("resolved_at"):
                b["resolution"].append((t["resolved_at"] - t["created_at"]).total_seconds() / 3600)
            if t.get("first_time_fix") is not None and t.get("resolved_at"):
                b["ftf"].append(bool(t["first_time_fix"]) and t.get("number") not in refailed)
        if t.get("resolved_at") and not history:
            # a resolved ticket met its SLA when both clocks were beaten (the live clock stops at resolution)
            sla = await ensure_sla(t)
            late = bool((sla.get("resolution_due_at") and t["resolved_at"] > sla["resolution_due_at"]) or
                        (sla.get("response_due_at") and t.get("first_response_at")
                         and t["first_response_at"] > sla["response_due_at"]))
        if not history and (t.get("resolved_at") or breached or late):
            # SVC-05: one population for "met" and "breaches": tickets that were decided (resolved) or already
            # breached; an open ticket still inside its window is neither met nor breached yet
            bad = breached or late
            breaches += bad
            closed += 1
            met += not bad
    rf = {**scope}
    if not is_manager(user):
        rf = {k: v for k, v in scope.items() if k != "assigned_to.id"}
        rf["engineer.id"] = user["_id"]
    async for r in db.service_reports.find({**rf, "repair_end": {"$gte": start, "$lt": end}},
                                           {"engineer": 1, "duration_minutes": 1}):
        eng = r.get("engineer") or {}
        b = by_eng.setdefault(eng["id"], {"name": eng.get("name"), **_bucket()}) if eng.get("id") else None
        for x in (total, b) if b else (total,):
            x["repair"].append((r.get("duration_minutes") or 0) / 60)
            x["jobs"] += 1
    summary = _summarise(total, days)
    summary.update(repeat_failures=sum(r["count"] for r in reps), sla_breaches=breaches,
                   sla_met_pct=pct(met, closed))
    engineers = sorted(({"user_id": k, "name": b["name"], **_summarise(b, days)} for k, b in by_eng.items()),
                       key=lambda e: (-e["jobs_completed"], -e["tickets"], e["name"] or ""))
    return {"from": start_d.isoformat(), "to": end_d.isoformat(), "working_days": days, "summary": summary,
            "by_engineer": engineers, "repeat_failures": reps}
