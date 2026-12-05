"""P7 forecasting seed (Agent A). Rows carry `seed: "p7"`. Synthetic data only.

- 40 closed opportunities (24 won, 16 lost) over the last year so win rates and cycle times exist. With the P1 seed's
  own closed deals the total stays below `forecast_policy.ai_switch_min_closed` (60), so a fresh demo shows the
  weighted pipeline method. To show the history model: lower `ai_switch_min_closed` in super admin (e.g. to 30), or
  close more deals. (The shared dev DB already has more than 60 closed deals from test runs, so it shows `history`.)
- 6 open opportunities with RFQ items and expected close dates in the next three months (product line split).
- Forecast snapshots for the 3 past months (total and per company) so accuracy tracking (FCT-07) has history.
- One late supplier pattern: Socket Dynamics (SUP-0005) delivered 5 POs 6 to 14 days late in the last 150 days, one
  with rejected lines, so the delay buffer (PUR-04), the flag job (PUR-07) and the scorecard (PUR-08) have a case.
"""

import random
from datetime import date, timedelta

from app.core import seq
from app.core.dates import local_today
from app.core.ids import new_id, now
from app.core.money import to_minor

SUPPLIER = ("SUP-0005", "Socket Dynamics", "export@socketdynamics.example")
SOCKETS = [("SKT-BGA-14", "Test socket, BGA 14x14", 610), ("SKT-QFN-55", "Test socket, QFN 5x5", 470),
           ("SKT-LGA-20", "Test socket, LGA 20x20", 860), ("SKT-WLCSP", "Test socket, WLCSP", 700)]
OPEN_DEALS = [  # customer index, title, items, stage, months ahead
    (0, "Tri-temp handler expansion", [("TH-5800", 1), ("KIT-CHG-QFN55", 2)], "quoted", 0),
    (1, "Contactor refresh, line 3", [("CON-KLV-0457", 12)], "rfq", 0),
    (2, "Socket spares for Q1", [("SKT-QFN-55", 20), ("SKT-BGA-14", 10)], "rfq", 1),
    (6, "Turret handler for new line", [("TH-9100", 1)], "lead", 2),
    (7, "Change kits for SOIC products", [("KIT-CHG-SOIC8", 4)], "quoted", 1),
    (9, "Pogo pin annual supply", [("PIN-POGO-38", 30), ("PIN-POGO-27", 20)], "rfq", 0),
]


async def _owner(db, cust: dict) -> dict | None:
    u = await db.users.find_one({"email": cust.get("account_owner_email")}, {"name": 1})
    return {"id": u["_id"], "name": u["name"]} if u else None


async def _price(db, sku: str) -> int:
    p = await db.price_list_items.find_one({"sku": sku, "currency": "PHP"}, {"unit_price": 1})
    return int((p or {}).get("unit_price") or 0)


