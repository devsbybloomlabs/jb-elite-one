"""People side sections (P21 C): headcount, who is in today, flagged clock-ins, leave and overtime waiting (and on
whom), payroll runs and held inputs, probations and contracts ending. Each reads the function People Hub's own pages
use (`hr/employees.department_rows`, `hr/time.day_board`, `hr/time.flagged_clockins`, `hr/time._with_waiting`,
`hr/payroll.held_reasons`, `hr/employees.ending_soon`), so the Overview, HR's /today and the lead studio show the
same numbers as the pages they link to.

They feed two screens: HR's /today (`register_screen`) and People Hub's Overview tab (`register_page("hr_overview")`,
`GET /api/today/pages/hr_overview`) for anyone who can open People Hub."""

from datetime import date, datetime

from app.core import approvals as approvals_core
from app.core.dates import TZ, day_label, local_today
from app.core.db import db
from app.core.ids import now
from app.core.money import from_minor
from app.core.rbac import scope_filter
from app.modules.today.registry import register_page, register_screen, section, shortcut

FLAG_WORDS = {
    "outside_fence": "outside the office area", "mocked_location": "location may be faked", "low_accuracy": "rough location",
    "approximate_only": "approximate location only", "offline_on_time": "on time only because it was sent offline",
    "offline_late": "sent very late", "clock_skew": "phone clock ahead", "past_day": "closes an earlier day",
    "no_photo": "no photo",
}
RUN_STATUS = {"draft": "Draft", "computed": "Computed, not submitted", "pending_approval": "Waiting for approval",
              "approved": "Approved, not paid yet", "rejected": "Rejected, fix and resubmit", "paid": "Paid",
              "cancelled": "Cancelled"}
RUN_TONE = {"rejected": "red", "pending_approval": "amber", "approved": "blue", "computed": "amber", "draft": "amber",
            "paid": "green"}
FLAGGED_DAYS = 7


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _short(d: str) -> str:
    """"Dec 17" for a date this year, "Dec 17, 2027" otherwise."""
    label = day_label(d)
    return label.rsplit(",", 1)[0] if label.endswith(str(local_today().year)) else label


def _days_since(t) -> int | None:
    if not isinstance(t, datetime):
        return None
    t = t if t.tzinfo else t.replace(tzinfo=TZ)
    return max(0, (now() - t).days)


async def _role_names() -> dict:
    return {r["_id"]: r.get("name") or r["_id"] async for r in db.roles.find({}, {"name": 1})}


def _who(role: str | None, names: dict) -> str:
    if not role:
        return "someone"
    return "the President" if role == "ceo" else names.get(role, role.replace("_", " "))


# ---------- figures ----------

@section("hr_headcount", "Headcount", "figure", "hr", help="Active employees in the companies you can see",
         keywords=("headcount", "employees", "staff", "people"))
async def hr_headcount(user: dict, day: date):
    from app.modules.hr.employees import department_rows
    rows = await department_rows(scope_filter(user))
    n = sum(r["headcount"] for r in rows)
    depts = sum(1 for r in rows if r["headcount"])
    return {"count": n, "sub": f"in {_n(depts, 'department')}", "link": "/hr/org"}


@section("hr_in_today", "In today", "figure", "hr", help="People who clocked in today, and how many have clocked out",
         keywords=("attendance", "in today", "clocked in", "present", "absent"))
async def hr_in_today(user: dict, day: date):
    from app.modules.hr.time import day_board
    _, c = await day_board(scope_filter(user), day)
    n_in = c["present"] + c["late"]
    bits = [f"{c['clocked_out']} clocked out", f"{c['late']} late"]
    if c["leave"]:
        bits.append(f"{c['leave']} on leave")
    bits.append(f"{c['no_record']} not in yet")
    return {"count": n_in, "sub": ", ".join(bits), "tone": "amber" if c["absent"] else None, "link": "/hr/attendance"}


@section("hr_flagged_clockins", "Flagged clock-ins", "figure", "hr",
         help="Clock-ins in the last 7 days with a flag (outside the office area, rough or faked location, a flagged photo)",
         keywords=("flagged", "clock-in", "clock in", "geofence", "photo"))
