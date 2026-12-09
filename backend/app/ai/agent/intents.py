"""What a question is asking for, on the mock provider: the route that answers it, with the period the person named,
and a written answer for that question (not a dump of the rows).

Order matters: the first intent whose pattern matches wins, so specific questions ("due for repairs", "forecast for
January") sit above general nouns ("customers", "tickets"). A follow-up that only names a new period ("and February?")
reuses the previous intent. Every answer gives money with its currency and dates in words (see plain.py).
"""

import re
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable

from app.ai.agent import plain as P
from app.core.dates import local_today


@dataclass
class Intent:
    key: str
    rx: str
    path: str
    label: Callable  # (period) -> str shown as "Looked at: ..."
    args: Callable = lambda t, p: {}  # (text, period) -> query args
    answer: Callable | None = None  # (data, text, period) -> str
    prefer: str = "future"  # how a bare month or quarter is read (plain.parse_period)
    default: Callable | None = None  # () -> Period used when the question names none
    extra: dict = field(default_factory=dict)


def _rows(data) -> list[dict]:
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict):
        for k in ("items", "rows"):
            if isinstance(data.get(k), list):
                return [r for r in data[k] if isinstance(r, dict)]
    return []


def _more(total: int, shown: int) -> str:
    return f"\n...and {total - shown} more." if total > shown else ""


def _this_month():
    return P.parse_period("this month")


def _next_days(n: int):
    def f():
        today = local_today()
        return P.Period("day", today, today + timedelta(days=n + 1), f"the next {n} days")
    return f


def _within(p) -> int:
    return max(0, (p.last - local_today()).days)


def _month_label(iso: str | None) -> str | None:
    """'2026-12-01' or '2026-12' -> 'December 2026'."""
    if not iso or not re.match(r"^\d{4}-\d{2}", str(iso)):
        return None
    return P._month(int(iso[:4]), int(iso[5:7])).label


def _mine(t: str) -> bool:
    return bool(re.search(r"\b(my|mine|i have|i've|me)\b", t.lower()))


# ---------- answers ----------

def a_pm(data, t, p):
    rows = _rows(data)
    total = data.get("total", len(rows)) if isinstance(data, dict) else len(rows)
    if not rows:
        return f"No machine is due for preventive maintenance by {P.day(p.last)}."
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r.get("customer_name") or r.get("customer_code") or "Unknown customer", []).append(r)
    late = sum(1 for r in rows if (r.get("days_left") or 0) < 0)
    head = (f"{P.plural(len(by), 'customer')} {'has' if len(by) == 1 else 'have'} "
            f"{P.plural(total, 'machine')} due for preventive maintenance by {P.day(p.last)}"
            + (f", {late} already overdue" if late else "") + ":")
    lines = []
    for name, ms in list(by.items())[:6]:
        first = ms[0]
        what = f"{first.get('model') or 'machine'} {first.get('serial_no') or ''}".strip()
        extra = f" and {P.plural(len(ms) - 1, 'more machine')}" if len(ms) > 1 else ""
        quote = first.get("quote") or {}
        q = f"; parts quote {quote['number']} {P.words(quote.get('status'))}" if quote.get("number") else ""
        lines.append(f"- {name}: {what}{extra}, due {P.when(first.get('next_due'))}{q}")
    return head + "\n" + "\n".join(lines) + _more(len(by), 6)


def a_contracts(data, t, p):
    rows = _rows(data)
    if not rows:
        return f"No service contract ends by {P.day(p.last)}." if p else "No service contracts found."
    head = f"{P.plural(len(rows), 'service contract')} end by {P.day(p.last)}:" if p else f"{P.plural(len(rows), 'service contract')}:"
    lines = [f"- {r.get('customer_name')}: {r.get('number')} ({P.words(r.get('tier'))}), ends {P.when(r.get('end'))}, "
             f"{P.money(r.get('value_minor'), r.get('currency'))}" for r in rows[:6]]
    return head + "\n" + "\n".join(lines) + _more(len(rows), 6)


def a_sla(data, t, p):
    rows = _rows(data)
    breached = [r for r in rows if r.get("state") == "breached"]
    risk = [r for r in rows if r.get("state") == "at_risk"]
    if not breached and not risk:
        return "Every open ticket is within its SLA."
    out = [f"{P.plural(len(breached), 'open ticket')} {'has' if len(breached) == 1 else 'have'} missed the SLA and "
           f"{len(risk)} {'is' if len(risk) == 1 else 'are'} at risk."]
    for r in (risk + breached)[:6]:
        mins = r.get("minutes_left")
        late = ""
        if isinstance(mins, (int, float)):
            h = abs(mins) / 60
            span = f"{h / 24:.0f} days" if h >= 48 else f"{h:.0f} hours"
            late = f", {span} {'over' if mins < 0 else 'left'}"
        who = (r.get("assigned_to") or {}).get("name") or "not assigned"
        out.append(f"- {r.get('number')} {r.get('subject')}, {r.get('customer_name')} ({P.words(r.get('state'))}{late}; {who})")
    return "\n".join(out) + _more(len(breached) + len(risk), 6)


def a_forecast(data, t, p):
    if not isinstance(data, dict) or not isinstance(data.get("totals"), dict):
        return "The forecast did not come back."
    tot = data["totals"]
    label = p.label if p else P.parse_period("this month").label
    ml, tgt = tot.get("most_likely_minor") or 0, tot.get("target_minor")
    vs = f", against a target of {P.money(tgt)} ({P.pct(100 * ml / tgt)} of it)" if tgt else ""
    whose = "Your revenue forecast" if data.get("rep_only") else "Revenue forecast"
    out = [f"{whose} for {label}: most likely {P.money(ml)} (best {P.money(tot.get('best_minor'))}, "
           f"worst {P.money(tot.get('worst_minor'))}){vs}.",
           f"Already booked: {P.money(tot.get('actual_minor'))}. Open pipeline: {P.money(tot.get('pipeline_minor'))} "
           f"across {P.plural(tot.get('opportunities') or 0, 'deal')}."]
    rows = sorted(_rows(data), key=lambda r: r.get("most_likely_minor") or 0, reverse=True)
    rows = [r for r in rows if r.get("most_likely_minor")]
    if rows:
        out.append("Biggest contributors:")
        out += [f"- {r.get('label')}: {P.money(r.get('most_likely_minor'))}" for r in rows[:5]]
        out[-1] += _more(len(rows), 5)
    return "\n".join(out)


def a_shortfalls(data, t, p):
    rows = _rows(data)
    if not rows:
        return "No one is forecast to fall short of target."
    out = [f"{P.plural(len(rows), 'shortfall')} against target:"]
    for r in rows[:6]:
        name = r.get("label") or r.get("name") or (r.get("rep") or {}).get("name") or r.get("key")
        gap = next((r[k] for k in ("gap_minor", "shortfall_minor") if isinstance(r.get(k), int)), None)
        out.append(f"- {name}" + (f": short by {P.money(gap)}" if gap is not None else ""))
    return "\n".join(out) + _more(len(rows), 6)


def a_ceo(data, t, p):
    if not isinstance(data, dict):
        return "The company figures did not come back."
    cur = data.get("currency") or "PHP"
    lab = (data.get("filters_applied") or {}).get("label") or (p.label if p else "this month")
    if re.fullmatch(r"\d{4}-\d{2}", str(lab)):
        lab = _month_label(lab)
    out = [f"How we are doing in {lab}:"]
    for h in data.get("headline") or []:
        v, tgt, fc = h.get("value_minor"), h.get("target_minor"), h.get("forecast_minor")
        bits = [P.money(v, cur)] if isinstance(v, int) else [str(h.get("value"))]
        if tgt:
            bits.append(f"target {P.money(tgt, cur)} ({P.pct(100 * (v or 0) / tgt)})")
        if fc:
            bits.append(f"heading for {P.money(fc, cur)}")
        out.append(f"- {h.get('label')}: " + ", ".join(bits))
    ops = data.get("operations") or {}
    q, po, dl = ops.get("quotations") or {}, ops.get("purchase_orders") or {}, ops.get("deliveries") or {}
    if q or po or dl:
        out.append(f"- Open quotations: {q.get('open', 0)} worth {P.money(q.get('value_minor'), cur)}; "
                   f"{dl.get('late', 0)} late deliveries; {po.get('late', 0)} late purchase orders.")
    return "\n".join(out)


def a_cash(data, t, p):
    if not isinstance(data, dict):
        return "The cash position did not come back."
    out = [f"Cash in the bank: {P.money(data.get('cash_php_minor'))} across all companies."]
    for code, c in (data.get("cash_by_company") or {}).items():
        local = P.money(c.get("local_minor"), c.get("currency"))
        php = f" ({P.money(c.get('php_minor'))})" if c.get("currency") != "PHP" else ""
        out.append(f"- {code}: {local}{php}")
    out.append(f"Customers owe {P.money(data.get('receivables_php_minor'))}, of which {P.money(data.get('overdue_php_minor'))} "
               f"is overdue. We owe suppliers {P.money(data.get('payables_php_minor'))}, "
               f"{P.money(data.get('payables_due_30_php_minor'))} of it due in the next 30 days.")
    return "\n".join(out)


def a_overdue(data, t, p):
    rows = _rows(data)
    if not rows:
        return "No invoice is overdue."
    today = local_today()
    for r in rows:
        d = P._as_date(r.get("due_date"))
        r["_late"] = (today - d).days if d else 0
    if m := re.search(r"(?:more than|over|>)\s*(\d+)\s*days", t.lower()):
        rows = [r for r in rows if r["_late"] > int(m.group(1))]
        if not rows:
            return f"No invoice is more than {m.group(1)} days overdue."
    sums: dict[str, int] = {}
    for r in rows:
        sums[r.get("currency") or "PHP"] = sums.get(r.get("currency") or "PHP", 0) + (r.get("balance_minor") or 0)
    rows.sort(key=lambda r: r.get("balance_minor") or 0, reverse=True)
    out = [f"{P.plural(len(rows), 'invoice')} {'is' if len(rows) == 1 else 'are'} overdue, "
           + " and ".join(P.money(v, c) for c, v in sums.items()) + " in total. The largest:"]
    out += [f"- {r.get('customer_name')}, {r.get('number')}: {P.money(r.get('balance_minor'), r.get('currency'))}, "
            f"due {P.day(r.get('due_date'))} ({r['_late']} days late)" for r in rows[:5]]
    return "\n".join(out) + _more(len(rows), 5)


def a_pipeline(data, t, p):
    if not isinstance(data, dict):
        return "The pipeline did not come back."
    out = [f"Deals created {P.day(data.get('start'))} to {P.day(data.get('end'))}: {data.get('total', 0)} in all, "
           f"{data.get('won', 0)} won, {data.get('lost', 0)} lost and {data.get('active', 0)} still active "
           f"({P.pct(data.get('pass_through'), 1)} made it all the way through)."]
    stale = data.get("stale")
    if stale is not None:
        out.append(f"{P.plural(stale, 'active deal')} {'has' if stale == 1 else 'have'} gone quiet "
                   f"(no change in {data.get('stale_days', 14)} days).")
    steps = [s for s in data.get("steps") or [] if s.get("label")]
    if steps:
        out.append("Reached each stage: " + ", ".join(f"{s['label']} {s.get('reached', 0)}" for s in steps) + ".")
    return "\n".join(out)


def a_quotes(data, t, p):
    rows = _rows(data)
    total = data.get("total", len(rows)) if isinstance(data, dict) else len(rows)
    if not rows:
        return "No quotation is waiting on a customer." if "waiting" in t.lower() else "No quotations found."
    head = "waiting on the customer" if re.search(r"waiting|sent|pending|follow", t.lower()) else "found"
    out = [f"{P.plural(total, 'quotation')} {head}:"]
    for r in rows[:5]:
        amt = r.get("total_minor")
        state = f"sent {P.day(r.get('sent_at'))}" if r.get("status") == "sent" and r.get("sent_at") else P.words(r.get("status"))
        out.append(f"- {r.get('number')} for {r.get('customer_name')}"
                   + (f": {P.money(amt, r.get('currency'))}" if isinstance(amt, int) else "") + f" ({state})")
    return "\n".join(out) + _more(total, 5)


def a_stock(data, t, p):
    rows = _rows(data)
    if not rows:
        return "Nothing is below its reorder point."
    out = [f"{P.plural(len(rows), 'item')} {'is' if len(rows) == 1 else 'are'} low on stock: "
           f"{data.get('urgent', 0)} urgent and {data.get('standard', 0)} standard. Most urgent:"]
    for r in rows[:6]:
        cover = f"; on order in {r['covered_by']['number']}" if (r.get("covered_by") or {}).get("number") else "; not on order yet"
        out.append(f"- {r.get('sku')} {r.get('description') or ''} at {r.get('location')}: {r.get('available', 0)} available, "
                   f"reorder at {r.get('reorder_point', 0)}{cover}")
    return "\n".join(out) + _more(len(rows), 6)


