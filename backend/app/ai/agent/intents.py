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
        out = [f"Sales against target, {lab}:"]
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


# ---------- the intents, most specific first ----------

PM_RX = (r"\b(pm|preventive|preventative|maintenance)\b|due for (a )?(repair|service|servicing|check)|"
         r"(repair|service|servicing|maintenance)s? (are |is )?(due|coming|upcoming)|upcoming .*(repair|servic)|"
         r"due .*(repair|servic)|needs? (a )?(service|servicing|repair)")

INTENTS: list[Intent] = [
    Intent("pm_due", PM_RX, "/service/pm", lambda p: f"Preventive maintenance due by {P.day(p.last)}",
           lambda t, p: {"overdue": True, "limit": 200} if re.search(r"overdue|missed|late", t.lower()) else
           {"due_within": _within(p), "limit": 200}, a_pm, default=_next_days(30)),
    Intent("contracts", r"contracts?\b|renewals?\b", "/service/contracts",
           lambda p: f"Service contracts ending by {P.day(p.last)}",
           lambda t, p: {"expiring_within": _within(p), "limit": 200}, a_contracts, default=_next_days(60)),
    Intent("sla", r"\bsla\b|breach|overdue tickets?|late tickets?|tickets? (at risk|overdue|late)", "/service/sla",
           lambda p: "Open tickets against their SLA", lambda t, p: {"limit": 200}, a_sla),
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
    Intent("overdue", r"overdue|past due|who owes|unpaid (customer |sales )?invoices?|collections?", "/finance/invoices",
           lambda p: "Overdue customer invoices", lambda t, p: {"overdue": True, "limit": 200}, a_overdue),
    Intent("receivables", r"owe us|owed to us|customers owe|receivables?", "/finance/overview",
           lambda p: "What customers owe us", answer=a_receivables),
    Intent("spend", r"spen[dt]|expense (categor|account)|biggest (expense|cost)|costs? (by|breakdown)|where .*money go",
           "/finance/statements/pnl", lambda p: f"Costs by account, {p.label}",
           lambda t, p: {"company_id": "consolidated", "period": p.month_key()}, a_spend, prefer="past", default=_this_month),
    Intent("profit", r"profit|margin|p ?& ?l|p and l|income statement|revenue (in|for|last|this)|how much did we (sell|make|earn)",
           "/finance/segments", lambda p: f"Revenue and profit, {p.label}",
           lambda t, p: {"by": "company", "period": p.month_key()}, a_segments, prefer="past", default=_this_month),
    Intent("top_customers", r"top (\d+ )?(customers?|clients?|accounts?)|best (customers?|clients?)|biggest (customers?|clients?)",
           "/intel/scorecards/customers", lambda p: "Customer scorecards (last 12 months)", lambda t, p: {"limit": 200},
           a_top_customers),
    Intent("ceo", r"how are (we|sales)|how('s| is) (business|sales)|company health|headline|sales (this|last|in|for)|bookings|(vs|versus|against) (the )?target\b",
           "/dashboard/ceo", lambda p: f"Company figures, {p.label}", lambda t, p: p.forecast_args(), a_ceo, prefer="past",
           default=_this_month),
    Intent("my_targets", r"my targets?|against (my )?target|my quota|how am i doing|my (sales|numbers)", "/field/targets",
           lambda p: f"Sales against target, {p.label}", lambda t, p: {"period": p.month_key()}, a_targets, prefer="past",
           default=_this_month),
    Intent("team_targets", r"targets?\b|behind|attainment|quota", "/field/targets",
           lambda p: f"Sales against target, {p.label}", lambda t, p: {"period": p.month_key()}, a_targets, prefer="past",
           default=_this_month),
    Intent("kpi_me", r"commission|my kpis?|my performance|my score|scorecard", "/kpi/me",
           lambda p: f"Your figures, {p.label}", lambda t, p: {"period": p.month_key()}, a_kpi_me, prefer="past",
           default=_this_month),
    Intent("brief", r"worry|attention|risks?\b|watch out|focus on|priorit|what needs me|anything urgent|my day|my brief",
           "/activity/brief", lambda p: "Your brief for today", answer=a_brief),
    Intent("headcount", r"how many (employees|people|staff)|headcount|employee count|number of (employees|staff)",
           "/hr/employees", lambda p: "Active employees", lambda t, p: {"status": "active", "limit": 2000}, a_headcount),
    Intent("board", r"who (was|is|came|clocked in) late|late today|who('s| is| are)? (in|absent|present) today|"
           r"(hasn'?t|haven'?t|has not|have not|not yet|yet to) clock|who clocked in|attendance (board|today)|absent today",
           "/hr/attendance/board", lambda p: "Today's attendance board", answer=a_board),
    Intent("clock_me", r"(did|have) i (clock|punch)|am i (clocked|punched)|my clock.?in (today|time)|when did i clock",
           "/hr/me/attendance", lambda p: "Your attendance today", answer=a_clock_me),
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
           lambda p: "Open service tickets", lambda t, p: {"open": True, "limit": 20}, a_tickets),
    Intent("work_orders", r"work orders?|my jobs", "/service/work-orders", lambda p: "Work orders",
           lambda t, p: {"open": True, "limit": 20}),
    Intent("stock", r"low stock|stock alerts?|reorder|running (out|low)|out of stock|inventory alerts?|below .*reorder",
           "/inventory/alerts", lambda p: "Low stock", answer=a_stock),
    Intent("inventory", r"inventory|stock level|stock on hand|in stock", "/inventory/summary", lambda p: "Stock summary"),
    Intent("quiet_deals", r"(going|gone|went) quiet|stale|stuck deals?", "/opportunities/summary",
           lambda p: "Deals and how they are moving", lambda t, p: {"mine": _mine(t)}, a_pipeline),
    Intent("pipeline", r"pipeline|opportunit|deals?\b|win rate|conversion", "/opportunities/summary",
           lambda p: "Deals and how they are moving", lambda t, p: {"mine": _mine(t)}, a_pipeline),
    Intent("quotes", r"quotations?|quotes?\b", "/quotations", lambda p: "Quotations",
           lambda t, p: {"status": "sent", "limit": 100} if re.search(r"waiting|sent|pending|follow", t.lower()) else {"limit": 20},
           a_quotes),
    Intent("late_pos", r"(late|overdue|delayed) (purchase orders?|pos?)|(purchase orders?|pos?) .*(late|overdue|delayed)|supplier.*late",
           "/purchasing/orders", lambda p: "Purchase orders against their committed dates", lambda t, p: {"limit": 200}, a_late_pos),
    Intent("shipments", r"shipments?|deliver(y|ies)|arriv", "/logistics/shipments", lambda p: f"Shipments, {p.label}" if p else "Shipments",
           answer=a_shipments, default=lambda: P.parse_period("this week")),
    Intent("orders", r"sales orders?|\borders?\b", "/logistics/orders", lambda p: "Sales orders", lambda t, p: {"limit": 20}),
    Intent("pos", r"purchase orders?|\bpos?\b|suppliers?", "/purchasing/orders", lambda p: "Purchase orders",
           lambda t, p: {"limit": 200}, a_late_pos),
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
    Intent("visits", r"visits?|field sales|visited", "/field/visits", lambda p: f"Your visits, {p.label}" if p else "Your visits",
           lambda t, p: {"mine": True, "limit": 200}, a_visits),
    Intent("cross_sell", r"cross.?sell|upsell", "/intel/cross-sell", lambda p: "Cross-sell ideas"),
    Intent("competitors", r"competitors?", "/intel/competitors", lambda p: "Competitors"),
    Intent("markets", r"market (trend|news)|markets?\b", "/intel/market-trends", lambda p: "Market news", lambda t, p: {"limit": 10}),
    Intent("briefs", r"\bbriefs?\b", "/intel/briefs", lambda p: "Briefs"),
    Intent("inbox", r"inbox|emails?|messages?", "/comms/messages", lambda p: "Your inbox", lambda t, p: {"limit": 20}),
    Intent("notifications", r"notifications?|alerts?\b", "/notifications", lambda p: "Your alerts"),
]

