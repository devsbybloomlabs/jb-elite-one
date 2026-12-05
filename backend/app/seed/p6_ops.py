"""P6 seed, part B: service contracts (active, one expiring within 30 days, one expired), PM schedules (one due within
21 days so the PM job prepares a parts quotation), work orders on the P6 tickets in every status and after-work reports
(one filed today for the dashboard). Every row carries `seed: "p6"`.

Runs after `p6_tickets` (tickets with `seed: "p6"`). Each part is idempotent: contracts once, work orders once the
P6 tickets exist."""

from datetime import date, datetime, time, timedelta

from app.core import seq
from app.core.dates import local_today
from app.core.ids import new_id, now
from app.modules.service.common import engineers
from app.modules.service.contracts import create_contract
from app.modules.service.workorders import create_work_order, local_day, utc

SEED = "p6"
BOT = {"_id": "seed", "name": "Demo seed", "kind": "system", "role_ids": [], "company_ids": ["*"]}
FINDINGS = [
    ("Vacuum pad worn on pick-and-place head 2; suction dropping under load.",
     "Replaced vacuum pad and suction cups, recalibrated pick height, ran 2,000 test cycles clean.",
     "Wear past service interval", "minor", [("SPR-VAC-PAD", 1), ("SPR-SUCTION", 2)]),
    ("Index belt slipping, jams at the input shuttle every ~300 units.",
     "Replaced the index belt, re-tensioned and aligned the shuttle; jam rate back to zero over a full lot.",
     "Belt stretched; no PM for 7 months", "major", [("SPR-BELT-TH", 1)]),
]


def _at(d: date, hour: int) -> datetime:
    return utc(datetime.combine(d, time(hour, 0)))


async def _contracts(db, today: date):
    if await db.service_contracts.find_one({"seed": SEED}, {"_id": 1}):
        return
    plans = [  # (company, customer index, tier, start offset, length days, value PHP)
        ("JBE-PH", 0, "premium", -200, 365, 1_200_000),
        ("JBE-PH", 1, "standard", -345, 365, 480_000),   # ends in 20 days -> renewal flags
        ("JBE-PH", 2, "standard", -400, 370, 350_000),   # ended 30 days ago -> expired
        ("JBE-TH", 0, "standard", -90, 365, 600_000),
        ("JBE-SG", 0, "premium", -30, 730, 900_000),
    ]
    for company, idx, tier, off, length, php in plans:
        codes = await db.installed_equipment.distinct("customer_code", {"company_id": company})
        if len(codes) <= idx:
            continue
        cust = await db.customers.find_one({"code": sorted(codes)[idx]})
        start = today + timedelta(days=off)
        await create_contract(BOT, cust, serials=[], start=start, end=start + timedelta(days=length), tier=tier,
                              value_minor=php * 100, currency="PHP", seed=SEED,
                              notes="Demo contract (synthetic)")
    # one machine due for PM in 18 days (quotation is prepared 21 days ahead), one already done recently
    pms = [p async for p in db.pm_schedules.find({"seed": SEED}).sort("serial_no", 1)]
    if pms:
        await db.pm_schedules.update_one({"_id": pms[0]["_id"]},
                                         {"$set": {"next_due": (today + timedelta(days=18)).isoformat(),
                                                   "last_done": (today - timedelta(days=72)).isoformat()}})
    if len(pms) > 1:
        await db.pm_schedules.update_one({"_id": pms[1]["_id"]},
                                         {"$set": {"next_due": (today + timedelta(days=45)).isoformat(),
                                                   "last_done": (today - timedelta(days=45)).isoformat()}})


async def _report(db, wo: dict, day: date, i: int, fixed: bool = True) -> dict:
    findings, actions, cause, severity, parts = FINDINGS[i % len(FINDINGS)]
    start, end = _at(day, 9 + i % 3), _at(day, 11 + i % 3)
    descs = {d["sku"]: d.get("description") async for d in
             db.inventory_items.find({"sku": {"$in": [p for p, _ in parts]}}, {"sku": 1, "description": 1})}
    rpt = {"_id": new_id("rpt"), "number": await seq.next_number("SR", wo["company_id"]), "work_order_id": wo["_id"],
           "work_order_number": wo["number"], "type": wo["type"], "ticket_id": wo.get("ticket_id"),
           "ticket_number": wo.get("ticket_number"), "pm_schedule_id": wo.get("pm_schedule_id"),
           "engineer": wo["engineer"], "filed_by": wo["engineer"], "customer_code": wo["customer_code"],
           "customer_name": wo["customer_name"], "company_id": wo["company_id"], "serial_no": wo.get("serial_no"),
           "model": wo.get("model"), "repair_start": start, "repair_end": end, "duration_minutes": 120,
           "findings": findings, "actions": actions, "root_cause": cause, "severity": severity,
           "parts_used": [{"sku": s, "qty": q, "description": descs.get(s) or s} for s, q in parts], "fixed": fixed,
           "follow_up": None if fixed else "Replacement controller board on order; return visit needed.",
           "customer_signoff_name": "Line supervisor (demo)", "photos": [], "digest_date": local_day(end),
           "created_at": end, "seed": SEED}
    rpt["summary"] = f"{findings} {actions}"[:220]
    await db.service_reports.insert_one(rpt)
    await db.work_orders.update_one({"_id": wo["_id"]}, {"$set": {
        "status": "completed", "report_id": rpt["_id"], "repair_start": start, "repair_end": end, "completed_at": end,
        "checkin": {"at": start, "lat": None, "lng": None, "accuracy_m": None, "distance_m": None, "in_radius": None,
                    "radius_m": None, "photo": None, "seeded": True}}})
    if wo.get("ticket_id"):
        await db.tickets.update_one({"_id": wo["ticket_id"]}, {"$addToSet": {"report_ids": rpt["_id"]}})
    return rpt


