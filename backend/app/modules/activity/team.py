"""Team views over the feed (P26F, Squadzip's ranking dashboard, Sales x Activity matrix, Report Grid and monitoring sheet).

Ranking and the monitoring sheet are for HR and team managers, scoped exactly like the Day check (`day_check_departments`
and the caller's companies). The Report Grid is for anyone who can see the posts (`svc.visible_filter`). Points per key
activity and the matrix split lines come from the PLACEHOLDER rule `activity_points`."""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app import rules
from app.core import audit
from app.core.auth import current_user
from app.core.dates import local_today
from app.core.db import db
from app.core.export import safe_text, to_csv, to_xlsx
from app.core.rbac import can
from app.modules.activity import service as svc
from app.modules.itinerary.service import day_bounds
from app.modules.common import pct
from app.rules import seed, validator

router = APIRouter(prefix="/activity", tags=["activity"])

# PLACEHOLDER until JB Elite says what a visit, a report, a quote or a PO is worth. Higher-value actions earn more
# points than visits (Squadzip's ranking). `activity_split` is the points per 30 days that count as high activity;
# `target_split_pct` is the target achievement that counts as high.
DEFAULT_POINTS = {"weights": {"story": 1, "report": 2, "visit": 3, "deal_update": 2, "task": 1, "quote": 5, "po": 10},
                  "activity_split": 40, "target_split_pct": 100}
