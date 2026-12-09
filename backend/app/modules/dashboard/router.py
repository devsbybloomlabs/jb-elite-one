"""CEO dashboard v1 (CEO-01): sales, open quotations, POs, deliveries and inventory, with a question bar.

All amounts are rolled up in PHP at the latest BSP rate. P7 adds the full CEO view (`ceo.py`), the daily
digest (`digest.py`), the management advisor behind the question bar (`advisor.py`) and the management
reports (`reports.py`); this file keeps the v1 figures they build on.
"""

import re
from datetime import timedelta

from fastapi import APIRouter, Depends

from app.core.dates import local_today, month_start, utc_midnight
from app.core.db import db
from app.core.ids import now
from app.core.money import from_minor
from app.core.rbac import can, require, scope_filter
from app.modules.common import PhpConverter
from app.modules.inventory.stock import tier

router = APIRouter(tags=["dashboard"])
# P21: one definition each, in dashboard/common (quotations' own from sales/quotations.REPORT_OPEN)
from app.modules.dashboard.common import OPEN_PO, OPEN_Q, OPEN_SO  # noqa: E402,F401






async def metrics(user: dict) -> dict:
    scope = scope_filter(user)
    php = PhpConverter()  # rounds, and respects each currency's minor-unit exponent
    today = local_today()
    this_m, last_m = month_start(today), month_start(today, 1)

    months = [month_start(today, i) for i in range(11, -1, -1)]
    sales_by_month = {m.isoformat(): 0 for m in months}
    sales_mtd = sales_last = sales_last_same = 0
    async for so in db.sales_orders.find({**scope, "created_at": {"$gte": utc_midnight(months[0])}}, {"total_minor": 1, "currency": 1, "created_at": 1}):
        v = await php(so["total_minor"], so["currency"])
        d = so["created_at"].date()
        sales_by_month[month_start(d).isoformat()] += v
        if d >= this_m:
            sales_mtd += v
        elif d >= last_m:
            sales_last += v
            if d.day <= today.day:
                sales_last_same += v

    quotes, q_value, q_pending = [], 0, 0
    async for q in db.quotations.find({**scope, "status": {"$in": OPEN_Q}},
                                     {"number": 1, "customer_name": 1, "status": 1, "total_minor": 1, "currency": 1,
                                      "valid_until": 1}).sort("created_at", -1):
        v = await php(q["total_minor"], q["currency"])
        q_value += v
        q_pending += q["status"] == "pending_approval"
        quotes.append({"id": q["_id"], "number": q["number"], "customer": q["customer_name"], "status": q["status"],
                       "total_minor": q["total_minor"], "currency": q["currency"], "php_minor": v,
                       "valid_until": q.get("valid_until")})

    po_value = po_count = po_late = 0
    async for po in db.purchase_orders.find({**scope, "status": {"$in": OPEN_PO}}, {"total_minor": 1, "currency": 1, "committed_date": 1}):
        po_count += 1
        po_value += await php(po["total_minor"], po["currency"])
        po_late += po["committed_date"] < today.isoformat()

    deliveries, due_14 = [], (today + timedelta(days=14)).isoformat()
    so_open = so_late = so_due = so_awaiting = 0
    async for so in db.sales_orders.find({**scope, "status": {"$in": OPEN_SO}},  # only what the tile shows (PLT-09)
                                         {"number": 1, "customer_name": 1, "status": 1, "committed_date": 1,
                                          "at_risk": 1}).sort("committed_date", 1):
        so_open += 1
        late = so["committed_date"] < today.isoformat()
        so_late += late
        so_due += (not late) and so["committed_date"] <= due_14
        so_awaiting += so["status"] == "awaiting_stock"
        deliveries.append({"id": so["_id"], "number": so["number"], "customer": so["customer_name"], "status": so["status"],
                           "committed_date": so["committed_date"], "late": late, "at_risk": so.get("at_risk", False)})
    on_time = total_delivered = 0
    async for so in db.sales_orders.find({**scope, "status": "delivered", "delivered_date": {"$gte": (today - timedelta(days=90)).isoformat()}},
                                         {"delivered_date": 1, "committed_date": 1}):
        total_delivered += 1
        on_time += so["delivered_date"] <= so["committed_date"]

    inv_value, urgent, standard, by_loc = 0, 0, 0, {}
    async for r in db.inventory_items.find(scope):
        v = await php((r.get("unit_cost") or 0) * r.get("qty_on_hand", 0), r.get("currency") or "PHP")
        inv_value += v
        t = tier(r)
        urgent += t == "urgent"
        standard += t == "standard"
        loc = by_loc.setdefault(r["location"], {"location": r["location"], "value_php_minor": 0, "low": 0})
        loc["value_php_minor"] += v
        loc["low"] += 1 if t else 0

    pipeline = []
    async for g in db.opportunities.aggregate([{"$match": scope}, {"$group": {"_id": "$stage", "n": {"$sum": 1}}}]):
        pipeline.append({"stage": g["_id"], "count": g["n"]})

    delta = round((sales_mtd - sales_last_same) / sales_last_same * 100, 1) if sales_last_same else None
    return {
        "as_of": now(), "currency": "PHP",
        "kpis": [
            {"key": "sales_mtd", "label": "Bookings this month", "value_minor": sales_mtd, "delta_pct": delta,
             "sub": "vs same point last month", "spark": list(sales_by_month.values())[-9:],
             # SVC-02 / P21 D: every figure opens the list filtered to exactly what it counts
             "link": f"/logistics?status=&from={this_m.isoformat()}"},
            {"key": "open_quotes", "label": "Open quotations", "value_minor": q_value, "count": len(quotes),
             "sub": f"{q_pending} waiting for approval", "link": f"/sales/quotations?status={','.join(OPEN_Q)}"},
            {"key": "open_pos", "label": "Open purchase orders", "value_minor": po_value, "count": po_count,
             "sub": f"{po_late} past supplier date", "link": f"/purchasing/orders?status={','.join(OPEN_PO)}"},
            {"key": "deliveries", "label": "Open deliveries", "count": so_open,
             "sub": f"{so_late} late, {so_due} due in 14 days", "link": f"/logistics?status={','.join(OPEN_SO)}"},
            {"key": "inventory", "label": "Inventory value", "value_minor": inv_value,
             "sub": f"{urgent} urgent, {standard} low", "link": "/inventory?in_stock=1"},
        ],
        "sales_by_month": [{"month": k, "php_minor": v} for k, v in sales_by_month.items()],
        "sales": {"mtd_minor": sales_mtd, "last_month_minor": sales_last},
        "quotations": {"open": len(quotes), "value_minor": q_value, "pending_approval": q_pending, "items": quotes[:8]},
        "purchase_orders": {"open": po_count, "value_minor": po_value, "late": po_late},
        "deliveries": {"open": so_open, "late": so_late, "due_14": so_due, "awaiting_stock": so_awaiting,
                       "on_time_pct_90d": round(on_time / total_delivered * 100) if total_delivered else None,
                       "items": sorted(deliveries, key=lambda d: (not d["late"], d["committed_date"]))[:8]},
        "inventory": {"value_minor": inv_value, "urgent": urgent, "standard": standard,
                      "locations": sorted(by_loc.values(), key=lambda x: x["location"])},
        "pipeline": pipeline,
    }