async def seed(db):
    customers = [c async for c in db.customers.find({"code": {"$regex": "^CUS-00(0[1-9]|1[0-2])$"}}).sort("code", 1)]
    if len(customers) < 10:
        return None  # P1 seed has not run yet
    rng = random.Random(707)
    t = now()
    today = local_today()

    # closed deal history (FCT-03/08)
    if not await db.opportunities.count_documents({"seed": "p7", "stage": {"$in": ["won", "lost"]}}):
        rows = []
        for i in range(40):
            cust = customers[i % len(customers)]
            created = t - timedelta(days=rng.randint(60, 380))
            won = i % 5 not in (1, 3)  # 24 won, 16 lost
            cycle = rng.randint(20, 75)
            value = to_minor(rng.choice([180_000, 320_000, 650_000, 1_200_000, 4_500_000]), "PHP")
            rows.append({"_id": new_id("opp"), "number": await seq.next_number("OPP", cust["company_id"]),
                         "title": f"{'Won' if won else 'Lost'} deal history #{i + 1} (synthetic)",
                         "customer_code": cust["code"], "customer_name": cust["name"], "company_id": cust["company_id"],
                         "stage": "won" if won else "lost", "value_minor": value, "currency": "PHP",
                         "expected_close": None, "rfq": None, "source": "seed",
                         "lost_reason": None if won else rng.choice(["Price", "Lead time", "Competitor incumbent"]),
                         "owner": await _owner(db, cust), "quotation_ids": [], "sales_order_id": None,
                         "created_at": created, "updated_at": created + timedelta(days=cycle),
                         "stage_changed_at": created + timedelta(days=cycle), "seed": "p7"})
        await db.opportunities.insert_many(rows)

    # open deals with line items and dates (FCT-01/02)
    if not await db.opportunities.count_documents({"seed": "p7", "stage": {"$in": ["lead", "rfq", "quoted"]}}):
        rows = []
        for idx, title, items, stage, ahead in OPEN_DEALS:
            cust = customers[idx]
            m = today.month - 1 + ahead
            close = date(today.year + m // 12, m % 12 + 1, 1) + timedelta(days=14)
            value = sum([await _price(db, s) * q for s, q in items])
            rows.append({"_id": new_id("opp"), "number": await seq.next_number("OPP", cust["company_id"]),
                         "title": title, "customer_code": cust["code"], "customer_name": cust["name"],
                         "company_id": cust["company_id"], "stage": stage, "value_minor": value, "currency": "PHP",
                         "expected_close": close.isoformat(),
                         "rfq": {"reference": "seed", "received_at": today.isoformat(), "notes": None,
                                 "items": [{"sku": s, "qty": q, "note": None} for s, q in items]}
                         if stage != "lead" else None,
                         "forecast_items": [{"sku": s, "qty": q} for s, q in items] if stage == "lead" else None,
                         "source": "seed", "owner": await _owner(db, cust), "quotation_ids": [],
                         "sales_order_id": None, "created_at": t - timedelta(days=10), "updated_at": t,
                         "stage_changed_at": t, "seed": "p7"})
        await db.opportunities.insert_many(rows)

    # late supplier pattern (PUR-04/07/08)
    if not await db.purchase_orders.count_documents({"seed": "p7"}):
        pos = []
        for n, (ago, late) in enumerate([(140, 9), (85, 6), (62, 12), (40, 8), (21, 14)]):
            created = t - timedelta(days=ago + 42)
            committed = (created + timedelta(days=42)).date()
            actual = min(committed + timedelta(days=late), today)
            lines = []
            for k, (sku, desc, cost) in enumerate(SOCKETS[n % 2: n % 2 + 2]):
                qty = 10 + 5 * k
                ln = {"sku": sku, "description": desc, "qty": qty, "unit_price_minor": to_minor(cost * 1.08, "USD"),
                      "line_total_minor": to_minor(cost * 1.08, "USD") * qty, "received_qty": qty,
                      "location": "MNL-WH1", "lead_time_days": 42, "committed_date": committed.isoformat(),
                      "actual_date": actual.isoformat(), "days_late": (actual - committed).days}
                if n >= 3:  # recent deliveries had bad sockets
                    ln.update(rejected_qty=2 + k, defect_reason="Bent contact pins on arrival")
                lines.append(ln)
            pos.append({"_id": new_id("po"), "number": f"PO-PH-{created.year}-P7{n:02d}", "company_id": "JBE-PH",
                        "supplier_code": SUPPLIER[0], "supplier_name": SUPPLIER[1], "supplier_email": SUPPLIER[2],
                        "currency": "USD", "lines": lines, "total_minor": sum(x["line_total_minor"] for x in lines),
                        "committed_date": committed.isoformat(), "original_committed_date": committed.isoformat(),
                        "status": "received", "approval_id": None, "purchase_request_id": None, "rfq_id": None,
                        "sales_order_ids": [], "supplier_updates": [], "receipt_ids": [], "invoice_ids": [],
                        "received_date": actual.isoformat(), "days_late": (actual - committed).days, "history": True,
                        "created_by": {"id": "system", "name": "System"}, "created_at": created, "updated_at": created,
                        "seed": "p7"})
        await db.purchase_orders.insert_many(pos)

    # forecast snapshots for the 3 past months (FCT-07); figures are the real actuals x a fixed error
    if not await db.forecast_snapshots.count_documents({"seed": "p7"}):
        from app.modules.common import AI_USER
        from app.modules.intel.forecast import compute, period_bounds
        d = date(today.year, today.month, 1)
        docs = []
        for factor in (1.12, 0.91, 1.05):
            d = (d - timedelta(days=1)).replace(day=1)
            s, e = period_bounds("month", d.isoformat())
            for dim in ("total", "JBE-PH", "JBE-TH", "JBE-SG"):
                res = await compute(AI_USER, s, e, "total", {} if dim == "total" else {"company_id": dim})
                actual = res["totals"]["actual_minor"]
                ml = int(actual * factor)
                docs.append({"_id": new_id("fcs"), "period": "month", "start": s, "end": e, "dimension": dim,
                             "actual_minor": int(actual * 0.6), "most_likely_minor": ml, "best_minor": int(ml * 1.2),
                             "worst_minor": int(ml * 0.8), "target_minor": res["totals"]["target_minor"],
                             "method": "weighted_pipeline", "currency": "PHP",
                             "at": now() - timedelta(days=(today - date.fromisoformat(e)).days + 1), "seed": "p7"})
        await db.forecast_snapshots.insert_many(docs)
    return True