async def hr_flagged_clockins(user: dict, day: date):
    from app.modules.hr.time import flagged_clockins
    rows, total = await flagged_clockins(scope_filter(user), FLAGGED_DAYS, on=day, limit=500)
    today = sum(1 for r in rows if r.get("date") == day.isoformat())
    return {"count": total, "sub": f"{today} today, last 7 days", "tone": "amber" if total else None,
            "link": "/hr/attendance/flagged"}


async def _pending_requests(user: dict) -> list[dict]:
    from app.modules.hr.time import _with_waiting
    f = {**scope_filter(user), "status": "pending"}
    lv = [{**r, "kind": "leave"} async for r in db.leave_requests.find(f).sort("created_at", 1).limit(500)]
    ot = [{**r, "kind": "overtime"} async for r in db.overtime_requests.find(f).sort("created_at", 1).limit(500)]
    rows = await _with_waiting(lv + ot)
    return sorted(rows, key=lambda r: r.get("waiting_since") or r.get("created_at") or now())


@section("hr_requests_waiting", "Leave and overtime waiting", "figure", "hr",
         help="Leave and overtime requests not decided yet, and how many wait on your step",
         keywords=("leave", "overtime", "requests", "pending"))
async def hr_requests_waiting(user: dict, day: date):
    rows = await _pending_requests(user)
    mine = sum(1 for r in rows if r.get("waiting_on") in (user.get("role_ids") or []))
    return {"count": len(rows), "sub": f"{mine} on your desk" if mine else "none on your desk",
            "tone": "amber" if mine else None, "link": "/hr/leave"}


# ---------- needs you ----------

@section("hr_my_requests", "Leave and overtime for you to sign", "needs", "approvals",
         help="Leave and overtime requests whose current step is yours")
async def hr_my_requests(user: dict, day: date):
    rows = [d for d in await approvals_core.waiting_on(user, scope_filter(user))
            if d.get("doc_type") in ("leave", "overtime", "admin_request")]
    rows.sort(key=lambda d: d.get("step_started_at") or d["created_at"])
    return [{"key": f"approval:{d['_id']}", "title": d["title"],
             "detail": f"From {d['requester'].get('name') or 'someone'}, waiting on you", "link": f"/approvals/{d['_id']}",
             "urgency": 1, "source": {"type": "approval", "id": d["_id"], "label": d["title"], "link": f"/approvals/{d['_id']}"}}
            for d in rows[:3]]


@section("hr_face_checks", "Clock-in photos to check", "needs", "hr",
         help="Clock-in photos the AI could not match to the person's profile photo, waiting for HR")
async def hr_face_checks(user: dict, day: date):
    roles = user.get("role_ids") or []
    q: dict = {"status": "open", "action": "clockin_face_check"}
    if "super_admin" not in roles:
        q["$or"] = [{"assigned_to": user["_id"]}, {"assigned_to": None, "route_to_role": {"$in": roles}}]
        companies = user.get("company_ids") or []
        if "*" not in companies:
            q["company_id"] = {"$in": companies + [None]}
    n = await db.ai_reviews.count_documents(q)
    if not n:
        return []
    return [{"key": "face_checks", "title": _n(n, "clock-in photo") + " to check",
             "detail": "The AI could not match them to the profile photo", "link": "/ai/reviews?kind=clockin_face_check",
             "urgency": 2, "source": {"type": "ai_review", "id": "clockin_face_check", "label": "Clock-in photo checks",
                                      "link": "/ai/reviews?kind=clockin_face_check"}}]


async def _held_inputs(user: dict) -> list[dict]:
    from app.modules.common import out
    from app.modules.hr.payroll import held_reasons
    items = [out(i) async for i in db.payroll_inputs.find({**scope_filter(user), "status": "pending"}).limit(1000)]
    return await held_reasons(items)


@section("hr_payroll_held", "Payroll inputs held back", "needs", "hr",
         help="Reimbursements, commissions or deductions no payroll run can pick up until HR fixes the employee record")
