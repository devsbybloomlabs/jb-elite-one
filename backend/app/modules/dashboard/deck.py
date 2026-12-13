"""P21 D: the Command Deck Full view as four slides (Sales, Money, Operations, People).

Each slide is a short list of tiles built from the CEO view's own figures (`ceo.ceo_view`), so a tile never counts
anything the headline, operations or performance sections do not. Every count or amount carries `link`: the list
filtered to exactly what it counts (SVC-02), with the period and, when one company is in view, the company. Treasury
lists work one company at a time, so a money figure that spans several companies carries `parts` instead: one entry
per company, each linking to that company's list. Rates (attainment, attendance, win rate) are `kind: "rate"` and link
to the report they come from.

What a link cannot carry: a product line narrows the line-level figures (bookings, open orders, quotations, POs) but the
lists show whole documents, and a department narrows only the people figures. The slide says so through the filter
notes the CEO view already returns.
"""

from urllib.parse import urlencode

from app.core.dates import local_today
from app.modules.dashboard import common as c
from app.modules.dashboard.common import Filters

SLIDES = (("sales", "Sales"), ("money", "Money"), ("operations", "Operations"), ("people", "People"))


def link(path: str, **params) -> str:
    """A list path with its filters; empty values are dropped, commas stay readable."""
    p = {k: ("1" if v is True else v) for k, v in params.items() if v not in (None, "", False)}
    return f"{path}?{urlencode(p, safe=',')}" if p else path


def _one(f: Filters) -> str | None:
    return f.company_ids[0] if len(f.companies) == 1 else None


def _pct_of(value: int | None, target: int | None) -> str | None:
    return f"{round(value / target * 100)}% of target" if target and value is not None else None


def _rate(v) -> str:
    return "n/a" if v is None else f"{v}%"


def _short(co: dict) -> str:
    return co.get("country") or co["_id"]


def _n(n: int, one: str) -> str:
    return f"{n} {one if n == 1 else one + 's'}"


def sales(f: Filters, head: dict, ops: dict, perf: dict) -> list[dict]:
    co, last = _one(f), c.last_day(f.end)
    bk = head["bookings"]
    tiles = [{"key": "bookings", "label": "Bookings", "value_minor": bk["value_minor"],
              "sub": _pct_of(bk["value_minor"], bk.get("target_minor")) or "no target set",
              "link": link("/logistics", booked=True, po_from=f.start, po_to=last, company_id=co)}]
    qt = ops.get("quotations")
    if qt:
        open_q = ",".join(c.OPEN_Q)
        tiles += [
            {"key": "open_quotes", "label": "Open quotations", "count": qt["open"], "value_minor": qt["value_minor"],
             "sub": f"worth {c.peso(qt['value_minor'])}", "link": link("/sales/quotations", status=open_q, company_id=co)},
            {"key": "quotes_pending", "label": "Quotations waiting for approval", "count": qt["pending_approval"],
             "sub": "customers are waiting on these prices",
             "link": link("/sales/quotations", status="pending_approval", company_id=co)},
        ]
    vc = perf.get("visit_conversion")
    if vc:
        tiles.append({"key": "quote_win_rate", "kind": "rate", "label": "Quote win rate", "count": _rate(vc.get("quote_win_rate_pct")),
                      "sub": f"{_n(vc.get('quotes') or 0, 'quote')}, {_n(vc.get('pos') or 0, 'PO')}", "link": "/kpi/funnel"})
    return tiles


def money(f: Filters, head: dict, ops: dict) -> list[dict]:
    if "revenue" not in head:
        return []
    co, last, today = _one(f), c.last_day(f.end), local_today().isoformat()
    group = co or "consolidated"
    pnl = link("/finance/statements", kind="pnl", company=group, period=f.label)
    rev, gp, cash = head["revenue"], head["gross_profit"], head["cash"]
    by_co = ops.get("money_by_company") or {}

    def parts(field: str, path: str, **params) -> list[dict] | None:
        if co:
            return None
        return [{"key": x["_id"], "label": _short(x), "value_minor": (by_co.get(x["_id"]) or {}).get(field, 0),
                 "link": link(path, company=x["_id"], **params)} for x in f.companies]

    def tile(key, label, value, sub, path, field, **params):
        t = {"key": key, "label": label, "value_minor": value, "sub": sub}
        if co:
            t["link"] = link(path, company=co, **params)
        else:
            t["parts"] = parts(field, path, **params)
        return t

    col, ar, ap = ops["collections"], ops["receivables"], ops["payables"]
    return [
        {"key": "revenue", "label": "Revenue", "value_minor": rev["value_minor"],
         "sub": _pct_of(rev["value_minor"], rev.get("target_minor")) or "no target set", "link": pnl},
        {"key": "gross_profit", "label": "Gross profit", "value_minor": gp["value_minor"],
         "sub": f"{gp['margin_pct']}% margin" if gp.get("margin_pct") is not None else "no revenue yet", "link": pnl},
        {"key": "cash", "label": "Cash", "value_minor": cash["value_minor"],
         "sub": ("above the floor" if (cash.get("delta_pct") or 0) >= 0 else "below the floor") if cash.get("target_minor") else "no floor for one company",
         "tone": "amber" if cash.get("target_minor") and (cash.get("delta_pct") or 0) < 0 else None,
         "link": link("/finance/statements", kind="balance-sheet", company=group, as_of=min(last, today))},
        tile("collections", "Collections this period", col["collected_minor"], _n(col['receipts'], 'receipt'),
             "/finance/receipts", "collected", date_from=f.start, date_to=last),
        tile("receivables", "Receivables", ar["open_minor"], f"{c.peso(ar['overdue_minor'])} overdue ({_n(col['overdue_count'], 'invoice')})",
             "/finance/sales-invoices", "receivables", status="open"),
        tile("payables", "Payables", ap["open_minor"], f"{c.peso(ap['due_30_minor'])} due in 30 days",
             "/finance/purchase-invoices", "payables", status="open"),
    ]