async def _work_orders(db, today: date):
    if await db.work_orders.find_one({"seed": SEED}, {"_id": 1}):
        return
    tickets = [t async for t in db.tickets.find({"seed": SEED}).sort("created_at", 1)]
    if not tickets:
        return  # P6 tickets not seeded yet; the next start fills these in
    team: dict[str, list] = {}
    reports = 0
    plan = {"assigned": "scheduled", "in_progress": "on_site", "on_hold": "en_route",
            "resolved": "completed", "closed": "completed", "cancelled": "cancelled"}
    used = set()
    for t in tickets:
        want = plan.get(t.get("status"))
        if not want:
            continue
        if t["company_id"] not in team:
            team[t["company_id"]] = await engineers(t["company_id"])
        eng_id = (t.get("assigned_to") or {}).get("id")
        eng = next((e for e in team[t["company_id"]] if e["_id"] == eng_id), None) or \
            (team[t["company_id"]][0] if team[t["company_id"]] else None)
        if not eng:
            continue
        if want in ("completed", "cancelled"):
            day = (t.get("resolved_at") or t["created_at"]).date()
        elif want == "scheduled":
            day = today + timedelta(days=1 + len(used) % 4)
        else:
            day = today
        wo = await create_work_order(BOT, type="repair", engineer=eng, start=_at(day, 9), end=_at(day, 13),
                                     ticket=t, notes="Demo work order", seed=SEED, quiet=True)
        if want == "en_route":
            await db.work_orders.update_one({"_id": wo["_id"]}, {"$set": {"status": "en_route", "en_route_at": now()}})
        elif want == "on_site":
            cust = await db.customers.find_one({"code": t["customer_code"]}, {"lat": 1, "lng": 1})
            at = _at(today, 9)
            await db.work_orders.update_one({"_id": wo["_id"]}, {"$set": {
                "status": "on_site", "repair_start": at,
                "checkin": {"at": at, "lat": (cust or {}).get("lat"), "lng": (cust or {}).get("lng"), "accuracy_m": 12,
                            "distance_m": 40 if cust and cust.get("lat") is not None else None,
                            "in_radius": True if cust and cust.get("lat") is not None else None,
                            "radius_m": 500, "photo": None, "seeded": True}}})
        elif want == "cancelled":
            await db.work_orders.update_one({"_id": wo["_id"]}, {"$set": {
                "status": "cancelled", "cancelled": {"at": now(), "by": {"id": "seed", "name": "Demo seed"},
                                                     "reason": "Customer cancelled the visit"}}})
        elif want == "completed" and reports < 2:
            # one report today (dashboard), one a few days back
            await _report(db, wo, today if reports == 0 else today - timedelta(days=3), reports)
            reports += 1
        elif want == "completed":
            await _report(db, wo, day, reports)
            reports += 1
        used.add(want)
    if "cancelled" not in used and tickets:  # make sure every WO status shows up once
        t = next((x for x in tickets if x.get("status") in ("assigned", "in_progress")), None)
        eng = (team.get(t["company_id"]) or [None])[0] if t else None
        if t and eng:
            wo = await create_work_order(BOT, type="repair", engineer=eng, start=_at(today - timedelta(days=2), 9),
                                         end=_at(today - timedelta(days=2), 12), ticket=t, seed=SEED, quiet=True,
                                         notes="Demo work order")
            await db.work_orders.update_one({"_id": wo["_id"]}, {"$set": {
                "status": "cancelled", "cancelled": {"at": now(), "by": {"id": "seed", "name": "Demo seed"},
                                                     "reason": "Rescheduled at the customer's request"}}})


async def seed(db):
    today = local_today()
    await _contracts(db, today)
    await _work_orders(db, today)
