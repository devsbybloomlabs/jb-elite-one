"""Supplier intelligence (PUR-04, PUR-07, PUR-08 supplier side). Mounted under /api/purchasing.

- PUR-04 `delay_buffer(code)`: recent-weighted percentile of how late a supplier's deliveries arrive; logistics adds it
  to customer ETAs (`logistics/orders.assess_risk`). Rule `delay_buffer_policy`.
- PUR-07 weekly job `supplier_performance_check`: flags recurring late or defective deliveries in `supplier_flags`
  and notifies purchasing managers once per flag. Rule `supplier_flag_policy`. Defects are read from an optional
  `rejected_qty` (with `defect_reason`) on goods receipt lines or purchase order lines; the receipt form does not
  record them yet (see docs/CLIENT-BLOCKERS.md / the P7 report).
- PUR-08 `GET /purchasing/scorecards`: delivery, pricing and support scores weighted by `scorecard_criteria`.
All rules are PLACEHOLDER until JB Elite's criteria arrive."""

import math
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit, jobs
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require
from app.modules.common import actor, out
from app.modules.intel.rules import DEFAULT_DELAY_BUFFER, DEFAULT_SCORECARD, DEFAULT_SUPPLIER_FLAGS
from app.rules import get

router = APIRouter(prefix="/purchasing", tags=["purchasing"])

register(Dataset("supplier_flags", "Supplier performance flags", "supplier_flags", "purchasing",
                 [("supplier_code", "Supplier code"), ("supplier_name", "Supplier"), ("kind", "Flag"),
                  ("count", "Count"), ("window_days", "Window (days)"), ("status", "Status"),
                  ("created_at", "Raised", "date"), ("resolved_at", "Resolved", "date")],
                 sort=[("created_at", -1)]))


async def _deliveries(code: str, since: str | None = None) -> list[dict]:
    """Received PO lines for a supplier: {po, po_id, sku, committed, actual, days_late}."""
    rows = []
    q = {"supplier_code": code, "lines.actual_date": {"$exists": True}}
    async for po in db.purchase_orders.find(q, {"number": 1, "lines": 1}):
        for ln in po["lines"]:
            if not ln.get("actual_date") or ln.get("days_late") is None:
                continue
            if since and ln["actual_date"] < since:
                continue
            rows.append({"po": po["number"], "po_id": po["_id"], "sku": ln["sku"], "committed": ln.get("committed_date"),
                         "actual": ln["actual_date"], "days_late": int(ln["days_late"])})
    return rows


def _weighted_percentile(values: list[tuple[float, float]], pct: float) -> float:
    """values: (value, weight). Smallest value whose cumulative weight reaches pct% of the total."""
    if not values:
        return 0.0
    vs = sorted(values)
    total = sum(w for _, w in vs)
    acc = 0.0
    for v, w in vs:
        acc += w
        if acc >= total * pct / 100:
            return v
    return vs[-1][0]


async def delay_buffer(supplier_code: str) -> dict:
    """PUR-04: days to add to a supplier's committed date. Deliveries inside `recent_weight_days` count double."""
    pol = {**DEFAULT_DELAY_BUFFER, **(await get("delay_buffer_policy", DEFAULT_DELAY_BUFFER) or {})}
    recent = (local_today() - timedelta(days=int(pol["recent_weight_days"]))).isoformat()
    rows = await _deliveries(supplier_code)
    vals = [(max(0, r["days_late"]), 2.0 if r["actual"] >= recent else 1.0) for r in rows]
    p = _weighted_percentile(vals, float(pol["percentile"]))
    enough = len(rows) >= int(pol["min_samples"])
    buffer = min(int(pol["max_buffer_days"]), math.ceil(p)) if enough else 0
    late = [r for r in rows if r["days_late"] > 0]
    return {"supplier_code": supplier_code, "buffer_days": buffer, "samples": len(rows),
            "p80": round(p, 1), "percentile": pol["percentile"], "enough_history": enough,
            "late_share_pct": round(100 * len(late) / len(rows), 1) if rows else None,
            "avg_days_late": round(sum(max(0, r["days_late"]) for r in rows) / len(rows), 1) if rows else None,
            "placeholder": True}


@router.get("/suppliers/{code}/delay-buffer")
async def get_delay_buffer(code: str, user: dict = Depends(require("purchasing"))):
    sup = await db.suppliers.find_one({"code": code}, {"name": 1})
    if not sup:
        raise HTTPException(404, "Supplier not found")
    return {**await delay_buffer(code), "supplier_name": sup["name"]}