async def hr_payroll_held(user: dict, day: date):
    held = [i for i in await _held_inputs(user) if i.get("held")]
    if not held:
        return []
    return [{"key": "payroll_held", "title": f"{_n(len(held), 'payroll input')} held back",
             "detail": "No run can pay them until the employee record is fixed", "link": "/hr/payroll?held=1",
             "urgency": 2, "source": {"type": "payroll_inputs", "id": "held", "label": "Held payroll inputs",
                                      "link": "/hr/payroll?held=1"}}]


# ---------- lists ----------

@section("hr_flagged_list", "Flagged clock-ins", "list", "hr",
         help="The latest flagged clock-ins, with why each was flagged")
async def hr_flagged_list(user: dict, day: date):
    from app.modules.hr.time import flagged_clockins
    rows, total = await flagged_clockins(scope_filter(user), FLAGGED_DAYS, on=day, limit=5)
    items = []
    for r in rows:
        why = [FLAG_WORDS[f] for f in r.get("clock_in_flags") or [] if f in FLAG_WORDS]
        if (r.get("face_check") or {}).get("status") == "flagged":
            why.insert(0, "photo flagged by HR")
        t = r.get("time_in")
        at = datetime.fromisoformat(t).astimezone(TZ).strftime("%-I:%M %p") if t else ""
        geo = r.get("clock_in_geo") or {}
        place = (geo.get("place") or "").strip() if geo.get("place_kind") != "coords" else ""  # bare numbers say nothing
        detail = "; ".join(why) or "flagged"
        when = "Today" if r["date"] == day.isoformat() else _short(r["date"])
        items.append({"key": f"att:{r['id']}", "title": r.get("employee_name") or "Employee",
                      "detail": detail[0].upper() + detail[1:] + (f". {place}" if place else ""),
                      "badge": f"{when}, {at}" if at else when,
                      "tone": "red" if "photo flagged by HR" in why or "location may be faked" in why else "amber",
                      "link": f"/hr/attendance?on={r['date']}"})
    return {"items": items, "empty": "No flagged clock-ins in the last 7 days.",
            "more_link": "/hr/attendance/flagged" if total else None,
            "more_label": f"See all {total}" if total > len(items) else "See them on a list"}


@section("hr_requests_list", "Leave and overtime waiting", "list", "hr",
         help="Requests not decided yet, oldest first, with whose desk each sits on (view only)")
async def hr_requests_list(user: dict, day: date):
    rows = await _pending_requests(user)
    names = await _role_names()
    mine = set(user.get("role_ids") or [])
    items = []
    for r in rows[:6]:
        if r["kind"] == "leave":
            when = _short(r["start"]) if r["start"] == r["end"] else f"{_short(r['start'])} to {_short(r['end'])}"
            title = f"{r.get('type_label') or 'Leave'}: {r['employee_name']}"
            what = f"{r['days']:g} {'day' if r['days'] == 1 else 'days'}, {when}"
        else:
            title = f"Overtime: {r['employee_name']}"
            what = f"{r['hours']:g} h on {_short(r['date'])}"
        days = _days_since(r.get("waiting_since"))
        wait = f"waits on {_who(r.get('waiting_on'), names)}" + ("" if days is None else (", since today" if days == 0 else f", {_n(days, 'day')}"))
        items.append({"key": f"{r['kind']}:{r['_id']}", "title": title, "detail": f"{what}; {wait}",
                      "badge": "Your step" if r.get("waiting_on") in mine else None, "tone": "amber",
                      "link": f"/approvals/{r['approval_id']}" if r.get("approval_id") else "/hr/leave"})
    return {"items": items, "empty": "No leave or overtime waiting.", "more_link": "/hr/leave" if rows else None,
            "more_label": f"See all {len(rows)}" if len(rows) > len(items) else "Open Leave and overtime"}


@section("hr_payroll_list", "Payroll", "list", "hr",
         help="Runs not paid yet, the last paid run, and payroll inputs waiting for a run")