def operations(f: Filters, ops: dict, perf: dict) -> list[dict]:
    co = _one(f)
    open_so, open_po = ",".join(c.OPEN_SO), ",".join(c.OPEN_PO)
    d, po, inv = ops["deliveries"], ops["purchase_orders"], ops["inventory"]
    tiles = [
        {"key": "open_orders", "label": "Open orders", "count": d["open"],
         "sub": f"{d['due_14']} due in 14 days, {d['awaiting_stock']} waiting for stock",
         "link": link("/logistics", status=open_so, company_id=co)},
        {"key": "late_orders", "label": "Late orders", "count": d["late"], "tone": "red" if d["late"] else None,
         "sub": "past the date promised to the customer", "link": link("/logistics", status=open_so, late=True, company_id=co)},
        {"key": "open_pos", "label": "Open purchase orders", "count": po["open"], "value_minor": po["value_minor"],
         "sub": f"worth {c.peso(po['value_minor'])}",
         "link": link("/purchasing/orders", status=open_po, supplier_code=f.supplier, company_id=co)},
        {"key": "late_pos", "label": "Late purchase orders", "count": po["late"], "tone": "red" if po["late"] else None,
         "sub": "past the supplier's committed date",
         "link": link("/purchasing/orders", status=open_po, late=True, supplier_code=f.supplier, company_id=co)},
        {"key": "stock_urgent", "label": "Stock below safety level", "count": inv["urgent"], "tone": "amber" if inv["urgent"] else None,
         "sub": f"{inv['standard']} more at the reorder point",
         "link": link("/inventory", alert="urgent", category=f.product_line, company_id=co)},
        {"key": "inventory_value", "label": "Inventory value", "value_minor": inv["value_minor"], "sub": "stock on hand at cost",
         "link": link("/inventory", in_stock=True, category=f.product_line, company_id=co)},
    ]
    stuck = (ops.get("stuck_approvals") or {}).get("count", 0)
    if stuck:  # FLOW4-1: only when something is stuck; the list is the Sign-off Desk filtered to those steps
        tiles.append({"key": "no_approver", "label": "Approvals with no approver", "count": stuck, "tone": "red",
                      "sub": "nobody holds the role for the step; the CEO can decide them",
                      "link": link("/approvals", tab="all", stuck=True, company_id=co)})
    svc = perf.get("service")
    if svc:
        tiles += [
            {"key": "open_tickets", "label": "Open service tickets", "count": svc["open_tickets"],
             "sub": f"{svc['sla_at_risk']} about to miss the SLA",
             "link": link("/service/tickets", open=True, company_id=co)},
            {"key": "tickets_past_sla", "label": "Tickets past the SLA", "count": svc["sla_breached"],
             "tone": "red" if svc["sla_breached"] else None, "sub": "the customer is waiting longer than promised",
             "link": link("/service/tickets", sla="breached", company_id=co)},
        ]
    return tiles


def people(f: Filters, perf: dict) -> list[dict]:
    co = _one(f)
    k, comm = perf.get("kpis"), perf.get("commissions")
    tiles = []
    if k:
        tiles += [
            {"key": "attainment", "kind": "rate", "label": "Sales target attainment", "count": _rate((k.get("sales") or {}).get("attainment_pct")),
             "sub": "bookings against the reps' targets", "link": "/kpi"},
            {"key": "attendance", "kind": "rate", "label": "Attendance", "count": _rate((k.get("people") or {}).get("attendance_rate_pct")),
             "sub": f"{(k.get('people') or {}).get('late_count') or 0} late clock-ins", "link": "/kpi"},
        ]
    if comm:
        months = {"period_from": f.start[:7], "period_to": c.last_day(f.end)[:7], "company_id": co}
        from app.modules.dashboard.ceo import COMMISSION_EARNED, COMMISSION_PENDING
        tiles += [
            {"key": "commissions_earned", "label": "Commissions earned", "value_minor": comm["total_minor"],
             "sub": "approved, in payroll or paid runs", "link": link("/kpi/commissions", status=",".join(COMMISSION_EARNED), **months)},
            {"key": "commissions_pending", "label": "Commissions pending approval", "value_minor": comm["pending_minor"],
             "sub": "draft or submitted runs", "link": link("/kpi/commissions", status=",".join(COMMISSION_PENDING), **months)},
        ]
    return tiles


def build(f: Filters, headline: list[dict], ops: dict, perf: dict) -> list[dict]:
    head = {h["key"]: h for h in headline}
    tiles = {"sales": sales(f, head, ops, perf), "money": money(f, head, ops),
             "operations": operations(f, ops, perf), "people": people(f, perf)}
    return [{"key": k, "label": label, "tiles": tiles[k]} for k, label in SLIDES if tiles[k] or k != "money"]