# ---------- PUR-07 recurring late / defective deliveries ----------

async def _defects(code: str, since: str) -> list[dict]:
    rows = []
    async for gr in db.goods_receipts.find({"supplier_code": code, "received_date": {"$gte": since},
                                            "lines.rejected_qty": {"$gt": 0}}, {"number": 1, "received_date": 1,
                                                                               "lines": 1}):
        for ln in gr["lines"]:
            if (ln.get("rejected_qty") or 0) > 0:
                rows.append({"ref": gr["number"], "sku": ln["sku"], "rejected_qty": ln["rejected_qty"],
                             "reason": ln.get("defect_reason"), "date": gr["received_date"]})
    async for po in db.purchase_orders.find({"supplier_code": code, "lines.rejected_qty": {"$gt": 0}},
                                            {"number": 1, "lines": 1}):
        for ln in po["lines"]:
            if (ln.get("rejected_qty") or 0) > 0 and (ln.get("actual_date") or "") >= since:
                rows.append({"ref": po["number"], "sku": ln["sku"], "rejected_qty": ln["rejected_qty"],
                             "reason": ln.get("defect_reason"), "date": ln.get("actual_date")})
    return rows


async def check_suppliers() -> dict:
    pol = {**DEFAULT_SUPPLIER_FLAGS, **(await get("supplier_flag_policy", DEFAULT_SUPPLIER_FLAGS) or {})}
    since = (local_today() - timedelta(days=int(pol["window_days"]))).isoformat()
    raised = cleared = 0
    t = now()
    async for sup in db.suppliers.find({}, {"code": 1, "name": 1}):
        late, seen = [], set()
        for r in await _deliveries(sup["code"], since):  # one delivery = one PO received on one day
            if r["days_late"] >= int(pol["days_late_min"]) and (r["po"], r["actual"]) not in seen:
                seen.add((r["po"], r["actual"]))
                late.append(r)
        bad = await _defects(sup["code"], since)
        checks = {"late_deliveries": (late, int(pol["late_deliveries"]),
                                      f"{len(late)} deliveries at least {pol['days_late_min']} days late in "
                                      f"{pol['window_days']} days"),
                  "defective": (bad, int(pol["defective_lines"]),
                                f"{len(bad)} delivery lines with rejected or defective items in {pol['window_days']} days")}
        for kind, (evidence, limit, text) in checks.items():
            open_q = {"supplier_code": sup["code"], "kind": kind, "status": "open"}
            if len(evidence) >= limit:
                res = await db.supplier_flags.update_one(
                    open_q, {"$set": {"count": len(evidence), "evidence": evidence[:20], "text": text,
                                      "window_days": int(pol["window_days"]), "checked_at": t},
                             "$setOnInsert": {"_id": new_id("sfl"), "supplier_name": sup["name"], "created_at": t,
                                              "placeholder": True}},
                    upsert=True)
                if res.upserted_id:  # notify once per flag, when it is raised
                    raised += 1
                    await notify(title=f"Supplier flagged: {sup['name']}", body=text, tier="standard",
                                 roles=["purchasing_manager"], link="/purchasing/scorecards",
                                 entity="supplier_flag", entity_id=res.upserted_id)
                    await audit.log({"id": "system", "name": "System"}, "supplier.flagged", "supplier_flag",
                                    res.upserted_id, after={"supplier": sup["code"], "kind": kind, "count": len(evidence)})
            else:
                r = await db.supplier_flags.update_many(open_q, {"$set": {"status": "cleared", "resolved_at": t,
                                                                          "resolution": "Back within the rule"}})
                cleared += r.modified_count
    return {"raised": raised, "cleared": cleared}


jobs.register("supplier_performance_check", check_suppliers,
              description="Flag suppliers with recurring late or defective deliveries (PUR-07)",
              day_of_week="mon", hour=6, minute=15)


@router.get("/supplier-flags")
async def list_flags(user: dict = Depends(require("purchasing")), status: str | None = "open",
                     supplier_code: str | None = None):
    f = {}
    if status and status != "all":
        f["status"] = status
    if supplier_code:
        f["supplier_code"] = supplier_code
    return {"items": [out(x) async for x in db.supplier_flags.find(f).sort("created_at", -1).limit(500)]}


class ResolveIn(BaseModel):
    note: str = Field(..., min_length=3, max_length=500)