async def service_fields(user: dict) -> dict:
    """P6: today's after-work reports and open/at-risk service tickets, for users who can see service (or the CEO)."""
    if not (await can(user, "service", "view") or "ceo" in (user.get("role_ids") or [])):
        return {}
    from app.modules.service import reports, sla  # late import: service imports sales, which the dashboard predates
    scope = scope_filter(user)
    c = await sla.counts(scope)
    from app.core.dates import local_today
    today = local_today().isoformat()  # reports carry digest_date in the company timezone
    return {"service_reports_today": await reports.digest_items(today, scope, limit=10),
            "service_reports_today_count": await db.service_reports.count_documents({**scope, "digest_date": today}),
            "service_open_tickets": c["open"], "service_sla_at_risk": c["at_risk"], "service_sla_breached": c["breached"]}


@router.get("/dashboard")
async def dashboard(user: dict = Depends(require("dashboard"))):
    return {**await metrics(user), **await service_fields(user)}


def _php(minor: int) -> str:
    return f"PHP {from_minor(minor, 'PHP'):,.0f}"


INTENTS = [
    (r"\b(late|delay|overdue|behind)\b", "late"),
    (r"\b(quot|proposal)", "quotes"),
    (r"\b(purchase|supplier|po\b|pos\b|procure)", "pos"),
    (r"\b(deliver|ship|order)", "deliveries"),
    (r"\b(stock|inventory|warehouse|reorder|low)", "inventory"),
    (r"\b(sales|revenue|sold|bookings?)\b", "sales"),
    (r"\b(pipeline|opportunit|rfq)", "pipeline"),
    # P7 advisor topics (the v1 keyword answer ignores them)
    (r"\b(targets?\b|quotas?\b|goals?\b|plan\b|gap\b|forecast|below\b|short)", "target"),
    (r"\b(cash|collect|receivabl|payabl|profit|margin|invoice)", "finance"),
    (r"\b(service|ticket|engineer|sla\b|machine|repair|breakdown)", "service"),
    (r"\b(competitor|competition|rival)", "competitors"),
    (r"\b(should|recommend|advice|advise|priorit|focus|improve)", "advice"),
]