GROUPS = {(False, False): "Underutilized", (True, False): "Ineffective hard workers",
          (True, True): "Quota achievers", (False, True): "Low effort, high achievers"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@validator("activity_points")
def _validate_points(value):
    if not isinstance(value, dict) or not isinstance(value.get("weights"), dict):
        raise ValueError("activity_points needs a weights object")
    for k in DEFAULT_POINTS["weights"]:
        w = value["weights"].get(k, 0)
        if not isinstance(w, (int, float)) or isinstance(w, bool) or not 0 <= w <= 1000:
            raise ValueError(f"weight {k} must be a number from 0 to 1000")
    for k in ("activity_split", "target_split_pct"):
        v = value.get(k, 1)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not 0 <= v <= 100000:
            raise ValueError(f"{k} must be a number")


async def seed_rules(db_):
    await seed(db_, "activity_points", DEFAULT_POINTS, category="activity", label="Activity points",
               description="P26F (Squadzip ranking): points per key activity, the points per 30 days that count as high "
                           "activity, and the target achievement (percent) that counts as high.", placeholder=True)


EXPORT_MODULES = ("hr", "sales", "service", "logistics", "finance", "purchasing", "kpi")


async def _file(user, rows, cols, title, fmt, name):
    """P27 (SEC3-13): like every other export, it needs the export permission on a module, is written to the audit trail with
    its row count, and neutralises formulas in the headers too (report template labels are admin-editable)."""
    if not any([await can(user, m, "export") for m in EXPORT_MODULES]):
        raise HTTPException(403, "You don't have export access")
    cols = [(c[0], safe_text(str(c[1])), *c[2:]) if isinstance(c, tuple) else {**c, "label": safe_text(str(c["label"]))} for c in cols]
    await audit.log(user, "data.exported", "export", name, meta={"format": fmt, "rows": len(rows), "via": "activity"})
    if fmt == "csv":
        return Response(to_csv(rows, cols), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    return Response(to_xlsx(rows, cols, title), media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


async def _team(user: dict, department: str | None = None) -> list[dict]:
    """People a manager may look at: Day check's scope, limited to people with an employee record."""
    from app.modules.itinerary import router as it  # late import: the Day check owns this scope
    scope = await it._day_check_scope(user)
    if scope is None:
        raise HTTPException(403, "Only HR and team managers can open this view")
    q: dict = {"kind": {"$ne": "customer"}, "active": {"$ne": False}, **scope}
    if department and "department" not in scope:
        q["department"] = department
    q["_id"] = {"$in": [u for u in await db.employees.distinct("user_id", {"status": {"$ne": "inactive"}}) if u]}
    return await db.users.find(q, {"name": 1, "department": 1, "company_ids": 1, "role_ids": 1}).sort("name", 1).to_list(2000)


@router.get("/ranking")
async def ranking(user: dict = Depends(current_user), days: int = Query(30, ge=1, le=366), department: str | None = None):
    """Points per person for the last `days` days, with the Sales x Activity matrix group of each."""
    return await _ranking(user, days, department)


async def _ranking(user: dict, days: int, department: str | None) -> dict:
    from app.modules.kpi import metrics as m  # late import: kpi owns sales facts and targets
    people = await _team(user, department)
    ids = [p["_id"] for p in people]
    rule = {**DEFAULT_POINTS, **(await rules.get("activity_points", DEFAULT_POINTS) or {})}
    w = {**DEFAULT_POINTS["weights"], **(rule.get("weights") or {})}
    today = local_today()
    first = today - timedelta(days=days - 1)
    since, until = day_bounds(first)[0], day_bounds(today)[1]
    counts: dict[str, dict] = {i: dict.fromkeys(w, 0) for i in ids}
    async for r in db.activity.aggregate([
            {"$match": {"actor.id": {"$in": ids}, "at": {"$gte": since, "$lt": until},
                        "kind": {"$in": ["story", "visit_checkin", "opp_stage", "task"]}}},
            {"$group": {"_id": {"a": "$actor.id", "k": "$kind", "r": {"$cond": [{"$ifNull": ["$report", False]}, 1, 0]}}, "n": {"$sum": 1}}}]):
        a, k, rep = r["_id"]["a"], r["_id"]["k"], r["_id"]["r"]
        # FLOW3-11: a visit is its check-in; the minutes post (`visit_report`) of the same visit is not a second visit
        key = {"story": "report" if rep else "story", "visit_checkin": "visit",
               "opp_stage": "deal_update", "task": "task"}[k]
        counts[a][key] += r["n"]
    cids = None if "*" in (user.get("company_ids") or []) else list(user.get("company_ids") or [])
    facts = await m.sales_facts(first.isoformat(), (today + timedelta(days=1)).isoformat(), cids)
    by_rep: dict[str, dict] = {}
    for (_, rep), f in facts.items():
        if rep in counts:
            agg = by_rep.setdefault(rep, {"quotes": 0, "pos": 0, "po_php_minor": 0})
            agg["quotes"] += f["quotes"]; agg["pos"] += f["pos"]; agg["po_php_minor"] += f["po_php_minor"]
    split = float(rule["activity_split"]) * days / 30
    rows = []
    for p in people:
        c, s = counts[p["_id"]], by_rep.get(p["_id"], {"quotes": 0, "pos": 0, "po_php_minor": 0})
        c["quote"], c["po"] = s["quotes"], s["pos"]
        points = round(sum(w[k] * c[k] for k in w), 1)
        target = int(await m.sales_target(p["_id"], 1) * days / 30) if "sales_rep" in (p.get("role_ids") or []) else None
        att = pct(s["po_php_minor"], target) if target else None
        group = GROUPS[(points >= split, att >= float(rule["target_split_pct"]))] if att is not None else None
        rows.append({"user_id": p["_id"], "name": p.get("name"), "department": p.get("department"), "points": points,
                     "breakdown": c, "po_php_minor": s["po_php_minor"], "target_php_minor": target, "attainment_pct": att,
                     "group": group})
    rows.sort(key=lambda r: (-r["points"], (r["name"] or "").lower()))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return {"days": days, "start": first.isoformat(), "end": today.isoformat(), "weights": w, "activity_split": round(split, 1),
            "target_split_pct": rule["target_split_pct"], "rows": rows,
            "groups": {g: sum(1 for r in rows if r["group"] == g) for g in GROUPS.values()}}


@router.get("/ranking/export")
async def ranking_export(user: dict = Depends(current_user), days: int = Query(30, ge=1, le=366),
                         department: str | None = None, fmt: str = Query("xlsx", pattern="^(csv|xlsx)$")):
    data = await _ranking(user, days, department)
    cols = [("rank", "Rank"), ("name", "Name"), ("department", "Department"), ("points", "Points"),
            ("breakdown.report", "Reports"), ("breakdown.story", "Stories"), ("breakdown.visit", "Visits"),
            ("breakdown.quote", "Quotes"), ("breakdown.po", "POs"), ("po_php_minor", "PO value (PHP)", "money"),
            ("attainment_pct", "Target achieved %"), ("group", "Matrix group")]
    rows = [{**r, "currency": "PHP"} for r in data["rows"]]
    return await _file(user, rows, cols, "Ranking", fmt, f"ranking-{data['end']}")


@router.get("/matrix/export")
async def matrix_export(user: dict = Depends(current_user), days: int = Query(30, ge=1, le=366),
                        department: str | None = None, fmt: str = Query("xlsx", pattern="^(csv|xlsx)$")):
    """FLOW3-R4: the Sales x Activity matrix itself (who sits in which group), not the ranking table."""
    data = await _ranking(user, days, department)
    cols = [("group", "Matrix group"), ("name", "Name"), ("department", "Department"), ("points", "Points"),
            ("attainment_pct", "Target achieved %")]
    order = list(GROUPS.values())
    rows = sorted([r for r in data["rows"] if r["group"]], key=lambda r: (order.index(r["group"]), -r["points"]))
    return await _file(user, rows, cols, "Matrix", fmt, f"matrix-{data['end']}")


# ---------- Monitoring sheet: planned itinerary against actual activity ----------

async def _monitoring(user: dict, start: date, end: date, department: str | None, include_empty: bool = True) -> list[dict]:
    if end < start or (end - start).days > 30:
        raise HTTPException(422, "Pick a range of at most 31 days (the From date is on or before To)")
    people = await _team(user, department)
    ids = [p["_id"] for p in people]
    emps = {e["user_id"]: e["_id"] async for e in db.employees.find({"user_id": {"$in": ids}}, {"user_id": 1})}
    s, e = start.isoformat(), end.isoformat()
    plan: dict[tuple, dict] = {}
    async for r in db.itinerary.aggregate([
            {"$match": {"user_id": {"$in": ids}, "date": {"$gte": s, "$lte": e}, "status": {"$ne": "cancelled"}}},
            {"$group": {"_id": {"u": "$user_id", "d": "$date"}, "planned": {"$sum": 1},
                        "done": {"$sum": {"$cond": [{"$eq": ["$status", "done"]}, 1, 0]}}}}]):
        plan[(r["_id"]["u"], r["_id"]["d"])] = r
    submitted = {(x["user_id"], x["date"]) async for x in db.itinerary_days.find(
        {"user_id": {"$in": ids}, "date": {"$gte": s, "$lte": e}, "submitted_at": {"$ne": None}}, {"user_id": 1, "date": 1})}
    atts = {(a["employee_id"], a["date"]): a async for a in db.attendance.find(
        {"employee_id": {"$in": list(emps.values())}, "date": {"$gte": s, "$lte": e}})}
    since, until = day_bounds(start)[0], day_bounds(end)[1]
    actual: dict[tuple, dict] = {}
    from app.core.dates import TZ
    async for r in db.activity.aggregate([
            {"$match": {"actor.id": {"$in": ids}, "at": {"$gte": since, "$lt": until},
                        "kind": {"$in": ["story", "visit_checkin"]}}},  # FLOW3-11: one visit counts once
            {"$group": {"_id": {"u": "$actor.id", "d": {"$dateToString": {"format": "%Y-%m-%d", "date": "$at", "timezone": str(TZ)}},
                                "k": "$kind"}, "n": {"$sum": 1}}}]):
        a = actual.setdefault((r["_id"]["u"], r["_id"]["d"]), {"stories": 0, "visits": 0})
        a["visits" if r["_id"]["k"] != "story" else "stories"] += r["n"]
    # FLOW3-10: a working day (Monday to Friday, up to today) with no plan, no post and no clock-in is the case a
    # manager most needs to see, so it is listed as "No record" unless the person was on approved leave that day
    on_leave: set[tuple] = set()
    if include_empty:
        async for lv in db.leave_requests.find({"employee_id": {"$in": list(emps.values())}, "status": "approved",
                                                "start": {"$lte": e}, "end": {"$gte": s}}, {"employee_id": 1, "start": 1, "end": 1}):
            by_emp = next((u for u, eid in emps.items() if eid == lv["employee_id"]), None)
            a, b = max(date.fromisoformat(lv["start"][:10]), start), min(date.fromisoformat(lv["end"][:10]), end)
            for k in range((b - a).days + 1):
                on_leave.add((by_emp, (a + timedelta(days=k)).isoformat()))
    today = local_today()
    rows = []
    for p in people:
        for i in range((end - start).days + 1):
            day = start + timedelta(days=i)
            d = day.isoformat()
            pl, ac, at = plan.get((p["_id"], d)), actual.get((p["_id"], d)), atts.get((emps.get(p["_id"]), d))
            if not (pl or ac or at):
                if not include_empty or day.weekday() > 4 or day > today or (p["_id"], d) in on_leave:
                    continue
                rows.append({"date": d, "user_id": p["_id"], "name": p.get("name"), "department": p.get("department"),
                             "submitted": "No", "planned": 0, "done": 0, "open": 0, "stories": 0, "visits": 0,
                             "clock_in": None, "clock_out": None, "gap": "No record"})
                continue
            planned, done = (pl or {}).get("planned", 0), (pl or {}).get("done", 0)
            rows.append({"date": d, "user_id": p["_id"], "name": p.get("name"), "department": p.get("department"),
                         "submitted": "Yes" if (p["_id"], d) in submitted else "No", "planned": planned, "done": done,
                         "open": planned - done, "stories": (ac or {}).get("stories", 0), "visits": (ac or {}).get("visits", 0),
                         "clock_in": (at or {}).get("time_in"), "clock_out": (at or {}).get("time_out"),
                         "gap": ("Planned but nothing done" if planned and not done else "")})
    rows.sort(key=lambda r: ((r["name"] or "").lower()))
    rows.sort(key=lambda r: r["date"], reverse=True)  # FLOW3-10: today first
    return rows


MON_COLS = [("date", "Date"), ("name", "Name"), ("department", "Department"), ("submitted", "Plan submitted"), ("planned", "Planned"),
            ("done", "Done"), ("open", "Not done"), ("stories", "Stories and reports"), ("visits", "Visits"),
            ("clock_in", "Clock in"), ("clock_out", "Clock out"), ("gap", "Note")]


def _range(start: date | None, end: date | None) -> tuple[date, date]:
    end = end or local_today()
    return start or end - timedelta(days=6), end


@router.get("/monitoring")
async def monitoring(user: dict = Depends(current_user), start: date | None = None, end: date | None = None, department: str | None = None,
                     include_empty: bool = True):
    s, e = _range(start, end)
    rows = await _monitoring(user, s, e, department, include_empty)
    return {"start": s.isoformat(), "end": e.isoformat(), "rows": rows,
            "totals": {"planned": sum(r["planned"] for r in rows), "done": sum(r["done"] for r in rows),
                       "stories": sum(r["stories"] for r in rows), "visits": sum(r["visits"] for r in rows)}}


@router.get("/monitoring/export")
async def monitoring_export(user: dict = Depends(current_user), start: date | None = None, end: date | None = None,
                            department: str | None = None, include_empty: bool = True, fmt: str = Query("xlsx", pattern="^(csv|xlsx)$")):
    s, e = _range(start, end)
    return await _file(user, await _monitoring(user, s, e, department, include_empty), MON_COLS, "Monitoring sheet", fmt, f"monitoring-{s}-{e}")


# ---------- Report Grid: one template's posts as a table ----------

GRID_LIMIT = 500


async def _grid(user: dict, template: str, days: int, customer: str | None, limit: int = 500) -> tuple[dict, list[dict]]:
    from app.modules.activity.rules import DEFAULT_TEMPLATES
    tpl = next((t for t in await rules.get("report_templates", DEFAULT_TEMPLATES) or [] if t["key"] == template), None)
    if not tpl:
        raise HTTPException(404, "Unknown report template")
    q = {"$and": [await svc.visible_filter(user), {"kind": "story", "report.template_key": template,
                                                   "at": {"$gte": day_bounds(local_today() - timedelta(days=days - 1))[0]}},
                  *([{"customer_code": customer}] if customer else [])]}
    rows = []
    async for p in db.activity.find(q).sort("at", -1).limit(limit):
        vals = {f["key"]: f["value"] for f in (p.get("report") or {}).get("fields", [])}
        row = {"id": p["_id"], "at": p["at"], "who": (p.get("actor") or {}).get("name"), "customer": p.get("customer_name"),
               "place": ((p.get("geo") or {}).get("place")), "photos": len(p.get("attachments") or [])}
        for f in tpl["fields"]:
            if f["type"] in ("company", "photo"):
                continue
            v = vals.get(f["key"])
            row[f"f_{f['key']}"] = ", ".join(v) if isinstance(v, list) else ("" if v is None else v)  # FLOW3-18: a 0 is a value
        rows.append(row)
    return tpl, rows


def _grid_cols(tpl: dict) -> list[dict]:
    return [{"key": f"f_{f['key']}", "label": f["label"]} for f in tpl["fields"] if f["type"] not in ("company", "photo")]


@router.get("/report-grid")
async def report_grid(template: str, user: dict = Depends(current_user), days: int = Query(30, ge=1, le=366), customer: str | None = None):
    tpl, rows = await _grid(user, template, days, customer, limit=GRID_LIMIT + 1)
    capped = len(rows) > GRID_LIMIT  # FLOW3-18: say when the grid stopped, so nobody reads 500 as "all"
    return {"template": {"key": tpl["key"], "label": tpl["label"], "tag": tpl["tag"]}, "columns": _grid_cols(tpl), "rows": rows[:GRID_LIMIT],
            "capped": capped, "limit": GRID_LIMIT}


@router.get("/report-grid/export")
async def report_grid_export(template: str, user: dict = Depends(current_user), days: int = Query(30, ge=1, le=366),
                             customer: str | None = None, fmt: str = Query("xlsx", pattern="^(csv|xlsx)$")):
    tpl, rows = await _grid(user, template, days, customer, limit=5000)
    cols = [("at", "Date"), ("who", "By"), ("customer", "Company"), ("place", "Place"),
            *[(c["key"], c["label"]) for c in _grid_cols(tpl)], ("photos", "Photos")]
    return await _file(user, rows, cols, tpl["label"], fmt, f"report-grid-{tpl['key']}")