@router.post("/supplier-flags/{fid}/resolve")
async def resolve_flag(fid: str, body: ResolveIn, user: dict = Depends(require("purchasing", "approve"))):
    t = now()
    r = await db.supplier_flags.update_one({"_id": fid, "status": "open"},
                                           {"$set": {"status": "resolved", "resolved_at": t, "resolution": body.note,
                                                     "resolved_by": actor(user)}})
    if not r.modified_count:
        raise HTTPException(409, "That flag is not open")
    doc = await db.supplier_flags.find_one({"_id": fid})
    await audit.log(user, "supplier_flag.resolved", "supplier_flag", fid, after={"note": body.note})
    return out(doc)


# ---------- PUR-08 supplier scorecards ----------

def band(score: float | None, bands: dict) -> str | None:
    if score is None:
        return None
    for name, floor in sorted(bands.items(), key=lambda kv: -kv[1]):
        if score >= floor:
            return name
    return None


async def scorecard_policy() -> dict:
    p = {**DEFAULT_SCORECARD, **(await get("scorecard_criteria", DEFAULT_SCORECARD) or {})}
    for k in ("supplier", "customer", "bands"):
        p[k] = {**DEFAULT_SCORECARD[k], **(p.get(k) or {})}
    return p


async def supplier_scores() -> list[dict]:
    pol = await scorecard_policy()
    w = pol["supplier"]
    since = (local_today() - timedelta(days=365)).isoformat()
    std_cost = {}
    async for it in db.inventory_items.find({}, {"sku": 1, "unit_cost": 1, "currency": 1}):
        if it.get("unit_cost"):
            std_cost.setdefault((it["sku"], it.get("currency") or "USD"), it["unit_cost"])
    flags: dict[str, dict] = {}
    async for fl in db.supplier_flags.find({"$or": [{"status": "open"}, {"created_at": {"$gte": now() - timedelta(days=365)}}]},
                                           {"supplier_code": 1, "status": 1}):
        f = flags.setdefault(fl["supplier_code"], {"open": 0, "past": 0})
        f["open" if fl["status"] == "open" else "past"] += 1
    rows = []
    async for sup in db.suppliers.find({}, {"code": 1, "name": 1, "country": 1, "lead_time_days": 1}).sort("name", 1):
        deliveries = await _deliveries(sup["code"], since)
        n = len(deliveries)
        on_time = round(100 * sum(1 for d in deliveries if d["days_late"] <= 0) / n, 1) if n else None
        ratios = []
        async for po in db.purchase_orders.find({"supplier_code": sup["code"], "status": {"$ne": "cancelled"}},
                                                {"lines.sku": 1, "lines.unit_price_minor": 1, "currency": 1}):
            for ln in po["lines"]:
                std = std_cost.get((ln["sku"], po.get("currency") or "USD"))
                if std and ln.get("unit_price_minor"):
                    ratios.append(ln["unit_price_minor"] / std)
        price_index = round(100 * sum(ratios) / len(ratios), 1) if ratios else None
        pricing = None if price_index is None else max(0.0, min(100.0, 100 - (price_index - 100) * 2))
        fl = flags.get(sup["code"], {"open": 0, "past": 0})
        support = max(0, 100 - 25 * fl["open"] - 10 * fl["past"])
        parts = {"delivery": on_time, "pricing": pricing, "support": support}
        have = {k: v for k, v in parts.items() if v is not None}
        wsum = sum(float(w[k]) for k in have)
        score = round(sum(v * float(w[k]) for k, v in have.items()) / wsum, 1) if wsum else None
        buf = await delay_buffer(sup["code"])
        rows.append({"supplier_code": sup["code"], "name": sup["name"], "country": sup.get("country"),
                     "delivery": on_time, "pricing": round(pricing, 1) if pricing is not None else None,
                     "support": support, "score": score, "band": band(score, pol["bands"]),
                     "deliveries": n, "on_time_pct": on_time, "price_index": price_index,
                     "open_flags": fl["open"], "buffer_days": buf["buffer_days"], "buffer_samples": buf["samples"],
                     "standard_lead_days": sup.get("lead_time_days")})
    rows.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    return rows


@router.get("/scorecards")
async def scorecards(user: dict = Depends(require("purchasing"))):
    pol = await scorecard_policy()
    return {"items": await supplier_scores(), "weights": pol["supplier"], "bands": pol["bands"], "placeholder": True,
            "method": {"delivery": "On-time share of delivery lines received in the last 12 months",
                       "pricing": "Price paid vs standard cost: 100 at standard, minus 2 points per 1% above",
                       "support": "100 minus 25 per open flag and 10 per flag raised in the last 12 months"}}
