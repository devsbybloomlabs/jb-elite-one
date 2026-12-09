"""P14B: the CEO dashboard's Simplified view. `GET /dashboard/simple` gives one calm page of data built from the same
figures as the full dashboard: today's headline numbers, a short plain-language account of what happened and what
needs attention, and the top three actions with a link each. Nothing here is a new source of truth."""

from fastapi import APIRouter, Depends

from app.core.db import db
from app.core import approvals as approvals_core
from app.core.dates import local_today, month_start
from app.core.rbac import require, scope_filter
from app.modules.dashboard import digest as digest_mod
from app.modules.dashboard import router as base

from app.modules.dashboard.common import OPEN_PO, OPEN_Q, OPEN_SO  # noqa: E402

router = APIRouter(tags=["dashboard"])
# SVC-02 / P21 D: each figure opens the list filtered to exactly what it counts, from the one definition of "open"
OPEN_ORDERS = f"/logistics?status={','.join(OPEN_SO)}"
LATE_ORDERS = f"{OPEN_ORDERS}&late=1"
LATE_POS = f"/purchasing/orders?status={','.join(OPEN_PO)}&late=1"


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def build_actions(m: dict, s: dict, approvals: int) -> list[dict]:
    """Candidate actions ranked by how urgent they are; the caller keeps the first three."""
    d, po, qt = m["deliveries"], m["purchase_orders"], m["quotations"]
    items = []
    if s.get("service_sla_breached"):
        items.append((0, {"title": f"{_n(s['service_sla_breached'], 'service ticket')} past the SLA",
                          "detail": "Ask the service manager who is on it and when the customer will hear back.", "link": "/service/tickets?sla=breached"}))
    if d["late"]:
        late = next((x for x in d["items"] if x["late"]), None)
        items.append((1, {"title": f"{_n(d['late'], 'customer order')} past the committed date",
                          "detail": f"Oldest is {late['number']} for {late['customer']}. Check what is holding it." if late else
                          "Check what is holding them.", "link": LATE_ORDERS}))
    if approvals:
        items.append((2, {"title": f"{_n(approvals, 'approval')} waiting for a decision",
                          "detail": "Quick sign-offs keep quotes, claims and payments moving.", "link": "/approvals?tab=inbox"}))
    if po["late"]:
        items.append((3, {"title": f"{_n(po['late'], 'supplier order')} past the supplier's date",
                          "detail": "Chase the supplier before it delays a customer order.", "link": LATE_POS}))
    if s.get("service_sla_at_risk"):
        items.append((4, {"title": f"{_n(s['service_sla_at_risk'], 'service ticket')} about to miss the SLA",
                          "detail": "Still time to reassign or call the customer.", "link": "/service/tickets?sla=at_risk"}))
    if qt["pending_approval"] and not approvals:
        items.append((5, {"title": f"{_n(qt['pending_approval'], 'quotation')} waiting for approval",
                          "detail": "Customers are waiting on these prices.", "link": "/sales/quotations?status=pending_approval"}))
    if m["inventory"]["urgent"]:
        items.append((6, {"title": f"{_n(m['inventory']['urgent'], 'stock line')} out of or below safety stock",
                          "detail": "Reorder before the next customer order needs them.", "link": "/inventory?alert=urgent"}))
    items.sort(key=lambda x: x[0])
    return [a for _, a in items][:3]


def build_summary(m: dict, s: dict, dig: dict) -> list[str]:
    sales = m["sales"]
    php = base._php
    lines = [f"Bookings (customer orders) this month are {php(sales['mtd_minor'])}, against {php(sales['last_month_minor'])} for all of last month."]
    d = m["deliveries"]
    lines.append(f"{_n(d['open'], 'customer order')} {'is' if d['open'] == 1 else 'are'} open"
                 + (f", {d['late']} of them late." if d["late"] else " and none are late."))
    c = dig["counts"]
    if c["visits"] or c["service"]:
        parts = [x for x in (c["visits"] and _n(c["visits"], "customer visit"), c["service"] and _n(c["service"], "engineer report")) if x]
        lines.append("Today the team filed " + " and ".join(parts) + ".")
    else:
        lines.append("No visit or engineer reports have been filed yet today.")
    if s.get("service_open_tickets") is not None:
        lines.append(f"{_n(s['service_open_tickets'], 'service ticket')} open"
                     + (f", {s['service_sla_at_risk']} at risk of missing the SLA." if s.get("service_sla_at_risk") else "."))
    return lines


@router.get("/dashboard/simple")
async def simple(user: dict = Depends(require("dashboard"))):
    m = await base.metrics(user)
    s = await base.service_fields(user)
    dig = await digest_mod.build(local_today(), user)
    # SVC-03: the figure is what this person can decide (the Sign-off Desk's "Waiting on me"); the rest is context
    scope = scope_filter(user)
    approvals = len(await approvals_core.waiting_on(user, scope))
    pending_all = await db.approvals.count_documents({"status": "pending", **scope})
    d, qt = m["deliveries"], m["quotations"]
    numbers = [
        {"key": "sales_mtd", "label": "Bookings this month", "value_minor": m["sales"]["mtd_minor"], "sub": "customer orders so far",
         "link": f"/logistics?status=&from={month_start(local_today()).isoformat()}"},
        {"key": "open_deliveries", "label": "Open orders", "count": d["open"], "sub": f"{d['late']} late", "tone": "red" if d["late"] else None,
         "link": OPEN_ORDERS},
        {"key": "open_quotes", "label": "Open quotations", "count": qt["open"], "value_minor": qt["value_minor"],
         "sub": f"{qt['pending_approval']} waiting for approval",
         "link": f"/sales/quotations?status={','.join(OPEN_Q)}"},
        {"key": "approvals", "label": "Waiting for your approval", "count": approvals,
         "sub": f"{pending_all} pending company-wide" if pending_all != approvals else "that is all of them",
         "link": "/approvals?tab=inbox" if approvals else "/approvals?tab=all"},
    ]
    if s.get("service_open_tickets") is not None:
        numbers.append({"key": "service", "label": "Open service tickets", "count": s["service_open_tickets"],
                        "sub": f"{s['service_sla_at_risk']} at risk, {s['service_sla_breached']} past SLA",
                        "tone": "red" if s["service_sla_breached"] else None, "link": "/service/tickets?open=1"})
    actions = build_actions(m, s, approvals)
    return {"date": local_today().isoformat(), "numbers": numbers, "summary": build_summary(m, s, dig),
            "actions": actions, "all_clear": not actions}
