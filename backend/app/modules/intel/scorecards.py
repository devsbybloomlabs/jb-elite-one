"""Customer scorecards (PUR-08, customer side): payment, revenue and growth weighted by `scorecard_criteria`
(PLACEHOLDER until JB Elite's criteria arrive). Supplier scorecards live in modules/purchasing/supplier_intel.py.

- payment: average days paid after the due date on paid invoices (100 when on time, minus 3 points per day late)
- revenue: last 12 months of POs in PHP, as a percentile rank among scored customers
- growth: last 12 months vs the 12 before (50 = flat, +-1 point per 2% change, capped 0..100)"""

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query

from app.core.dates import local_today
from app.core.db import db
from app.core.rbac import require, scope_filter
from app.modules.common import PhpConverter
from app.modules.purchasing.supplier_intel import band, scorecard_policy

router = APIRouter(prefix="/scorecards", tags=["intel"])


@router.get("/customers")
async def customer_scorecards(user: dict = Depends(require("intel")), company_id: str | None = None,
                              q: str | None = None, limit: int = Query(200, ge=1, le=1000)):
    pol = await scorecard_policy()
    w = pol["customer"]
    today = local_today()
    y1 = (today - timedelta(days=365)).isoformat()
    y2 = (today - timedelta(days=730)).isoformat()
    sf = scope_filter(user)
    if company_id:
        sf = {**sf, "company_id": company_id if "company_id" not in sf or company_id in sf["company_id"]["$in"]
              else "__none__"}
    php = PhpConverter()
    stats: dict[str, dict] = {}

    def st(code: str, name: str | None = None, co: str | None = None) -> dict:
        s = stats.setdefault(code, {"customer_code": code, "customer_name": name, "company_id": co, "rev": 0,
                                    "prev": 0, "paid": 0, "late_days": 0})
        s["customer_name"] = s["customer_name"] or name
        s["company_id"] = s["company_id"] or co
        return s

    async for r in db.sales_orders.aggregate([
            {"$match": {**sf, "status": {"$ne": "cancelled"}, "po_date": {"$gte": y2}}},
            {"$group": {"_id": {"c": "$customer_code", "cur": "$currency"},
                        "name": {"$first": "$customer_name"}, "co": {"$first": "$company_id"},
                        "rev": {"$sum": {"$cond": [{"$gte": ["$po_date", y1]}, "$total_minor", 0]}},
                        "prev": {"$sum": {"$cond": [{"$lt": ["$po_date", y1]}, "$total_minor", 0]}}}}]):
        s = st(r["_id"]["c"], r["name"], r["co"])
        s["rev"] += await php(r["rev"], r["_id"]["cur"])
        s["prev"] += await php(r["prev"], r["_id"]["cur"])
    async for inv in db.invoices.find({**sf, "status": "paid", "paid_date": {"$gte": y2}},
                                      {"customer_code": 1, "customer_name": 1, "company_id": 1, "due_date": 1,
                                       "paid_date": 1}):
        if not inv.get("due_date") or not inv.get("customer_code"):
            continue
        s = st(inv["customer_code"], inv.get("customer_name"), inv.get("company_id"))
        s["paid"] += 1
        s["late_days"] += max(0, (date.fromisoformat(inv["paid_date"][:10]) - date.fromisoformat(inv["due_date"][:10])).days)
    if q:
        ql = q.strip().lower()
        stats = {k: v for k, v in stats.items() if ql in f"{k} {v['customer_name'] or ''}".lower()}
    revs = sorted(s["rev"] for s in stats.values())
    rows = []
    for s in stats.values():
        avg_late = round(s["late_days"] / s["paid"], 1) if s["paid"] else None
        payment = max(0.0, 100 - 3 * avg_late) if avg_late is not None else None
        below = sum(1 for v in revs if v < s["rev"])
        revenue = round(100 * below / max(1, len(revs) - 1), 1) if len(revs) > 1 else (100.0 if s["rev"] else 0.0)
        growth_pct = round(100 * (s["rev"] - s["prev"]) / s["prev"], 1) if s["prev"] else None
        growth = max(0.0, min(100.0, 50 + growth_pct / 2)) if growth_pct is not None else (75.0 if s["rev"] else None)
        parts = {"payment": payment, "revenue": revenue, "growth": growth}
        have = {k: v for k, v in parts.items() if v is not None}
        wsum = sum(float(w[k]) for k in have)
        score = round(sum(v * float(w[k]) for k, v in have.items()) / wsum, 1) if wsum else None
        rows.append({"customer_code": s["customer_code"], "customer_name": s["customer_name"],
                     "company_id": s["company_id"], "payment": payment, "revenue": revenue,
                     "growth": round(growth, 1) if growth is not None else None, "score": score,
                     "band": band(score, pol["bands"]), "revenue_12m_minor": s["rev"], "revenue_prior_12m_minor": s["prev"],
                     "growth_pct": growth_pct, "paid_invoices": s["paid"], "avg_days_late": avg_late,
                     "currency": "PHP", "link": f"/sales/customers/{s['customer_code']}"})
    rows.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0), r["customer_code"]))
    return {"items": rows[:limit], "total": len(rows), "weights": w, "bands": pol["bands"], "placeholder": True}