BY_KEY = {i.key: i for i in INTENTS}

# a question that only names a period ("and February?", "what about next quarter") continues the previous one
FOLLOW_UP = re.compile(r"^\s*(and|what about|how about|same for|now|also)?\s*(for|in|the)?\s*"
                       r"([a-z0-9 ]{2,30})\s*\??\s*$", re.I)
NAMED = re.compile(r"\b(?:customer|client|account|company)\s+(?:called|named)?\s*([A-Z][\w&.' -]{2,60})")


def match(text: str, last_key: str | None = None) -> tuple[Intent, P.Period | None] | None:
    low = text.lower()
    for it in INTENTS:
        if re.search(it.rx, low):
            p = P.parse_period(text, it.prefer) or (it.default() if it.default else None)
            return it, p
    if last_key and last_key in BY_KEY and FOLLOW_UP.match(text):
        it = BY_KEY[last_key]
        p = P.parse_period(text, it.prefer)
        if p:
            return it, p
    return None


def customer_name(text: str) -> str | None:
    """'tell me about customer Cavite Test Services' -> 'Cavite Test Services'. Only an explicit name, never the rest
    of a question (that was how 'what clients are due for repairs' became a search for 'are upcoming due repairs')."""
    m = NAMED.search(text) or re.search(r"\b(?:about|for|on)\s+([A-Z][\w&.'-]+(?:\s+[A-Z][\w&.'-]+){0,4})", text)
    return m.group(1).strip(" ?.") if m else None