def a_late_pos(data, t, p):
    today = local_today().isoformat()
    rows = [r for r in _rows(data) if r.get("status") not in ("received", "cancelled", "closed", "draft", "rejected")]
    late = [r for r in rows if (r.get("committed_date") or "9999") < today]
    if not late:
        nxt = sorted(rows, key=lambda r: r.get("committed_date") or "9999")[:3]
        tail = ("\nNext due: " + "; ".join(f"{r.get('number')} from {r.get('supplier_name')} on {P.day(r.get('committed_date'))}"
                                           for r in nxt)) if nxt else ""
        return f"No purchase order is past its committed date ({P.plural(len(rows), 'open order')}).{tail}"
    late.sort(key=lambda r: r.get("committed_date") or "")
    out = [f"{P.plural(len(late), 'purchase order')} {'is' if len(late) == 1 else 'are'} past the supplier's committed date:"]
    out += [f"- {r.get('number')} from {r.get('supplier_name')}: {P.money(r.get('total_minor'), r.get('currency'))}, "
            f"was due {P.when(r.get('committed_date'))}" for r in late[:6]]
    return "\n".join(out) + _more(len(late), 6)


def a_shipments(data, t, p):
    rows = [r for r in _rows(data) if r.get("status") != "delivered"]
    if p:
        s, e = p.start.isoformat(), p.end.isoformat()
        rows = [r for r in rows if s <= (r.get("committed_date") or "") < e]
    if not rows:
        return f"No shipment is due {p.label}." if p else "No shipment is on the way."
    rows.sort(key=lambda r: r.get("committed_date") or "")
    out = [f"{P.plural(len(rows), 'shipment')} {'is' if len(rows) == 1 else 'are'} due {p.label if p else 'to arrive'}:"]
    out += [f"- {r.get('number')} to {r.get('customer_name')} by {r.get('carrier') or 'carrier not set'}: "
            f"{P.words(r.get('status'))}, due {P.when(r.get('committed_date'))}" for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def a_tasks(data, t, p):
    rows = _rows(data)
    total = data.get("total", len(rows)) if isinstance(data, dict) else len(rows)
    if not rows:
        return "You have no open tasks."
    rows.sort(key=lambda r: r.get("due_at") or "9999")
    out = [f"You have {P.plural(total, 'open task')}. Soonest first:"]
    out += [f"- {r.get('title')}" + (f", due {P.when(r.get('due_at'))}" if r.get("due_at") else ", no due date")
            + (" (high priority)" if r.get("priority") == "high" else "") for r in rows[:6]]
    return "\n".join(out) + _more(total, 6)


def a_approvals(data, t, p):
    rows = _rows(data)
    if not rows:
        return "Nothing is waiting for your approval."
    out = [f"{P.plural(len(rows), 'request')} {'is' if len(rows) == 1 else 'are'} waiting for your approval:"]
    for r in rows[:6]:
        r = r.get("approval") or r
        amt = f", {P.money(r.get('amount_minor'), r.get('currency'))}" if isinstance(r.get("amount_minor"), int) else ""
        who = (r.get("requester") or {}).get("name")
        out.append(f"- {r.get('title')}{amt}" + (f", from {who}" if who else ""))
    return "\n".join(out) + _more(len(rows), 6)


def a_leave_mine(data, t, p):
    bal = (data or {}).get("balances") or []
    if re.search(r"who (approves|decides|signs)|approver", t.lower()):
        waiting = [r for r in _rows(data) if r.get("status") == "pending" and r.get("waiting_on")]
        out = "Your leave goes to your department head to approve; HR can see it but does not decide it."
        if waiting:
            out += " " + "; ".join(f"{r.get('number')} ({P.day(r.get('start'))}) is waiting on the {P.words(r.get('waiting_on'))}"
                                   for r in waiting[:3]) + "."
        return out
    if not bal:
        return "You have no leave balances set up yet. HR adds them."
    out = ["Your leave balance:"]
    for b in bal:
        if b.get("entitled") is None:
            out.append(f"- {b.get('label')}: no fixed allowance" + (f", {b['used']} days taken" if b.get("used") else ""))
        else:
            out.append(f"- {b.get('label')}: {b.get('balance')} of {b.get('entitled')} days left"
                       + (f" ({b.get('pending')} waiting for approval)" if b.get("pending") else ""))
    return "\n".join(out)


def a_leave_who(data, t, p):
    rows = _rows(data)
    s, e = p.start.isoformat(), p.last.isoformat()
    rows = [r for r in rows if (r.get("start") or "") <= e and (r.get("end") or "") >= s]
    if not rows:
        return f"No one is on approved leave {p.label}."
    rows.sort(key=lambda r: r.get("start") or "")
    out = [f"{P.plural(len(rows), 'person', 'people')} {'is' if len(rows) == 1 else 'are'} on leave {p.label}:"]
    out += [f"- {r.get('employee_name')} ({r.get('department') or 'no department'}): {r.get('type_label')}, "
            f"{P.day(r.get('start'))}" + (f" to {P.day(r.get('end'))}" if r.get("end") != r.get("start") else "") for r in rows[:8]]
    return "\n".join(out) + _more(len(rows), 8)


def a_payslips(data, t, p):
    rows = _rows(data)
    if not rows:
        return "You have no payslips yet."
    r = rows[0]
    cur = r.get("currency")
    out = [f"Your latest payslip, {P.day(r.get('start'))} to {P.day(r.get('end'))}: net pay {P.money(r.get('net_minor'), cur)} "
           f"(gross {P.money(r.get('gross_minor'), cur)}, contributions and tax "
           f"{P.money((r.get('employee_contrib_minor') or 0) + (r.get('withholding_minor') or 0), cur)}), paid {P.day(r.get('pay_date'))}."]
    if re.search(r"next|when", t.lower()):
        out.insert(0, f"Pay runs twice a month, on the 15th and the last day, so your next pay day is {P.when(_next_pay_day())}.")
    if len(rows) > 1:
        out.append(f"You have {len(rows)} payslips in Account > My work > Payslips.")
    return "\n".join(out)


def a_kpi_me(data, t, p):
    if not isinstance(data, dict):
        return "Your figures did not come back."
    per = data.get("period") or {}
    s = data.get("sales") or {}
    a = data.get("attendance") or {}
    k = data.get("tasks") or {}
    lab = (p.label if p and (per.get("months") or 1) > 1 else None) or _month_label(per.get("start")) or "this month"
    out = [f"Your {lab}" + (f": score {P.pct(data.get('score_pct'))}." if data.get("score_pct") is not None else ".")]
    if s:
        out.append(f"- Sales: {s.get('pos', 0)} POs worth {P.money(s.get('po_php_minor'))}, {s.get('quotes', 0)} quotes, "
                   f"{s.get('visits', 0)} visits")
    if a:
        out.append(f"- Attendance: {P.pct(a.get('attendance_rate_pct'))}, late {P.plural(a.get('late_count', 0), 'time')}")
    if k:
        out.append(f"- Tasks: {k.get('tasks_done', 0)} of {k.get('tasks', 0)} done ({P.pct(k.get('task_completion_pct'))})")
    earned = ((data.get("commission") or {}).get("earned") or {})
    if earned:
        out.append("- Commission earned: " + ", ".join(P.money(v, c) for c, v in earned.items()))
    elif re.search(r"commission", t.lower()):
        out.append(f"- No commission earned in {lab}.")
    return "\n".join(out)


def a_targets(data, t, p):
    rows = _rows(data)
    if not rows:
        return "No sales targets are set for this period."
    lab = _month_label(data.get("start")) or (p.label if p else "this month")
    if re.search(r"behind|short|miss|under", t.lower()):
        everyone = len(rows)
        rows = sorted([r for r in rows if (r.get("attainment_pct") or 0) < 100],
                      key=lambda r: (r.get("target_php_minor") or 0) - (r.get("actual_php_minor") or 0), reverse=True)
        if not rows:
            return f"Every rep is at or above target for {lab}."
        out = [f"{len(rows)} of {everyone} reps are behind target for {lab}, biggest gap first:"]
    else:
        tgt = sum(r.get("target_php_minor") or 0 for r in rows)
        act = sum(r.get("actual_php_minor") or 0 for r in rows)
        fc = sum(r.get("forecast_php_minor") or 0 for r in rows)
        out = [f"Sales against target, {lab}:"]
        if len(rows) > 1:
            on = sum(1 for r in rows if (r.get("attainment_pct") or 0) >= 100)
            out = [f"The team, {lab}: {P.money(act)} of {P.money(tgt)} ({P.pct(act / tgt * 100 if tgt else 0)}), heading for "
                   f"{P.money(fc)}. {on} of {len(rows)} reps are at or above target. Best first:"]
            rows = sorted(rows, key=lambda r: -(r.get("attainment_pct") or 0))
    for r in rows[:8]:
        out.append(f"- {(r.get('rep') or {}).get('name')}: {P.money(r.get('actual_php_minor'))} of {P.money(r.get('target_php_minor'))} "
                   f"({P.pct(r.get('attainment_pct'))}), heading for {P.money(r.get('forecast_php_minor'))}")
    return "\n".join(out) + _more(len(rows), 8)


def a_digest(data, t, p):
    if not isinstance(data, dict):
        return "The daily summary did not come back."
    hl = [h for h in data.get("highlights") or [] if isinstance(h, str)]
    head = f"What happened {('on ' + P.day(data.get('date'))) if data.get('date') else 'today'}:"
    return head + ("\n" + "\n".join(f"- {h}" for h in hl) if hl else " nothing reported yet.")


def a_schedule(data, t, p):
    rows = _rows(data)
    name = re.search(r"\b(?:engineer|technician|is)\s+([A-Z][a-z]+)", t)
    if name:
        rows = [r for r in rows if name.group(1).lower() in (r.get("engineer_name") or "").lower()] or rows
    if re.search(r"\b(free|available|idle|open)\b", t.lower()):
        busy = sorted({r.get("engineer_name") for r in rows if r.get("work_orders") and r.get("engineer_name")})
        everyone = {e.get("name") for e in (data.get("engineers") if isinstance(data, dict) else None) or []
                    if isinstance(e, dict) and e.get("name") and e.get("active", True) is not False}
        free = sorted((everyone | {r.get("engineer_name") for r in rows if r.get("engineer_name")}) - set(busy))
        if not free:
            return (f"Nobody is free {p.label if p else 'today'}: every engineer has a job booked"
                    + (f" ({', '.join(busy[:8])})." if busy else "."))
        return (f"Free {p.label if p else 'today'}: {', '.join(free[:12])}."
                + (f" Booked: {', '.join(busy[:8])}." if busy else ""))
    rows = [r for r in rows if r.get("work_orders")]
    if not rows:
        return f"No engineer has a job booked {p.label if p else 'today'}."
    out = [f"Engineer jobs {p.label if p else 'today'}:"]
    for r in rows[:8]:
        jobs = "; ".join(f"{w.get('number')} {P.words(w.get('type'))} at {w.get('customer_name')} ({P.words(w.get('status'))})"
                         for w in r["work_orders"][:3])
        out.append(f"- {r.get('engineer_name')}, {P.day(r.get('date'))}: {jobs}")
    return "\n".join(out)


def a_top_customers(data, t, p):
    rows = sorted(_rows(data), key=lambda r: r.get("revenue_12m_minor") or 0, reverse=True)
    if not rows:
        return "No customer revenue yet."
    out = ["Top customers by revenue over the last 12 months:"]
    out += [f"{i}. {r.get('customer_name')}: {P.money(r.get('revenue_12m_minor'), r.get('currency'))} (score {r.get('score'):.0f}, band {r.get('band')})"
            for i, r in enumerate(rows[:5], 1)]
    return "\n".join(out)


def a_equipment_due(data, t, p):
    rows = _rows(data)
    if not rows:
        return "No installed machine is due for replacement or an upgrade."
    out = [f"{P.plural(len(rows), 'installed machine')} {'is' if len(rows) == 1 else 'are'} due for replacement or an upgrade:"]
    out += [f"- {r.get('model')} {r.get('serial_no')} at {r.get('customer_name') or r.get('customer_code')}: replace by "
            f"{P.day(r.get('replacement_date'))}" + (f"; {r['upgrade_note']}" if r.get("upgrade_note") else "") for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def a_visits(data, t, p):
    rows = _rows(data)
    if p:
        s, e = p.start.isoformat(), p.end.isoformat()
        rows = [r for r in rows if s <= P._as_date(r.get("planned_at") or r.get("created_at")).isoformat() < e]
    if not rows:
        return f"No visits {p.label}." if p else "No visits found."
    rows.sort(key=lambda r: r.get("planned_at") or "")
    out = [f"{P.plural(len(rows), 'visit')} {p.label if p else ''}:".replace("  ", " ")]
    out += [f"- {P.day(r.get('planned_at'))}, {r.get('customer_name')}: {r.get('purpose') or 'no purpose noted'} ({P.words(r.get('status'))})"
            for r in rows[:8]]
    return "\n".join(out) + _more(len(rows), 8)


def a_segments(data, t, p):
    rows = _rows(data)
    cur = (data or {}).get("currency") or "PHP"
    rev = sum(r.get("revenue_minor") or 0 for r in rows)
    gp = sum(r.get("gross_profit_minor") or 0 for r in rows)
    exp = sum(r.get("expenses_minor") or 0 for r in rows)
    net = sum(r.get("net_minor") or 0 for r in rows)
    lab = p.label if p else "this month"
    margin = f" ({P.pct(100 * gp / rev, 1)} gross margin)" if rev else ""
    return (f"For {lab} across all companies: revenue {P.money(rev, cur)}, gross profit {P.money(gp, cur)}{margin}, "
            f"operating expenses {P.money(exp, cur)}, net {P.money(net, cur)}.")


def a_claims(data, t, p):
    rows = _rows(data)
    total = data.get("total", len(rows)) if isinstance(data, dict) else len(rows)
    if not rows:
        return "You have no expense claims."
    out = [f"{P.plural(total, 'expense claim')}, newest first:"]
    for r in rows[:6]:
        o = r.get("original") or {}
        out.append(f"- {r.get('number')} {r.get('merchant')}: {P.money(o.get('amount_minor'), o.get('currency'))}, "
                   f"{P.day(r.get('date'))} ({P.words(r.get('status'))})")
    return "\n".join(out) + _more(total, 6)


def a_tickets(data, t, p):
    rows = _rows(data)
    total = data.get("total", len(rows)) if isinstance(data, dict) else len(rows)
    if not rows:
        return "No open service tickets."
    out = [f"{P.plural(total, 'open service ticket')}. Latest:"]
    out += [f"- {r.get('number')} {r.get('subject')}, {r.get('customer_name')} ({P.words(r.get('priority'))} priority, "
            f"{P.words(r.get('status'))}; {(r.get('assigned_to') or {}).get('name') or 'not assigned'})" for r in rows[:6]]
    return "\n".join(out) + _more(total, 6)


def a_brief(data, t, p):
    if not isinstance(data, dict):
        return "Your brief did not come back."
    out = [data.get("summary") or "Nothing needs you right now."]
    hl = [h.get("text") if isinstance(h, dict) else h for h in data.get("highlights") or []]
    out += [f"- {h}" for h in hl if h][:6]
    fa = data.get("first_action") or {}
    if fa.get("text"):
        out.append(f"Start with: {fa['text']}.")
    return "\n".join(out)


def a_payroll(data, t, p):
    rows = [r for r in _rows(data) if r.get("status") != "cancelled"]
    low = t.lower()
    if re.search(r"\bnext\b|when", low):
        return (f"Pay runs twice a month, on the 15th and the last day, so the next pay day is {P.when(_next_pay_day())}."
                + (f" The latest run is {rows[0].get('number')} ({P.words(rows[0].get('status'))})." if rows else ""))
    if not rows:
        return "No payroll runs yet."
    if p and re.search(r"total|how much|cost", low):
        s, e = p.start.isoformat(), p.last.isoformat()
        inp = [r for r in rows if s <= (r.get("pay_date") or r.get("end") or "") <= e]
        if not inp:
            return f"No payroll run is paid {p.label} yet."
        sums: dict[str, list[int]] = {}
        for r in inp:
            tot = r.get("totals") or {}
            x = sums.setdefault(r.get("currency") or "PHP", [0, 0])
            x[0] += tot.get("gross_minor") or 0
            x[1] += tot.get("net_minor") or 0
        out = [f"Payroll {p.label}, {P.plural(len(inp), 'run')}:"]
        out += [f"- Gross {P.money(g, c)}, net {P.money(n, c)}" for c, (g, n) in sums.items()]
        return "\n".join(out)
    out = ["Latest payroll runs:"]
    for r in rows[:5]:
        tot = r.get("totals") or {}
        out.append(f"- {r.get('number')}, {P.day(r.get('start'))} to {P.day(r.get('end'))}: net {P.money(tot.get('net_minor'), r.get('currency'))} "
                   f"for {P.plural(r.get('employee_count') or 0, 'person', 'people')}, paid {P.day(r.get('pay_date'))} ({P.words(r.get('status'))})")
    return "\n".join(out)


def _first_day_after(d):
    return d + timedelta(days=1)


def _next_pay_day():
    today = local_today()
    last_day = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return today.replace(day=15) if today.day <= 15 else last_day


def a_receivables(data, t, p):
    if not isinstance(data, dict):
        return "The receivables did not come back."
    return (f"Customers owe us {P.money(data.get('receivables_php_minor'))} across all companies, "
            f"of which {P.money(data.get('overdue_php_minor'))} is overdue. Ask \"which invoices are overdue\" for the list.")


def a_owe_suppliers(data, t, p):
    if not isinstance(data, dict):
        return "The payables did not come back."
    return (f"We owe suppliers {P.money(data.get('payables_php_minor'))} across all companies, "
            f"{P.money(data.get('payables_due_30_php_minor'))} of it due in the next 30 days. "
            "Ask \"unpaid supplier invoices\" for the list.")


def a_bills(data, t, p):
    rows = [r for r in _rows(data) if (r.get("ap") or {}).get("balance_minor")]
    if not rows:
        return "No supplier invoice is waiting to be paid."
    sums: dict[str, int] = {}
    for r in rows:
        sums[r.get("currency") or "PHP"] = sums.get(r.get("currency") or "PHP", 0) + r["ap"]["balance_minor"]
    rows.sort(key=lambda r: r["ap"].get("due_date") or "")
    today = local_today().isoformat()
    out = [f"{P.plural(len(rows), 'supplier invoice')} {'is' if len(rows) == 1 else 'are'} unpaid, "
           + " and ".join(P.money(v, c) for c, v in sums.items()) + " in total. Due soonest first:"]
    for r in rows[:6]:
        ap = r["ap"]
        late = " (overdue)" if (ap.get("due_date") or "9") < today else ""
        out.append(f"- {r.get('supplier_name')}, {r.get('invoice_no')}: {P.money(ap.get('balance_minor'), r.get('currency'))}, "
                   f"due {P.day(ap.get('due_date'))}{late}")
    return "\n".join(out) + _more(len(rows), 6)


STOP = {"what", "did", "we", "spend", "spent", "on", "last", "this", "month", "year", "quarter", "how", "much", "our",
        "the", "for", "in", "was", "biggest", "expense", "expenses", "category", "categories", "largest", "top", "costs",
        "cost", "show", "me", "is", "are", "of", "so", "far", "to", "date"}


def a_spend(data, t, p):
    cur = (data or {}).get("current") or {}
    ccy = (data or {}).get("currency") or "PHP"
    rows = [*(cur.get("cost_of_sales") or []), *(cur.get("expenses") or [])]
    lab = p.label if p else "this month"
    if not rows:
        return f"No expenses are booked for {lab}."
    words = [w for w in re.findall(r"[a-z]{4,}", t.lower()) if w not in STOP]
    stems = [w.rstrip("s")[:5] for w in words]
    hit = [r for r in rows if any(s in (r.get("name") or "").lower() for s in stems)] if stems else []
    total = sum(r.get("amount_minor") or 0 for r in rows)
    if stems and hit:
        out = [f"For {lab} across all companies:"]
        out += [f"- {r.get('name')} ({r.get('account')}): {P.money(r.get('amount_minor'), ccy)}" for r in hit[:6]]
        return "\n".join(out)
    if stems and not hit:
        return (f"No expense account matches \"{' '.join(words)}\". The biggest costs for {lab} were "
                + ", ".join(f"{r.get('name')} {P.money(r.get('amount_minor'), ccy)}"
                            for r in sorted(rows, key=lambda r: -(r.get("amount_minor") or 0))[:3]) + ".")
    rows.sort(key=lambda r: -(r.get("amount_minor") or 0))
    out = [f"Costs for {lab} across all companies: {P.money(total, ccy)}. Biggest first:"]
    out += [f"- {r.get('name')}: {P.money(r.get('amount_minor'), ccy)} ({P.pct(100 * (r.get('amount_minor') or 0) / total)})"
            for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def a_vat(data, t, p):
    if not isinstance(data, dict):
        return "The balance sheet did not come back."
    ccy = data.get("currency") or "PHP"
    rows = [*(data.get("liabilities") or []), *(data.get("assets") or [])]
    vat = [r for r in rows if "vat" in (r.get("name") or "").lower()]
    if not vat:
        return "The books hold no VAT balance right now."
    out_vat = sum(r.get("amount_minor") or 0 for r in vat if r.get("type") == "liability")
    in_vat = sum(r.get("amount_minor") or 0 for r in vat if r.get("type") == "asset")
    lines = [f"VAT in the books on {P.day(data.get('as_of'))}, all companies:"]
    lines += [f"- {r.get('name')}: {P.money(r.get('amount_minor'), ccy)}" for r in vat]
    net = out_vat - in_vat
    lines.append(f"Net VAT payable: {P.money(net, ccy)}." if net >= 0 else f"Input VAT exceeds output VAT by {P.money(-net, ccy)}.")
    lines.append("The quarterly return (2550Q) is in Treasury > Tax forms.")
    return "\n".join(lines)


def a_bank(data, t, p):
    rows = _rows(data)
    waiting = [r for r in rows if r.get("unmatched")]
    if not waiting:
        return "Every imported bank line is matched."
    n = sum(r["unmatched"] for r in waiting)
    out = [f"{P.plural(n, 'bank line')} {'is' if n == 1 else 'are'} waiting to be matched:"]
    out += [f"- {r.get('name')} ({r.get('company_id')}): {r['unmatched']} of {r.get('lines') or 0}" for r in waiting]
    out.append("Match them in Treasury > Bank reconciliations.")
    return "\n".join(out)


def a_bir(data, t, p):
    rows = [r for r in _rows(data) if r.get("status") != "filed"]
    m = re.search(r"\b(1601-?c|1604-?c|2316|0619-?e|1601-?eq|2307|2550-?q|1702-?q)\b", t.lower())
    today = local_today().isoformat()
    if m:
        code = m.group(1).upper().replace("C", "-C").replace("--", "-") if "-" not in m.group(1) else m.group(1).upper()
        code = {"1601C": "1601-C", "1604C": "1604-C", "0619E": "0619-E", "1601EQ": "1601-EQ", "2550Q": "2550Q",
                "1702Q": "1702Q"}.get(m.group(1).upper().replace("-", ""), code)
        mine = [r for r in rows if r.get("form", "").replace("-", "") == code.replace("-", "")]
        if not mine:
            return f"Every {code} for {data.get('year') or 'this year'} is filed."
        late = [r for r in mine if (r.get("due_date") or "9") < today and r.get("ended")]
        nxt = next((r for r in sorted(mine, key=lambda r: r.get("due_date") or "") if (r.get("due_date") or "") >= today), None)
        out = []
        if nxt:
            out.append(f"The next {code} ({nxt.get('period_label')}) is due {P.when(nxt.get('due_date'))}.")
        if late:
            out.append(f"{P.plural(len(late), 'earlier return')} {'is' if len(late) == 1 else 'are'} past due and not marked filed: "
                       + ", ".join(r.get("period_label") or "" for r in late[-3:]) + ".")
        return " ".join(out) or f"No {code} is due."
    upcoming = sorted([r for r in rows if (r.get("due_date") or "") >= today], key=lambda r: r.get("due_date") or "")
    if not upcoming:
        return "No BIR return is coming due."
    out = ["BIR returns coming due:"]
    out += [f"- {r.get('form')} for {r.get('period_label')}: due {P.when(r.get('due_date'))}" for r in upcoming[:6]]
    return "\n".join(out)


def a_journals(data, t, p):
    rows = _rows(data)
    me = P.ME.get() or {}
    mine = bool(re.search(r"\b(i|my|me)\b", t.lower()))
    if mine and me.get("id"):
        rows = [r for r in rows if (r.get("created_by") or {}).get("id") == me["id"]]
    lab = p.label if p else "this week"
    who = "You posted" if mine else "There are"
    if not rows:
        return f"{'You posted no' if mine else 'No'} journal entries {lab}."
    manual = [r for r in rows if not r.get("auto")]
    out = [f"{who} {P.plural(len(rows), 'journal entry', 'journal entries')} {lab}"
           + (f" ({len(manual)} by hand, {len(rows) - len(manual)} automatic)." if not mine else ".")]
    out += [f"- {r.get('number')}, {P.day(r.get('date'))}: {r.get('memo') or 'no memo'}, "
            f"{P.money(r.get('total_minor'), r.get('currency'))}" for r in rows[:5]]
    return "\n".join(out) + _more(len(rows), 5)


def a_headcount(data, t, p):
    rows = _rows(data)
    total = data.get("total", len(rows)) if isinstance(data, dict) else len(rows)
    by: dict[str, int] = {}
    for r in rows:
        by[r.get("company_id") or "?"] = by.get(r.get("company_id") or "?", 0) + 1
    out = [f"We have {P.plural(total, 'active employee')}."]
    out += [f"- {c}: {n}" for c, n in sorted(by.items(), key=lambda x: -x[1])]
    return "\n".join(out)


def a_requests_pending(kind):
    def f(data, t, p):
        rows = _rows(data)
        if not rows:
            return f"No {kind} request is waiting for a decision."
        out = [f"{P.plural(len(rows), kind + ' request')} {'is' if len(rows) == 1 else 'are'} waiting for a decision:"]
        for r in rows[:8]:
            when = (f"{P.day(r.get('start'))}" + (f" to {P.day(r.get('end'))}" if r.get("end") and r.get("end") != r.get("start") else "")
                    if r.get("start") else f"{P.day(r.get('date'))}, {r.get('hours')} hours")
            what = r.get("type_label") or (P.words(r.get("kind")) + " overtime" if r.get("kind") else "")
            out.append(f"- {r.get('employee_name')} ({r.get('department') or 'no department'}): {what}, {when}; "
                       f"waiting on the {P.words(r.get('waiting_on')) or 'approver'}")
        out.append("The department head decides; HR sees them here.")
        return "\n".join(out) + _more(len(rows), 8)
    return f


def a_board(data, t, p):
    if not isinstance(data, dict):
        return "The attendance board did not come back."
    rows = _rows(data)
    c = data.get("counts") or {}
    head = (f"Today ({P.day(data.get('date'))}): {c.get('present', 0)} present, {c.get('late', 0)} late, "
            f"{c.get('leave', 0)} on leave, {c.get('absent', 0)} absent, {c.get('no_record', 0)} not clocked in yet.")
    low = t.lower()
    if "late" in low:
        late = [r for r in rows if r.get("status") == "late" or ((r.get("record") or {}).get("late_minutes") or 0) > 0]
        if not late:
            return head + "\nNo one clocked in late today."
        return "\n".join([head, "Late today:"] + [f"- {r.get('name')} ({r.get('department')}): "
                         f"{(r.get('record') or {}).get('late_minutes')} minutes" for r in late[:10]]) + _more(len(late), 10)
    if re.search(r"(not|n't|yet to|haven't|hasn't) .*clock|absent|missing|no.?show", low):
        miss = [r for r in rows if r.get("status") in ("no_record", "absent")]
        return "\n".join([head, "Not clocked in:"] + [f"- {r.get('name')} ({r.get('department')})" for r in miss[:10]]) + _more(len(miss), 10)
    return head


def a_clock_me(data, t, p):
    if not isinstance(data, dict):
        return "Your attendance did not come back."
    today = local_today().isoformat()
    rec = next((r for r in _rows(data) if r.get("date") == today), None)
    if not rec or not rec.get("time_in"):
        return "You have not clocked in today. Say \"clock me in\" and I will set it up for you to confirm."
    out = f"Yes. You clocked in today at {P.clock(rec['time_in'])}"
    if rec.get("late_minutes"):
        out += f", {rec['late_minutes']} minutes late"
    out += f", and clocked out at {P.clock(rec['time_out'])}." if rec.get("time_out") else ", and have not clocked out yet."
    return out


def a_reqs(data, t, p):
    rows = [r for r in _rows(data) if r.get("status") not in ("filled", "cancelled", "closed")]
    if not rows:
        return "No job openings are open right now."
    out = [f"{P.plural(len(rows), 'job opening')} {'is' if len(rows) == 1 else 'are'} open:"]
    for r in rows[:8]:
        pipe = r.get("pipeline") or {}
        inflow = sum(v for k, v in pipe.items() if k not in ("hired", "rejected"))
        out.append(f"- {r.get('position')}, {r.get('department')} ({r.get('company_id')}): {r.get('headcount') or 1} to hire, "
                   f"{P.plural(inflow, 'candidate')} in progress")
    return "\n".join(out) + _more(len(rows), 8)


COUNTRY = {"PH": "the Philippines", "TH": "Thailand", "SG": "Singapore", "US": "the United States"}


def a_customers(data, t, p):
    rows = _rows(data)
    if not rows:
        return "No customer by that name."
    if len(rows) == 1:
        c = rows[0]
        bits = [f"{c.get('industry') or 'customer'} in {COUNTRY.get(c.get('country'), c.get('country') or 'an unknown country')}".capitalize()]
        if (c.get("account_owner") or {}).get("name"):
            bits.append(f"account owner {c['account_owner']['name']}")
        if c.get("open_opportunities") is not None:
            bits.append(P.plural(c["open_opportunities"], "open deal"))
        if c.get("equipment_count") is not None:
            bits.append(f"{P.plural(c['equipment_count'], 'machine')} installed")
        if c.get("payment_terms_days"):
            bits.append(f"{c['payment_terms_days']}-day payment terms")
        return f"{c.get('name')} ({c.get('code')}): " + ", ".join(bits) + "."
    out = [f"{P.plural(len(rows), 'customer')} match:"]
    out += [f"- {c.get('name')} ({c.get('code')}), {COUNTRY.get(c.get('country'), c.get('country') or '')}" for c in rows[:8]]
    return "\n".join(out)


# ---------- P20 QA: sales, operations and CEO questions ----------

DOC_NO = r"\b((?:po|so|shp|qt|wo|tk|pr|rfq|opp|vis)-[a-z]{2}-\d{4}-\d{3,5})\b"
SKU = r"\b(?!(?:po|so|shp|qt|wo|tk|pr|rfq|opp|vis|exp|inv)-)([a-z]{2,8}-[a-z0-9]{2,}(?:-[a-z0-9]+)*)\b"
CLOSED_SO = ("delivered", "cancelled", "closed")


def _me() -> dict:
    return P.ME.get() or {}


def _iso(v) -> str:
    d = P._as_date(v)
    return d.isoformat() if d else ""


def _in(p, v) -> bool:
    s = _iso(v)
    return bool(s) and p.start.isoformat() <= s < p.end.isoformat()


def _named(t: str):
    """The period the question itself names (not the intent's default)."""
    return P.parse_period(t)


def _person(t: str) -> str | None:
    """"Paolo's visits", "visits by Paolo", "for Arnel" -> the first name."""
    m = re.search(r"\b([A-Z][a-z]+)['’]s\b", t) or re.search(r"\b(?:by|for|of)\s+([A-Z][a-z]+)\b(?!\s+[A-Z])", t)
    if not m or m.group(1) in {"Pacific", "Cavite", "Laguna", "Clark", "Batangas", "Visayas", "December", "January",
                                "February", "March", "April", "May", "June", "July", "August", "September", "October",
                                "November", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
                                "Singapore", "Thailand", "Philippines", "Treasury", "JB"}:
        return None
    return m.group(1)


def _doc_no(t: str) -> str | None:
    m = re.search(DOC_NO, t.lower())
    return m.group(1).upper() if m else None


def _amount(t: str) -> int | None:
    """'over 1M', 'above 500k', 'more than 2,000,000' -> whole units."""
    m = re.search(r"(?:over|above|more than|bigger than|at least|>)\s*(?:php|usd|sgd|thb|₱|\$)?\s*([\d.,]+)\s*(k|m|mn|million|b)?\b",
                  t.lower())
    if not m:
        return None
    n = float(m.group(1).replace(",", "") or 0)
    return int(n * {"k": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "b": 1e9}.get(m.group(2) or "", 1))


COUNTRY_CO = {"singapore": "JBE-SG", "thailand": "JBE-TH", "philippines": "JBE-PH", "ph": "JBE-PH", "sg": "JBE-SG",
              "th": "JBE-TH"}


def _office(t: str) -> tuple[str, str] | None:
    m = re.search(r"\b(?:in|to|from|for)\s+(?:the\s+)?(singapore|thailand|philippines)\b", t.lower())
    return (COUNTRY_CO[m.group(1)], m.group(1).capitalize()) if m else None


def _totals(rows, key="value_minor") -> str:
    by: dict[str, int] = {}
    for r in rows:
        if isinstance(r.get(key), int):
            by[r.get("currency") or "PHP"] = by.get(r.get("currency") or "PHP", 0) + r[key]
    return " plus ".join(P.money(v, c) for c, v in sorted(by.items(), key=lambda x: -x[1])) or P.money(0, "PHP")


def a_not_visited(data, t, p):
    pts = [r for r in (data.get("points") if isinstance(data, dict) else None) or [] if isinstance(r, dict)]
    low = t.lower()
    m = re.search(r"(\d+)\s*days?", low)
    named = _named(t)
    if m:
        days, since = int(m.group(1)), f"in the last {m.group(1)} days"
    elif named:
        days, since = (local_today() - named.start).days, f"since {P.day(named.start)}"
    else:
        days, since = 30, "in the last 30 days"
    rows = [r for r in pts if r.get("days_since_visit") is None or r["days_since_visit"] > days]
    if _mine(t) and _me().get("name"):
        rows = [r for r in rows if (r.get("owner") or "") == _me()["name"]]
    who = _person(t)
    if who:
        rows = [r for r in rows if (r.get("owner") or "").lower().startswith(who.lower())]
    if not rows:
        return f"Every {'one of your ' if _mine(t) else ''}customer has had a visit {since}."
    rows.sort(key=lambda r: -(r.get("days_since_visit") if r.get("days_since_visit") is not None else 10 ** 6))
    out = [f"{P.plural(len(rows), 'customer')} {'has' if len(rows) == 1 else 'have'} not had a visit {since}, longest first:"]
    for r in rows[:8]:
        last = (f"last visit {P.day(r['last_visit'])} ({r['days_since_visit']} days ago)" if r.get("last_visit")
                else "never visited")
        deals = f", {P.plural(r['open_opportunities'], 'open deal')}" if r.get("open_opportunities") else ""
        owner = f", {r['owner']}" if r.get("owner") and not _mine(t) else ""
        out.append(f"- {r.get('name')}: {last}{deals}{owner}")
    return "\n".join(out) + _more(len(rows), 8)


def a_visits2(data, t, p):
    rows = _rows(data)
    who = _person(t)
    if who:
        rows = [r for r in rows if ((r.get("rep") or {}).get("name") or "").lower().startswith(who.lower())]
    if p:
        rows = [r for r in rows if _in(p, r.get("planned_at") or r.get("created_at"))]
    if re.search(r"\b(planned|upcoming|coming|next)\b", t.lower()):
        rows = [r for r in rows if r.get("status") == "planned"]
    whose = f"{who}'s" if who else ("Your" if _mine(t) else "")
    when = p.label if p else ""
    if not rows:
        return f"No visits {when}{' for ' + who if who else ''}.".replace("  ", " ")
    rows.sort(key=lambda r: r.get("planned_at") or "")
    head = f"{whose} visits {when}".strip()
    out = [f"{head[:1].upper() + head[1:]}: {len(rows)}" + (f" ({', '.join(f'{n} {s}' for s, n in _count(rows, 'status'))})"
                                                             if len(rows) > 1 else "") + "."]
    out += [f"- {P.day(r.get('planned_at'))}, {r.get('customer_name')}: {r.get('purpose') or 'no purpose noted'} "
            f"({P.words(r.get('status'))}{', ' + (r.get('rep') or {}).get('name') if not who and not _mine(t) and (r.get('rep') or {}).get('name') else ''})"
            for r in rows[:8]]
    return "\n".join(out) + _more(len(rows), 8)


def _count(rows, key):
    c: dict[str, int] = {}
    for r in rows:
        k = P.words(r.get(key)) or "unknown"
        c[k.lower()] = c.get(k.lower(), 0) + 1
    return sorted(c.items(), key=lambda x: -x[1])


STAGE_WORDS = {"lead": "lead", "rfq": "rfq", "quoted": "quoted", "quote": "quoted", "po received": "won"}


def a_deals(data, t, p):
    rows, low = _rows(data), t.lower()
    me = _me()
    if _mine(t) and me.get("id"):
        rows = [r for r in rows if (r.get("owner") or {}).get("id") == me["id"]]
    who = _person(t)
    if who:
        rows = [r for r in rows if ((r.get("owner") or {}).get("name") or "").lower().startswith(who.lower())]
    named = _named(t)
    if re.search(r"\bwon\b|closed won|wins?\b", low):
        rows = [r for r in rows if r.get("stage") == "won" and (not named or _in(named, r.get("stage_changed_at")))]
        if not rows:
            return f"No deals won {named.label if named else 'yet'}."
        rows.sort(key=lambda r: -(r.get("value_minor") or 0))
        out = [f"{P.plural(len(rows), 'deal')} won {named.label if named else ''}, worth {_totals(rows)}:".replace("  ", " ")]
        out += [f"- {r.get('customer_name')}: {r.get('title')}, {P.money(r.get('value_minor'), r.get('currency'))} "
                f"({P.day(r.get('stage_changed_at'))}, {(r.get('owner') or {}).get('name') or 'no owner'})" for r in rows[:6]]
        return "\n".join(out) + _more(len(rows), 6)
    if re.search(r"\blost\b", low):
        rows = [r for r in rows if r.get("stage") == "lost" and (not named or _in(named, r.get("stage_changed_at")))]
        reasons = _count([{"r": r.get("lost_reason") or "no reason given"} for r in rows], "r")
        return (f"{P.plural(len(rows), 'deal')} lost {named.label if named else ''}".replace("  ", " ")
                + (": " + ", ".join(f"{n} {k}" for k, n in reasons[:4]) + "." if rows else "."))
    rows = [r for r in rows if r.get("stage") not in ("won", "lost")]
    notes = []
    stage = next((v for k, v in STAGE_WORDS.items() if re.search(rf"\b(in|at)\s+(the\s+)?{k}\b|\b{k} stage", low)), None)
    if stage:
        rows = [r for r in rows if r.get("stage") == stage]
        notes.append(f"in {P.words(stage).lower()}")
    m = re.search(r"(\d+)\s*days?", low)
    if re.search(r"stuck|stale|quiet|no (change|movement)|not moving|at risk|slipp", low) or m:
        n = int(m.group(1)) if m else 14
        cut = (local_today() - timedelta(days=n)).isoformat()
        today = local_today().isoformat()
        rows = [r for r in rows if _iso(r.get("stage_changed_at") or r.get("created_at")) < cut
                or ("risk" in low and r.get("expected_close") and r["expected_close"] < today)]
        notes.append(f"with no change in {n} days" + (" or past their expected close" if "risk" in low else ""))
    big = _amount(t)
    if big:
        rows = [r for r in rows if (r.get("value_minor") or 0) >= big * 100]
        notes.append(f"worth over {big:,} in their own currency")
    if named and re.search(r"clos|pipeline (for|in)|expected", low):
        rows = [r for r in rows if _in(named, r.get("expected_close"))]
        notes.append(f"expected to close {named.label}")
    cur = re.search(r"\b(php|usd|sgd|thb)\b", low)
    if cur:
        rows.sort(key=lambda r: r.get("currency") != cur.group(1).upper())
    whose = "Your open deals" if _mine(t) else (f"{who}'s open deals" if who else "Open deals")
    head = " ".join([whose, *notes])
    if not rows:
        return f"{head}: none."
    out = [f"{head}: {len(rows)}, worth {_totals(rows)}."]
    if cur and cur.group(1).upper() not in {r.get("currency") for r in rows}:
        out.append(f"None of them is priced in {cur.group(1).upper()}; amounts are in each deal's own currency.")
    if "stage" in low or not notes:
        by: dict[str, list] = {}
        for r in rows:
            by.setdefault(r.get("stage"), []).append(r)
        order = ["lead", "rfq", "quoted"]
        out.append("By stage: " + "; ".join(f"{dict(STAGES_LABEL).get(s, P.words(s))} {len(v)} ({_totals(v)})"
                                             for s, v in sorted(by.items(), key=lambda x: order.index(x[0]) if x[0] in order else 9)) + ".")
    rows.sort(key=lambda r: -(r.get("value_minor") or 0))
    out.append("Biggest:" if len(rows) > 1 else "")
    out += [f"- {r.get('customer_name')}: {r.get('title')}, {P.money(r.get('value_minor'), r.get('currency'))} "
            f"({dict(STAGES_LABEL).get(r.get('stage'), P.words(r.get('stage')))}"
            + (f", close {P.day(r['expected_close'])}" if r.get("expected_close") else "")
            + (f", {(r.get('owner') or {}).get('name')}" if not _mine(t) and (r.get('owner') or {}).get('name') else "") + ")"
            for r in rows[:6]]
    return "\n".join(x for x in out if x) + _more(len(rows), 6)


STAGES_LABEL = [("lead", "Lead"), ("rfq", "RFQ received"), ("quoted", "Quoted"), ("won", "PO received"), ("lost", "Lost")]


def a_quotes2(data, t, p):
    rows, low = _rows(data), t.lower()
    if re.search(r"expir|valid", low):
        per = _named(t) or P.parse_period("this week")
        rows = [r for r in rows if r.get("status") in ("sent", "draft", "approved") and _in(per, r.get("valid_until"))]
        head = f"expiring {per.label}"
    elif "approv" in low:
        rows = [r for r in rows if r.get("status") == "pending_approval"]
        head = "waiting for approval"
    elif re.search(r"waiting|sent|pending|follow", low):
        rows = [r for r in rows if r.get("status") == "sent"]
        head = "waiting on the customer"
    else:
        head = "found"
    if _mine(t) and _me().get("id"):
        rows = [r for r in rows if (r.get("created_by") or {}).get("id") == _me()["id"]]
    if not rows:
        return f"No quotation is {head}." if head != "found" else "No quotations found."
    out = [f"{P.plural(len(rows), 'quotation')} {head}:"]
    for r in rows[:6]:
        amt = r.get("total_minor")
        bits = [P.words(r.get("status"))]
        if r.get("sent_at"):
            bits = [f"sent {P.day(r['sent_at'])}"]
        if r.get("valid_until"):
            bits.append(f"valid until {P.day(r['valid_until'])}")
        out.append(f"- {r.get('number')} for {r.get('customer_name')}"
                   + (f": {P.money(amt, r.get('currency'))}" if isinstance(amt, int) else "") + f" ({', '.join(bits)})")
    return "\n".join(out) + _more(len(rows), 6)


def a_leads(data, t, p):
    rows = _rows(data)
    per = _named(t) or P.parse_period("this week")
    rows = [r for r in rows if _in(per, r.get("created_at"))]
    src = re.search(r"\b(website|linkedin|facebook|email|bloom\w*)\b", t.lower())
    if src:
        rows = [r for r in rows if src.group(1) in f"{r.get('source')} {r.get('channel')}".lower()]
    conv = [r for r in rows if r.get("status") == "converted"]
    if not rows:
        return f"No {src.group(1) + ' ' if src else ''}leads came in {per.label}."
    out = [f"{P.plural(len(rows), (src.group(1) + ' lead') if src else 'lead')} came in {per.label}; {len(conv)} converted to a "
           f"customer. By status: " + ", ".join(f"{n} {s}" for s, n in _count(rows, "status")) + "."]
    out += [f"- {r.get('name')}, {r.get('company') or 'no company'} ({P.words(r.get('source'))}, {P.words(r.get('status'))}"
            + (f", now {r['customer_name']}" if r.get("customer_name") else "") + ")" for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def a_inbox(data, t, p):
    rows, low = _rows(data), t.lower()
    named = _named(t)
    if named:
        rows = [r for r in rows if _in(named, r.get("received_at") or r.get("created_at"))]
    kind = "complaint" if "complain" in low else "RFQ" if "rfq" in low else "message"
    where = " in your inbox" if _mine(t) else ""
    if not rows:
        return f"No {kind}s{where}{' ' + named.label if named else ''}."
    out = [f"{P.plural(len(rows), kind)}{where}{' ' + named.label if named else ''}:"]
    for r in rows[:6]:
        s = r.get("sender") or {}
        frm = s.get("customer_name") or s.get("name") or r.get("from_name") or r.get("from_email") or "unknown sender"
        subj = r.get("subject")
        if not subj or re.match(r"^msg_[0-9a-f]+$", subj):
            subj = (r.get("summary") or "no subject")[:80]
        out.append(f"- “{subj}” from {frm}, {P.when(r.get('received_at') or r.get('created_at'))} ({P.words(r.get('status'))})")
    return "\n".join(out) + _more(len(rows), 6)


def a_pos(data, t, p):
    rows, low = _rows(data), t.lower()
    no = _doc_no(t)
    if no:
        r = next((x for x in rows if x.get("number") == no), None)
        if not r:
            return f"I can't find purchase order {no}."
        due = r.get("committed_date")
        late = due and due < local_today().isoformat() and r.get("status") not in ("received", "cancelled")
        return (f"{no} to {r.get('supplier_name')}: {P.words(r.get('status'))}, {P.money(r.get('total_minor'), r.get('currency'))}. "
                + (f"Supplier committed to {P.day(due)}" + (" and it is late." if late else ".") if due else "No committed date yet.")
                + (f" Received {P.day(r['received_date'])}." if r.get("received_date") else ""))
    if re.search(r"late|overdue|delayed|behind", low):
        return a_late_pos(data, t, p)
    open_ = [r for r in rows if r.get("status") not in ("received", "cancelled", "closed")]
    named = _named(t)
    sup = customer_name(t)
    head = "Open purchase orders" + (f" matching {sup}" if sup else "")
    if named:
        open_ = [r for r in open_ if _in(named, r.get("committed_date"))]
        head = f"Purchase orders due to arrive {named.label}"
    if not open_:
        return f"{head}: none."
    open_.sort(key=lambda r: r.get("committed_date") or "9999")
    out = [f"{head}: {len(open_)}, worth {_totals(open_, 'total_minor')}."]
    out += [f"- {r.get('number')} to {r.get('supplier_name')}: {P.money(r.get('total_minor'), r.get('currency'))}, "
            f"{P.words(r.get('status'))}" + (f", due {P.when(r['committed_date'])}" if r.get("committed_date") else "")
            for r in open_[:6]]
    return "\n".join(out) + _more(len(open_), 6)


def a_po_spend(data, t, p):
    rows = [r for r in _rows(data) if r.get("status") not in ("cancelled", "draft") and (not p or _in(p, r.get("created_at")))]
    if not rows:
        return f"No purchase orders were raised {p.label if p else ''}.".replace(" .", ".")
    by: dict[str, list] = {}
    for r in rows:
        by.setdefault(r.get("supplier_name") or "Unknown supplier", []).append(r)
    out = [f"Purchase orders raised {p.label if p else ''}: {len(rows)}, worth {_totals(rows, 'total_minor')} "
           "(what we committed to buy; paid supplier bills are in Treasury). By supplier:"]
    for name, rs in sorted(by.items(), key=lambda x: -sum(r.get("total_minor") or 0 for r in x[1]))[:6]:
        out.append(f"- {name}: {_totals(rs, 'total_minor')} over {P.plural(len(rs), 'order')}")
    return "\n".join(out)


def a_supplier_scores(data, t, p):
    rows = _rows(data)
    if not rows:
        return "No supplier deliveries are recorded yet."
    rows.sort(key=lambda r: (r.get("on_time_pct") if r.get("on_time_pct") is not None else 101, -(r.get("deliveries") or 0)))
    worst = rows[0]
    out = [f"{worst.get('name')} is late most often: {P.pct(100 - (worst.get('on_time_pct') or 0))} of its "
           f"{P.plural(worst.get('deliveries') or 0, 'delivery', 'deliveries')} arrived late"
           + (f", and we now plan {worst['buffer_days']} extra days for it." if worst.get("buffer_days") else ".")]
    out.append("On-time delivery by supplier, worst first:")
    out += [f"- {r.get('name')}: {P.pct(r.get('on_time_pct'))} on time over {P.plural(r.get('deliveries') or 0, 'delivery', 'deliveries')}"
            f" (score {round(r.get('score') or 0)}, band {r.get('band')})" for r in rows[:6]]
    return "\n".join(out)


def a_prs(data, t, p):
    rows, low = _rows(data), t.lower()
    if _mine(t) and not re.search(r"approv", low) and _me().get("id"):
        rows = [r for r in rows if (r.get("requested_by") or {}).get("id") == _me()["id"]]
    if re.search(r"approv|pending|waiting", low):
        rows = [r for r in rows if r.get("status") in ("submitted", "pending", "pending_approval")]
        head = "waiting for a decision"
    else:
        rows = [r for r in rows if r.get("status") not in ("closed", "cancelled", "rejected", "ordered")]
        head = "open"
    if not rows:
        return f"No purchase request is {head}."
    out = [f"{P.plural(len(rows), 'purchase request')} {head}:"]
    for r in rows[:6]:
        items = ", ".join(f"{ln.get('qty')} x {ln.get('description') or ln.get('sku')}" for ln in (r.get("lines") or [])[:2])
        out.append(f"- {r.get('number')}: {items or 'no lines'} ({P.words(r.get('status'))}, by "
                   f"{(r.get('requested_by') or {}).get('name') or 'unknown'}, {P.when(r.get('created_at'))})")
    return "\n".join(out) + _more(len(rows), 6)


def a_purchase_rfqs(data, t, p):
    rows = _rows(data)
    waiting = []
    for r in rows:
        missing = [s.get("name") for s in r.get("suppliers") or [] if s.get("status") not in ("quoted", "declined")]
        if missing:
            waiting.append((r, missing))
    if not waiting:
        return f"Every supplier has replied to our open RFQs ({P.plural(len(rows), 'RFQ')})."
    out = [f"{P.plural(len(waiting), 'RFQ')} still {'waits' if len(waiting) == 1 else 'wait'} for supplier replies:"]
    out += [f"- {r.get('number')} ({', '.join(ln.get('sku') for ln in (r.get('lines') or [])[:2])}): waiting on "
            f"{', '.join(m[:3])}" + (f", due {P.when(r['due_date'])}" if r.get("due_date") else "") for r, m in waiting[:6]]
    return "\n".join(out) + _more(len(waiting), 6)


def a_sku(data, t, p):
    rows = _rows(data)
    m = re.search(SKU, t.lower())
    sku = m.group(1).upper() if m else None
    if sku:
        exact = [r for r in rows if (r.get("sku") or "").upper() == sku]
        rows = exact or rows
    if not rows:
        return f"No stock item {sku or 'by that code'}."
    total = sum(r.get("available") or 0 for r in rows)
    out = [f"{rows[0].get('sku')} {rows[0].get('description') or ''}: {total} available across "
           f"{P.plural(len(rows), 'location')}."]
    out += [f"- {r.get('location')}: {r.get('qty_on_hand', 0)} on hand, {r.get('qty_reserved', 0)} reserved, "
            f"{r.get('available', 0)} available (reorder at {r.get('reorder_point', 0)})" for r in rows[:6]]
    return "\n".join(out)


def a_shipments2(data, t, p):
    rows, low = _rows(data), t.lower()
    today = local_today().isoformat()
    no = _doc_no(t)
    if no:
        r = next((x for x in rows if x.get("number") == no), None)
        if not r:
            return f"I can't find shipment {no}."
        bits = [f"{no} to {r.get('customer_name')} ({r.get('so_number') or 'no order'}): {P.words(r.get('status'))}"]
        bits.append(f"by {r.get('carrier') or 'carrier not set'}" + (f", tracking {r['tracking_no']}" if r.get("tracking_no") else ", no tracking number"))
        for k, w in (("dispatched_date", "dispatched"), ("committed_date", "promised for"), ("delivered_date", "delivered")):
            if r.get(k):
                bits.append(f"{w} {P.day(r[k])}")
        return ", ".join(bits) + "."
    office = _office(t)
    if office:
        rows = [r for r in rows if r.get("company_id") == office[0]]
    named = _named(t)
    if re.search(r"delivered|deliveries (made|done|completed)", low):
        per = named or P.parse_period("this month")
        rows = [r for r in rows if r.get("status") == "delivered" and _in(per, r.get("delivered_date"))]
        head = f"delivered {per.label}"
        late = [r for r in rows if r.get("committed_date") and (r.get("delivered_date") or "") > r["committed_date"]]
        extra = f" {len(late)} arrived after the promised date." if rows else ""
    else:
        rows = [r for r in rows if r.get("status") != "delivered"]
        extra = ""
        if re.search(r"late|overdue|delayed|behind", low):
            rows = [r for r in rows if r.get("committed_date") and r["committed_date"] < today]
            head = "past the promised date"
        elif "custom" in low:
            rows = [r for r in rows if r.get("status") in ("customs", "at_port")]
            head = "in customs or at port"
        elif re.search(r"no tracking|without (a )?tracking|missing tracking|tracking number", low):
            rows = [r for r in rows if not r.get("tracking_no")]
            head = "without a tracking number"
        elif named:
            rows = [r for r in rows if _in(named, r.get("committed_date"))]
            head = f"due {named.label}"
        else:
            head = "on the way"
    if office:
        head += f" ({office[1]} office)"
    if not rows:
        return f"No shipment is {head}."
    rows.sort(key=lambda r: r.get("committed_date") or "")
    out = [f"{P.plural(len(rows), 'shipment')} {'is' if len(rows) == 1 else 'are'} {head}.{extra}"]
    out += [f"- {r.get('number')} to {r.get('customer_name')} by {r.get('carrier') or 'carrier not set'}: {P.words(r.get('status'))}"
            + (f", promised {P.when(r['committed_date'])}" if r.get("committed_date") else "")
            + (f", delivered {P.day(r['delivered_date'])}" if r.get("delivered_date") else "") for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def a_to_ship(data, t, p):
    rows = [r for r in _rows(data) if r.get("status") in ("ready", "partially_shipped")]
    if not rows:
        return "No sales order is ready to ship."
    rows.sort(key=lambda r: r.get("committed_date") or "9999")
    today = local_today().isoformat()
    due = [r for r in rows if (r.get("committed_date") or "9999") <= today]
    out = [f"{P.plural(len(rows), 'order')} {'is' if len(rows) == 1 else 'are'} ready to ship; "
           f"{len(due)} {'is' if len(due) == 1 else 'are'} due today or already late:"]
    out += [f"- {r.get('number')} for {r.get('customer_name')}: {P.words(r.get('status'))}, promised {P.when(r.get('committed_date'))}"
            for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def a_not_invoiced(data, t, p, also=None):
    orders = [r for r in _rows(data) if r.get("status") in ("delivered", "shipped", "partially_shipped")]
    if also is None:
        return ("I can see the delivered orders but not the invoices: Treasury is not part of your role. "
                f"{P.plural(len(orders), 'order')} {'is' if len(orders) == 1 else 'are'} shipped or delivered; finance can check which are billed.")
    billed = {i.get("so_id") for i in _rows(also) if i.get("status") not in ("void", "cancelled")}
    rows = [r for r in orders if r.get("id") not in billed]
    if not rows:
        return f"Every shipped or delivered order has an invoice ({P.plural(len(orders), 'order')} checked)."
    out = [f"{P.plural(len(rows), 'shipped or delivered order')} {'has' if len(rows) == 1 else 'have'} no invoice yet:"]
    out += [f"- {r.get('number')} for {r.get('customer_name')}: {P.money(r.get('total_minor'), r.get('currency'))} "
            f"({P.words(r.get('status'))})" for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def a_tickets2(data, t, p):
    rows, low = _rows(data), t.lower()
    named = _named(t)
    if re.search(r"closed|resolved|fixed|done", low):
        per = named or P.parse_period("this week")
        rows = [r for r in rows if r.get("status") in ("resolved", "closed")
                and _in(per, r.get("closed_at") or r.get("resolved_at") or r.get("updated_at"))]
        head = f"closed {per.label}"
    else:
        rows = [r for r in rows if r.get("status") not in ("resolved", "closed", "cancelled")]
        head = "open"
    if re.search(r"assigned to me|my tickets", low):
        head += " and assigned to you"
    cust = customer_name(t)
    if cust:
        head += f" for {cust}"
    if not rows:
        return f"No service tickets {head}."
    mine = "assigned to you" in head
    out = [f"{P.plural(len(rows), 'service ticket')} {head}:"]
    out += [f"- {r.get('number')} {r.get('subject')}, {r.get('customer_name')} ({P.words(r.get('priority'))} priority, "
            f"{P.words(r.get('status'))}" + ("" if mine else f"; {(r.get('assigned_to') or {}).get('name') or 'not assigned'}") + ")"
            for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def _ticket_args(t, p):
    low = t.lower()
    a = {"limit": 500}
    if not re.search(r"closed|resolved|fixed|done", low):
        a["open"] = True
    if re.search(r"assigned to me|my tickets", low) and _me().get("id"):
        a["assigned_to"] = _me()["id"]
    cust = customer_name(t)
    if cust:
        a["q"] = cust
    return a


def a_work_orders(data, t, p):
    rows, low = _rows(data), t.lower()
    rows = [r for r in rows if r.get("status") not in ("completed", "cancelled")] if "completed" not in low else rows
    if re.search(r"unassigned|no engineer|not assigned", low):
        rows = [r for r in rows if not (r.get("engineer") or {}).get("id")]
        head = "without an engineer"
    else:
        head = "open"
    named = _named(t)
    if named:
        rows = [r for r in rows if _in(named, r.get("scheduled_start"))]
        head += f" {named.label}"
    rows.sort(key=lambda r: r.get("scheduled_start") or "9999")
    if re.search(r"\bnext\b", low):
        nxt = [r for r in rows if (r.get("scheduled_start") or "") >= local_today().isoformat()] or rows
        if not nxt:
            return "You have no work order coming up." if _mine(t) else "No work order is coming up."
        r = nxt[0]
        return (f"Next: {r.get('number')} {P.words(r.get('type'))} at {r.get('customer_name')}, {P.day(r.get('scheduled_start'))} "
                f"{P.clock(r.get('scheduled_start'))}: {r.get('subject')} ({P.words(r.get('status'))}"
                + (f", {(r.get('engineer') or {}).get('name')}" if not _mine(t) and (r.get('engineer') or {}).get('name') else "") + ").")
    noun = "of your work orders" if _mine(t) else "work orders"
    if not rows:
        return f"No {'work orders of yours' if _mine(t) else 'work orders'} {head}."
    out = [f"{len(rows)} {noun if len(rows) != 1 else noun.replace('orders', 'order')} {head}:".replace(" of your work order ", " of your work orders ")]
    out += [f"- {r.get('number')} {P.words(r.get('type'))} at {r.get('customer_name')}, "
            f"{P.day(r.get('scheduled_start')) if r.get('scheduled_start') else 'not scheduled'}: {r.get('subject')} "
            f"({P.words(r.get('status'))}" + (f", {(r.get('engineer') or {}).get('name')}" if not _mine(t) else "") + ")"
            for r in rows[:6]]
    return "\n".join(out) + _more(len(rows), 6)


def _wo_args(t, p):
    a = {"open": True, "limit": 500}
    if _mine(t) and _me().get("id"):
        a["engineer_id"] = _me()["id"]
    return a


def a_machines(data, t, p):
    rows = _rows(data)
    m = re.search(r"\b([a-z]{2}-\d{3,5}-\d{4,8})\b", t.lower())
    if m:
        r = next((x for x in rows if (x.get("serial_no") or "").lower() == m.group(1)), None)
        if not r:
            return f"No machine with serial {m.group(1).upper()}."
        return (f"{r.get('serial_no')} ({r.get('model')}) at {r.get('customer_name')}: {P.words(r.get('risk'))} risk. "
                + "; ".join(r.get("reasons") or [r.get("reason") or "no warning signs"]) + ".")
    risky = [r for r in rows if r.get("risk") in ("high", "medium")]
    if not risky:
        return f"No machine shows warning signs ({P.plural(len(rows), 'machine')} checked)."
    risky.sort(key=lambda r: (r.get("risk") != "high", r.get("score") or 0))
    high = sum(1 for r in risky if r.get("risk") == "high")
    out = [f"{P.plural(len(risky), 'machine')} at risk ({high} high):"]
    out += [f"- {r.get('serial_no')} ({r.get('model')}) at {r.get('customer_name')}: {P.words(r.get('risk'))} risk, {r.get('reason')}"
            for r in risky[:6]]
    return "\n".join(out) + _more(len(risky), 6)


def a_top_customers2(data, t, p):
    rows = _rows(data)
    office = _office(t)
    if office:
        rows = [r for r in rows if r.get("company_id") == office[0]]
    rows.sort(key=lambda r: -(r.get("revenue_12m_minor") or 0))
    if not rows:
        return f"No customer revenue in the last 12 months{' for the ' + office[1] + ' office' if office else ''}."
    if re.search(r"\b(biggest|largest|top)\s+(customer|client|account)\b(?!s)", t.lower()):
        r = rows[0]
        return (f"The biggest customer{' of the ' + office[1] + ' office' if office else ''} over the last 12 months is "
                f"{r.get('customer_name')}: {P.money(r.get('revenue_12m_minor'), r.get('currency'))} (score {round(r.get('score') or 0)}, "
                f"band {r.get('band')}). Scorecards count the last 12 months, not the calendar year.")
    n = int(re.search(r"top (\d+)", t.lower()).group(1)) if re.search(r"top (\d+)", t.lower()) else 5
    out = [f"Top customers by revenue over the last 12 months{' (' + office[1] + ' office)' if office else ''} "
           "(scorecards count a rolling 12 months, not the calendar year or quarter):"]
    out += [f"{i}. {r.get('customer_name')}: {P.money(r.get('revenue_12m_minor'), r.get('currency'))} "
            f"(score {round(r.get('score') or 0)}, band {r.get('band')})" for i, r in enumerate(rows[:n], 1)]
    return "\n".join(out)


def a_year_on_year(data, t, p):
    rows = _rows(data)
    if not rows:
        return "No customer revenue recorded."
    by: dict[str, list[int]] = {}
    for r in rows:
        c = r.get("currency") or "PHP"
        by.setdefault(c, [0, 0])
        by[c][0] += r.get("revenue_12m_minor") or 0
        by[c][1] += r.get("revenue_prior_12m_minor") or 0
    out = ["Revenue from customer invoices, the last 12 months against the 12 months before:"]
    for c, (now_, before) in by.items():
        change = f"{(now_ - before) / before * 100:+.0f}%" if before else "no revenue the year before to compare"
        out.append(f"- {P.money(now_, c)} against {P.money(before, c)} ({change})")
    grow = sorted((r for r in rows if r.get("revenue_prior_12m_minor")), key=lambda r: -((r.get("revenue_12m_minor") or 0)
                                                                                       - r["revenue_prior_12m_minor"]))
    if grow:
        r = grow[0]
        out.append(f"Biggest increase: {r.get('customer_name')}, {P.money(r.get('revenue_prior_12m_minor'), r.get('currency'))} to "
                   f"{P.money(r.get('revenue_12m_minor'), r.get('currency'))}.")
    return "\n".join(out)


def a_customer_one(data, t, p):
    if not isinstance(data, dict) or not data.get("code"):
        return "No customer by that name."
    c = data
    if re.search(r"contacts?|who (do|should) i (call|talk|speak)|people at", t.lower()):
        cons = c.get("contacts") or []
        if not cons:
            return f"{c.get('name')} has no contacts on file."
        out = [f"{P.plural(len(cons), 'contact')} at {c.get('name')}:"]
        out += [f"- {x.get('name')}, {x.get('title') or 'no title'}"
                + (" (decision maker)" if x.get("decision_maker") else "") + (" (main contact)" if x.get("is_primary") else "")
                + f": {x.get('email') or 'no email'}" + (f", {x['phone']}" if x.get("phone") else "") for x in cons[:8]]
        return "\n".join(out) + _more(len(cons), 8)
    opps = [o for o in c.get("opportunities") or [] if o.get("stage") not in ("won", "lost")]
    quotes = [q for q in c.get("quotations") or [] if q.get("status") in ("sent", "pending_approval", "approved")]
    orders = [o for o in c.get("orders") or [] if o.get("status") not in CLOSED_SO]
    owner = (c.get("account_owner") or {}).get("name")
    lines = [f"{c.get('name')} ({c.get('code')}): {c.get('industry') or 'customer'} in "
             f"{COUNTRY.get(c.get('country'), c.get('country') or 'an unknown country')}"
             + (f", account owner {owner}" if owner else "") + (f", {c['payment_terms_days']}-day terms" if c.get("payment_terms_days") else "") + "."]
    lines.append(f"Open: {P.plural(len(opps), 'deal')} worth {_totals(opps)}, {P.plural(len(quotes), 'quotation')} "
                 f"and {P.plural(len(orders), 'order')} in progress; {P.plural(len(c.get('equipment') or []), 'machine')} installed.")
    prim = next((x for x in c.get("contacts") or [] if x.get("is_primary")), None) or next(iter(c.get("contacts") or []), None)
    if prim:
        lines.append(f"Main contact: {prim.get('name')}, {prim.get('title') or 'no title'} ({prim.get('email') or 'no email'}).")
    if opps:
        big = max(opps, key=lambda o: o.get("value_minor") or 0)
        lines.append(f"Biggest open deal: {big.get('title')}, {P.money(big.get('value_minor'), big.get('currency'))} "
                     f"({dict(STAGES_LABEL).get(big.get('stage'), P.words(big.get('stage')))}).")
    return "\n".join(lines)


# ---------- the intents, most specific first ----------

PM_RX = (r"\b(pm|preventive|preventative|maintenance)\b|due for (a )?(repair|service|servicing|check)|"
         r"(repair|service|servicing|maintenance)s? (are |is )?(due|coming|upcoming)|upcoming .*(repair|servic)|"
         r"due .*(repair|servic)|needs? (a )?(service|servicing|repair)")

INTENTS: list[Intent] = [
    # a document number answers itself
    Intent("po_no", r"\bpo-[a-z]{2}-\d{4}-\d{3,5}\b", "/purchasing/orders", lambda p: "Purchase order",
           lambda t, p: {"q": _doc_no(t), "limit": 5}, a_pos),
    Intent("shp_no", r"\bshp-[a-z]{2}-\d{4}-\d{3,5}\b", "/logistics/shipments", lambda p: "Shipment", answer=a_shipments2),
    Intent("sku", r"(" + SKU + r").*(stock|on hand|available|have|left)|(stock|on hand|available|how many).*" + SKU,
           "/inventory/items", lambda p: "Stock by location", lambda t, p: {"q": (re.search(SKU, t.lower()) or [None, None])[1]},
           a_sku),
    Intent("not_visited", r"(haven'?t|have not|hasn'?t|has not|not been|not)\s+(i\s+|we\s+|he\s+|she\s+)?(been\s+)?visit|"
           r"no visits? (in|for|since)|without (a )?visits?|overdue for a visit|need(s)? a visit",
           "/field/map", lambda p: "Customers and their last visit", answer=a_not_visited),
    Intent("pm_due", PM_RX, "/service/pm", lambda p: f"Preventive maintenance due by {P.day(p.last)}",
           lambda t, p: {"overdue": True, "limit": 200} if re.search(r"overdue|missed|late", t.lower()) else
           {"due_within": _within(p), "limit": 200}, a_pm, default=_next_days(30),
           extra={"hint": "Service Bay keeps the maintenance plan; your service manager can tell you which of your "
                          "customers are due."}),
    Intent("contracts", r"contracts?\b|renewals?\b", "/service/contracts",
           lambda p: f"Service contracts ending by {P.day(p.last)}",
           lambda t, p: {"expiring_within": _within(p), "limit": 200}, a_contracts, default=_next_days(60)),
    Intent("sla", r"\bsla\b|breach|overdue tickets?|late tickets?|tickets? (at risk|overdue|late)", "/service/sla",
           lambda p: "Open tickets against their SLA", lambda t, p: {"limit": 200}, a_sla),
    Intent("machines", r"machines?\b.*(risk|fail|health|warning|down)|(risk|failing|unhealthy)\b.*machines?|"
           r"machine health|\b[a-z]{2}-\d{3,5}-\d{4,8}\b", "/service/machines", lambda p: "Machine health from uploaded data",
           lambda t, p: {"limit": 500}, a_machines),
    Intent("equipment_due", r"replace(ment)?s?\b|upgrades?\b|end of life|installed base", "/equipment/due",
           lambda p: f"Installed machines due for replacement by {P.day(p.last)}",
           lambda t, p: {"within_days": _within(p)}, a_equipment_due, default=_next_days(90)),
    Intent("schedule", r"engineers?|technicians?|who is (free|available|busy)|where is .*(today|now)|service schedule",
           "/service/schedule", lambda p: f"Engineer schedule, {p.label}",
           lambda t, p: {"from": p.start.isoformat(), "to": p.last.isoformat()}, a_schedule,
           default=lambda: P.parse_period("today")),
    Intent("shortfalls", r"\bshortfalls?\b|falling short|gaps? (to|against) (target|plan)", "/intel/forecast/shortfalls",
           lambda p: f"Shortfalls against target, {p.label}", lambda t, p: p.forecast_args(), a_shortfalls,
           default=_this_month),
    Intent("forecast", r"forecast|projection|outlook|expected (revenue|sales)|will we (hit|make)|revenue .*(next|coming)",
           "/intel/forecast", lambda p: f"Revenue forecast, {p.label}", lambda t, p: p.forecast_args(), a_forecast,
           default=_this_month, extra={"hint": "For money coming in and going out, ask about the cash position."}),
    Intent("bir", r"\bbir\b|\b(1601|1604|2316|0619|2307|2550|1702)|tax (forms?|returns?|deadlines?|filing)|filing deadline",
           "/accounting/bir/catalog", lambda p: "BIR tax forms and due dates", lambda t, p: {"company_id": "JBE-PH"}, a_bir),
    Intent("vat", r"\bvat\b|output tax|input tax", "/finance/statements/balance-sheet", lambda p: "VAT in the books today",
           lambda t, p: {"company_id": "consolidated"}, a_vat),
    Intent("bank_lines", r"(bank|statement) (lines?|transactions?)|unreconciled|unmatched|not (yet )?(matched|reconciled)|reconcil",
           "/finance/bank/accounts", lambda p: "Bank lines waiting to be matched", answer=a_bank),
    Intent("journals", r"journal entr|\bjournals?\b", "/finance/journals", lambda p: f"Journal entries, {p.label}",
           lambda t, p: {"start": p.start.isoformat(), "end": p.last.isoformat(), "limit": 500}, a_journals, prefer="past",
           default=lambda: P.parse_period("this week")),
    Intent("bills", r"(purchase|supplier|vendor) (invoices?|bills?)|bills? (to pay|due)|unpaid (purchase|supplier|vendor)|payables? list",
           "/finance/payables", lambda p: "Unpaid supplier invoices", lambda t, p: {"status": "open"}, a_bills),
    Intent("owe_suppliers", r"owe (our )?suppliers|we owe|accounts payable|\bpayables?\b", "/finance/overview",
           lambda p: "What we owe suppliers", answer=a_owe_suppliers),
    Intent("cash", r"\bcash\b|bank balance|money (in|at) the bank|liquidity", "/finance/overview",
           lambda p: "Cash, receivables and payables today", answer=a_cash),
    Intent("not_invoiced", r"(deliver|ship)\w*.*not (yet )?(been )?(invoiced|billed)|not (yet )?(invoiced|billed)|uninvoiced|unbilled",
           "/logistics/orders", lambda p: "Shipped orders without an invoice", lambda t, p: {"limit": 1000}, a_not_invoiced,
           extra={"also": ("/finance/invoices", {"limit": 1000})}),
    Intent("late_shipments", r"(late|overdue|delayed)\s+(deliver|shipment)|(deliver\w*|shipments?)\s+(that\s+)?(are\s+|is\s+)?(late|overdue|delayed)",
           "/logistics/shipments", lambda p: "Shipments against their promised dates", answer=a_shipments2),
    Intent("overdue", r"overdue|past due|who owes|unpaid (customer |sales )?invoices?|collections?", "/finance/invoices",
           lambda p: "Overdue customer invoices", lambda t, p: {"overdue": True, "limit": 200}, a_overdue),
    Intent("receivables", r"owe us|owed to us|customers owe|receivables?", "/finance/overview",
           lambda p: "What customers owe us", answer=a_receivables),
    Intent("supplier_scores", r"suppliers?\b.*\b(late|on.?time|reliab|scores?|perform|worst|best)|(late|worst|best|reliable|unreliable) suppliers?",
           "/purchasing/scorecards", lambda p: "Supplier scorecards (on-time delivery)", answer=a_supplier_scores),
    Intent("supplier_spend", r"spen[dt]\b.*\bsuppliers?|suppliers?\b.*\bspen[dt]|purchas(es|ing) (this|last|in)|how much did we (buy|purchase)",
           "/purchasing/orders", lambda p: f"Purchase orders raised, {p.label}", lambda t, p: {"limit": 1000}, a_po_spend,
           prefer="past", default=_this_month),
    Intent("spend", r"spen[dt]|expense (categor|account)|biggest (expense|cost)|costs? (by|breakdown)|where .*money go",
           "/finance/statements/pnl", lambda p: f"Costs by account, {p.label}",
           lambda t, p: {"company_id": "consolidated", "period": p.month_key()}, a_spend, prefer="past", default=_this_month),
    Intent("year_on_year", r"last year (vs\.?|versus|against|compared)|this year (vs\.?|versus|against|compared)|year.on.year|"
           r"year.over.year|\byoy\b|compared (to|with) last year", "/intel/scorecards/customers",
           lambda p: "Customer revenue, last 12 months against the 12 before", lambda t, p: {"limit": 1000}, a_year_on_year),
    Intent("profit", r"profit|margin|p ?& ?l|p and l|income statement|revenue (in|for|last|this)|how much did we (sell|make|earn)",
           "/finance/segments", lambda p: f"Revenue and profit, {p.label}",
           lambda t, p: {"by": "company", "period": p.month_key()}, a_segments, prefer="past", default=_this_month),
    Intent("top_customers", r"top (\d+ )?(customers?|clients?|accounts?)|best (customers?|clients?)|(biggest|largest) (customers?|clients?|accounts?)",
           "/intel/scorecards/customers", lambda p: "Customer scorecards (last 12 months)", lambda t, p: {"limit": 1000},
           a_top_customers2),
    Intent("team_targets", r"\b(team|reps?|salespeople|sales people|sales team)\b.*\b(targets?|quota|behind|doing)|"
           r"\b(targets?|quota|behind)\b.*\b(team|reps?)\b|who is behind", "/field/targets",
           lambda p: f"Sales against target, {p.label}", lambda t, p: {"period": p.month_key()}, a_targets, prefer="past",
           default=_this_month),
    Intent("my_targets", r"my targets?|against (my )?target|my quota|how am i doing|my (sales|numbers)", "/field/targets",
           lambda p: f"Sales against target, {p.label}", lambda t, p: {"period": p.month_key()}, a_targets, prefer="past",
           default=_this_month),
    Intent("ceo", r"how are (we|sales)|how('s| is) (business|sales)|company health|headline|sales (this|last|in|for)|bookings|(vs|versus|against) (the )?target\b",
           "/dashboard/ceo", lambda p: f"Company figures, {p.label}", lambda t, p: p.forecast_args(), a_ceo, prefer="past",
           default=_this_month),
    Intent("team_targets2", r"targets?\b|attainment|quota", "/field/targets",
           lambda p: f"Sales against target, {p.label}", lambda t, p: {"period": p.month_key()}, a_targets, prefer="past",
           default=_this_month),
    Intent("kpi_me", r"commission|my kpis?|my performance|my score|scorecard", "/kpi/me",
           lambda p: f"Your figures, {p.label}", lambda t, p: {"period": p.month_key()}, a_kpi_me, prefer="past",
           default=_this_month),
    Intent("funnel", r"win rate|conversion rate|funnel|pass.?through", "/opportunities/summary",
           lambda p: "Deals and how they move through the stages", lambda t, p: {"mine": _mine(t)}, a_pipeline),
    Intent("deals", r"pipeline|opportunit|deals?\b|(going|gone|went) quiet|stale", "/opportunities",
           lambda p: "Deals in the pipeline", lambda t, p: {"limit": 2000}, a_deals),
    Intent("brief", r"worry|attention|risks?\b|watch out|focus on|priorit|what needs me|anything urgent|my day|my brief|"
           r"morning brief|daily brief|summar\w* my (week|day)|my week", "/activity/brief",
           lambda p: "Your brief for today", answer=a_brief),
    Intent("headcount", r"how many (employees|people|staff)|headcount|employee count|number of (employees|staff)",
           "/hr/employees", lambda p: "Active employees", lambda t, p: {"status": "active", "limit": 2000}, a_headcount),
    Intent("board", r"who (was|is|came|clocked in) late|late today|who('s| is| are)? (in|absent|present) today|"
           r"(hasn'?t|haven'?t|has not|have not|not yet|yet to) clock|who clocked in|attendance (board|today)|absent today",
           "/hr/attendance/board", lambda p: "Today's attendance board", answer=a_board),
    Intent("clock_me", r"(did|have) i (clock|punch)|am i (clocked|punched)|my clock.?in (today|time)|when did i clock",
           "/hr/me/attendance", lambda p: "Your attendance today", answer=a_clock_me),
    Intent("prs", r"\bprs?\b|purchase requests?|purchase requisitions?", "/purchasing/requests",
           lambda p: "Purchase requests", lambda t, p: {"limit": 500}, a_prs),
    Intent("openings", r"job openings?|\bopenings?\b|vacanc|requisitions?|hiring|open (roles|positions)",
           "/hr/requisitions", lambda p: "Job openings", answer=a_reqs),
    Intent("leave_pending", r"leave (requests? )?(are |is )?(pending|waiting)|pending leave|leave .*waiting|leave requests?\b",
           "/hr/leave", lambda p: "Leave requests waiting for a decision", lambda t, p: {"status": "pending"},
           a_requests_pending("leave")),
    Intent("overtime_pending", r"overtime", "/hr/overtime", lambda p: "Overtime requests waiting for a decision",
           lambda t, p: {"status": "pending"}, a_requests_pending("overtime")),
    Intent("payroll", r"payroll|pay ?run", "/hr/payroll/runs", lambda p: "Payroll runs", lambda t, p: {"limit": 10}, a_payroll),
    Intent("digest", r"what happened|summar(y|ise|ize)|digest|recap", "/dashboard/digest",
           lambda p: f"Daily summary, {p.label}", lambda t, p: {"date": p.start.isoformat()}, a_digest, prefer="past",
           default=lambda: P.parse_period("today")),
    Intent("tasks", r"my tasks|open tasks|to.?do|tasks? (list|due)|on my plate|what do i have", "/comms/tasks",
           lambda p: "Your open tasks", lambda t, p: {"mine": True, "status": "open", "limit": 200}, a_tasks),
    Intent("tickets", r"tickets?|service requests?|breakdowns?|repairs?", "/service/tickets",
           lambda p: "Service tickets", _ticket_args, a_tickets2),
    Intent("work_orders", r"work orders?|my jobs|\bjobs\b", "/service/work-orders", lambda p: "Work orders", _wo_args,
           a_work_orders),
    Intent("stock", r"low stock|stock alerts?|reorder|running (out|low)|out of stock|inventory alerts?|below .*reorder",
           "/inventory/alerts", lambda p: "Low stock", answer=a_stock),
    Intent("inventory", r"inventory|stock level|stock on hand|in stock", "/inventory/summary", lambda p: "Stock summary"),
    Intent("quotes", r"quotations?|quotes?\b", "/quotations", lambda p: "Quotations", lambda t, p: {"limit": 500}, a_quotes2),
    Intent("leads", r"\bleads?\b|inquir(y|ies)|enquir(y|ies)", "/marketing/leads", lambda p: "Marketing leads",
           lambda t, p: {"limit": 500}, a_leads),
    Intent("purchase_rfqs", r"rfqs?\b.*(suppliers?|repl|respon|quoted|waiting)|(suppliers?|repl).*\brfqs?\b", "/purchasing/rfqs",
           lambda p: "Supplier RFQs", answer=a_purchase_rfqs),
    Intent("rfq_inbox", r"\brfqs?\b|requests? for quot", "/comms/messages", lambda p: "RFQs in the inbox",
           lambda t, p: {"category": "rfq", "mine": _mine(t) or None, "limit": 200}, a_inbox),
    Intent("complaints", r"complain", "/comms/messages", lambda p: "Customer complaints in the inbox",
           lambda t, p: {"category": "complaint", "mine": _mine(t) or None, "limit": 200}, a_inbox),
    Intent("pos", r"purchase orders?|\bpos?\b", "/purchasing/orders", lambda p: "Purchase orders",
           lambda t, p: {"limit": 500, "q": (customer_name(t) or None)}, a_pos),
    Intent("to_ship", r"(need|have|ready) to ship|ship (today|now)|ready for (dispatch|shipping)|to dispatch",
           "/logistics/orders", lambda p: "Orders ready to ship", lambda t, p: {"status": "ready,partially_shipped"}, a_to_ship),
    Intent("shipments", r"shipments?|deliver(y|ies|ed)|arriv|customs|tracking", "/logistics/shipments",
           lambda p: f"Shipments, {p.label}" if p else "Shipments", answer=a_shipments2),
    Intent("orders", r"sales orders?|\borders?\b", "/logistics/orders", lambda p: "Sales orders", lambda t, p: {"limit": 20}),
    Intent("expense_approvals", r"(claims?|expenses?).*(approv|waiting for me)|approv.*(claims?|expenses?)", "/expenses/approvals",
           lambda p: "Claims and advances waiting for you", answer=a_approvals),
    Intent("approvals", r"approvals?|waiting (for|on) me|need my (ok|approval)|to approve", "/approvals/inbox",
           lambda p: "Requests waiting for your approval", answer=a_approvals),
    Intent("ai_reviews", r"ai review|review queue|needs a look", "/ai/reviews", lambda p: "Items waiting for a person to check"),
    Intent("leave_who", r"who('s| is| are)? (on|off on) leave|on leave|out of (the )?office|away (next|this)", "/hr/leave",
           lambda p: f"Approved leave, {p.label}", lambda t, p: {"status": "approved"}, a_leave_who,
           default=lambda: P.parse_period("this week")),
    Intent("leave_mine", r"leave balance|my leave|leave (do i|left)|vacation|days off|sick leave|approves my", "/hr/me/leave",
           lambda p: "Your leave", answer=a_leave_mine),
    Intent("payslips", r"payslips?|my pay\b|pay ?day|salary|net pay", "/hr/me/payslips", lambda p: "Your payslips", answer=a_payslips),
    Intent("attendance_mine", r"my attendance|timesheet|clock.?in (history|record)|was i late", "/hr/me/attendance",
           lambda p: "Your attendance"),
    Intent("claims", r"expense claims?|\bclaims?\b|expenses|reimburse", "/expenses/claims", lambda p: "Your expense claims",
           lambda t, p: {"scope": "mine", "limit": 20}, a_claims),
    Intent("visits", r"visits?|field sales|visited", "/field/visits", lambda p: f"Visits, {p.label}" if p else "Visits",
           lambda t, p: {"mine": True if _mine(t) and not _person(t) else None, "limit": 500}, a_visits2),
    Intent("cross_sell", r"cross.?sell|upsell", "/intel/cross-sell", lambda p: "Cross-sell ideas"),
    Intent("competitors", r"competitors?", "/intel/competitors", lambda p: "Competitors"),
    Intent("markets", r"market (trend|news)|markets?\b", "/intel/market-trends", lambda p: "Market news", lambda t, p: {"limit": 10}),
    Intent("briefs", r"\bbriefs?\b", "/intel/briefs", lambda p: "Briefs"),
    Intent("inbox", r"inbox|emails?|messages?", "/comms/messages", lambda p: "Your inbox",
           lambda t, p: {"limit": 50, "mine": _mine(t) or None}, a_inbox),
    Intent("notifications", r"notifications?|alerts?\b", "/notifications", lambda p: "Your alerts"),
]

BY_KEY = {i.key: i for i in INTENTS}

# a question that only names a period ("and February?", "what about next quarter") continues the previous one
FOLLOW_UP = re.compile(r"^\s*(and|what about|how about|same for|now|also)?\s*(for|in|the)?\s*"
                       r"([a-z0-9 ]{2,30})\s*\??\s*$", re.I)
NAMED = re.compile(r"\b(?:customer|client|account|company)\s+(?:called|named)?\s*([A-Z][\w&.' -]{2,60})")


PERIOD_WORDS = set("""and what about how same for now also in the of a for next last this coming previous past today tomorrow
yesterday week weeks month months quarter quarters year years q1 q2 q3 q4 h1 h2 ytd mtd to from until through january february march
april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec""".split())


def _only_period(text: str) -> bool:
    """'and February?', 'what about next quarter', 'Q1 2027': nothing but a period. 'website leads this week' is a
    new question, not a follow-up."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return bool(words) and all(w in PERIOD_WORDS or w.isdigit() for w in words)


def match(text: str, last_key: str | None = None) -> tuple[Intent, P.Period | None] | None:
    low = text.lower().replace("’", "'")
    for it in INTENTS:
        if re.search(it.rx, low):
            p = P.parse_period(text, it.prefer) or (it.default() if it.default else None)
            return it, p
    if last_key and last_key in BY_KEY and FOLLOW_UP.match(text) and _only_period(text):
        it = BY_KEY[last_key]
        p = P.parse_period(text, it.prefer)
        if p:
            return it, p
    return None


SKIP_NAMES = {"I", "JB", "AI", "Singapore", "Thailand", "Philippines", "December", "January", "Treasury"}


def customer_name(text: str) -> str | None:
    """'tell me about customer Cavite Test Services' -> 'Cavite Test Services'. Only an explicit name, never the rest
    of a question (that was how 'what clients are due for repairs' became a search for 'are upcoming due repairs').
    Document words ('open POs for Advantest') are skipped: the name is the next capitalised words."""
    word = r"[A-Z][\w&.'-]+"
    cands = [m.group(1) for m in [NAMED.search(text)] if m]
    cands += [m.group(1) for m in re.finditer(rf"\b(?:about|for|on|show me|open|to|with|at)\s+({word}(?:\s+{word}){{0,4}})", text)]
    cands += [m.group(1) for m in [re.search(rf"^\s*({word}(?:\s+{word}){{0,4}})(?:'s)?\s+(?:contacts?|details|account)\b", text)] if m]
    for c in cands:
        name = re.sub(r"'s$", "", c.strip(" ?.,"))
        first = name.split()[0]
        if first in SKIP_NAMES or re.fullmatch(r"[A-Z]{2,5}s?", first):  # POs, PRs, RFQs, SKUs
            continue
        return name
    return None