def parts(m: dict) -> dict[str, str]:
    """One plain sentence per topic, from the dashboard figures (also the facts the advisor cites)."""
    s, d, qt, po, inv = m["sales"], m["deliveries"], m["quotations"], m["purchase_orders"], m["inventory"]
    return {
        "sales": f"Bookings (customer orders) this month are {_php(s['mtd_minor'])} (last month closed at {_php(s['last_month_minor'])}).",
        "quotes": f"{qt['open']} quotations are open worth {_php(qt['value_minor'])}; {qt['pending_approval']} are waiting for approval.",
        "pos": f"{po['open']} purchase orders are open worth {_php(po['value_minor'])}; {po['late']} are past the supplier's committed date.",
        "deliveries": f"{d['open']} customer orders are open: {d['late']} late, {d['due_14']} due in the next 14 days, "
                      f"{d['awaiting_stock']} waiting for stock."
                      + (f" On-time delivery over 90 days is {d['on_time_pct_90d']}%." if d["on_time_pct_90d"] is not None else ""),
        "inventory": f"Inventory is worth {_php(inv['value_minor'])} at cost; {inv['urgent']} lines are out of or below safety stock "
                     f"and {inv['standard']} are at the reorder point.",
        "pipeline": "Pipeline: " + ", ".join(f"{p['count']} {p['stage']}" for p in m["pipeline"]) + ".",
    }


def late_text(m: dict) -> str:
    d, po = m["deliveries"], m["purchase_orders"]
    late = [x for x in d["items"] if x["late"]]
    text = f"{d['late']} orders are past their committed date and {po['late']} supplier POs are overdue."
    if late:
        text += " Oldest: " + ", ".join(f"{x['number']} ({x['customer']}, due {x['committed_date']})" for x in late[:3]) + "."
    return text


def topics_for(question: str) -> list[str]:
    q = question.lower()
    return [name for rx, name in INTENTS if re.search(rx, q)]


def answer(question: str, m: dict) -> dict:
    """Keyword answer from the dashboard figures: the fallback when the advisor's model call fails."""
    hits = topics_for(question)
    if "late" in hits:
        return {"answer": late_text(m), "topics": ["late"], "confident": True}
    p = parts(m)
    topics = [t for t in hits if t in p]
    if not topics:
        return {"answer": "I can answer about sales, quotations, purchase orders, deliveries, inventory and the pipeline. "
                          "Try \"Which orders are late?\" or \"How much is in open quotations?\"", "topics": [], "confident": False}
    return {"answer": " ".join(p[t] for t in dict.fromkeys(topics)), "topics": topics, "confident": True}


# P7 (CEO-02..08, AI-06): the full CEO view, the daily digest, the advisor behind /dashboard/ask and the
# management reports. Imported last because they use the helpers above.
from app.modules.dashboard import advisor, ceo, digest, reports, simple  # noqa: E402

for _m in (ceo, digest, advisor, reports, simple):
    router.include_router(_m.router)