async def hr_payroll_list(user: dict, day: date):
    f = scope_filter(user)
    open_runs = [r async for r in db.payroll_runs.find({**f, "status": {"$in": ["draft", "computed", "pending_approval", "approved", "rejected"]}},
                                                       {"employee_ids": 0}).sort([("period", -1), ("cycle", -1)]).limit(4)]
    last_paid = await db.payroll_runs.find_one({**f, "status": "paid"}, {"employee_ids": 0}, sort=[("period", -1), ("cycle", -1), ("paid_at", -1)])
    items = []
    for r in open_runs + ([last_paid] if last_paid else []):
        cyc = {1: "1st to 15th", 2: "16th to end"}.get(r.get("cycle"), "monthly")
        month = datetime.strptime(r["period"], "%Y-%m").strftime("%b %Y")
        cur = r.get("currency") or "PHP"
        net = f"{cur} {from_minor((r.get('totals') or {}).get('net_minor', 0), cur):,.2f}"
        items.append({"key": f"run:{r['_id']}", "title": f"{r['number']}, {month} {cyc}",
                      "detail": f"{RUN_STATUS.get(r['status'], r['status'])}. {_n(r.get('employee_count') or 0, 'person', 'people')}, net {net}",
                      "badge": "Paid" if r["status"] == "paid" else None, "tone": RUN_TONE.get(r["status"], "blue"),
                      "link": f"/hr/payroll/{r['_id']}"})
    inputs = await _held_inputs(user)
    if inputs:
        held = sum(1 for i in inputs if i.get("held"))
        items.append({"key": "inputs", "title": f"{_n(len(inputs), 'payroll input')} waiting for a run",
                      "detail": f"{held} held back: no run can pay them until the employee record is fixed" if held
                      else "Reimbursements, commissions and deductions for the next run",
                      "badge": f"{held} held" if held else None, "tone": "red" if held else "blue",
                      "link": "/hr/payroll?held=1"})
    return {"items": items, "empty": "No payroll runs yet.", "more_link": "/hr/payroll", "more_label": "Open Payroll"}


@section("hr_ending_list", "Contracts and probations ending", "list", "hr",
         help="Probations and contracts that end within the next 30 days (the hr_probation_months rule sets the window)")
async def hr_ending_list(user: dict, day: date):
    from app.modules.hr.employees import ending_soon
    from app.modules.hr.rules import probation_rule
    days = int((await probation_rule())["ending_within_days"])
    rows = await ending_soon(scope_filter(user), days, on=day)
    items = [{"key": f"{r['what']}:{r['employee_id']}", "title": r["name"],
              "detail": f"{'Probation' if r['what'] == 'probation' else 'Contract'} ends {_short(r['ends'])}"
                        + (f", {r['department']}" if r.get("department") else ""),
              "badge": "Today" if r["days_left"] == 0 else f"{r['days_left']} {'day' if r['days_left'] == 1 else 'days'}",
              "tone": "red" if r["days_left"] <= 7 else "amber", "link": f"/hr/employees/{r['employee_id']}"}
             for r in rows[:6]]
    return {"items": items, "empty": f"No probation or contract ends in the next {days} days.",
            "more_link": f"/hr/employees?ending={days}" if rows else None,
            "more_label": f"See all {len(rows)}" if len(rows) > len(items) else "See them on a list"}


# ---------- screens ----------

FIGURES = ["hr_headcount", "hr_in_today", "hr_flagged_clockins", "hr_requests_waiting"]
LISTS = ["hr_requests_list", "hr_flagged_list", "hr_payroll_list", "hr_ending_list"]

register_screen(("hr_officer", "hr_manager"), {
    "title": "People today",
    "figures": FIGURES,
    "needs": ["approvals_waiting", "hr_face_checks", "hr_payroll_held", "overdue_tasks"],
    "lists": LISTS,
    "shortcuts": [shortcut("clock", "Clock in", None, do="clock"),
                  shortcut("attendance", "Attendance board", "hr", link="/hr/attendance"),
                  shortcut("leave", "Leave and overtime", "hr", link="/hr/leave"),
                  shortcut("payroll", "Payroll", "hr", link="/hr/payroll"),
                  shortcut("search", "Search", None, do="search")],
}, priority=20)

register_page("hr_overview", {
    "title": "Overview",
    "figures": FIGURES,
    "needs": ["hr_my_requests", "hr_face_checks", "hr_payroll_held"],
    "lists": LISTS,
}, module="hr")
