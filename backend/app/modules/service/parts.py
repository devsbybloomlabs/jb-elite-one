"""P28 (FLOW4-2): parts used on a service report leave stock (only through `inventory/stock.py`), their cost reaches the
books and, unless a contract covers the machine, a draft invoice (both through `finance/hooks.py`). A shortfall never
fails the report: it is kept on the report as `parts_short` for the service manager."""

import logging

from app.core.db import db
from app.modules.common import actor
from app.modules.inventory import stock

log = logging.getLogger(__name__)


async def _pm_reservation(rpt: dict) -> str | None:
    """The quotation whose reservations were held for this PM visit (`pm_schedules.quote.id`), if the report is for one."""
    if not rpt.get("pm_schedule_id"):
        return None
    sched = await db.pm_schedules.find_one({"_id": rpt["pm_schedule_id"]}, {"quote": 1})
    return ((sched or {}).get("quote") or {}).get("id")


async def issue(rpt: dict, user: dict) -> dict:
    """Issue each part, first from the units reserved for this PM visit (drawn down through `stock.consume`, so the
    reservation and the stock both fall), then from the company's stock rows (most free first); returns what was issued
    and what was short."""
    issued, short = [], []
    held = await _pm_reservation(rpt)
    for p in rpt.get("parts_used") or []:
        left = p["qty"]
        taken = 0
        if held:
            try:
                got = await stock.consume(held, p["sku"], left, by=actor(user), ref_type="service_report", ship_ref=rpt["_id"])
            except Exception as e:  # keep going from free stock
                log.error("service part draw-down %s failed: %r", p["sku"], e)
                got = 0
            left -= got
            taken += got
        rows = await db.inventory_items.find({"sku": p["sku"], "company_id": rpt["company_id"]}).to_list(50)
        rows.sort(key=lambda r: r.get("qty_on_hand", 0) - r.get("qty_reserved", 0), reverse=True)
        for r in rows:
            if left <= 0:
                break
            free = r.get("qty_on_hand", 0) - r.get("qty_reserved", 0)
            n = min(free, left)
            if n <= 0:
                continue
            try:
                await stock.move("issue", p["sku"], r["location"], n, by=actor(user), ref_type="service_report", ref_id=rpt["_id"],
                                 note=f"Used on {rpt['work_order_number']}")
            except Exception as e:  # raced or refused: count it as short
                log.error("service part issue %s failed: %r", p["sku"], e)
                continue
            left -= n
            taken += n
            if left <= 0:
                break
        if taken:
            issued.append({"sku": p["sku"], "qty": taken})
        if left > 0:
            short.append({"sku": p["sku"], "short": left})
    return {"issued": issued, "short": short}


async def settle(rpt: dict, user: dict) -> None:
    from app.modules.finance import hooks
    if not rpt.get("parts_used"):
        return
    try:
        res = await issue(rpt, user)
        billing = await hooks.service_parts_used(rpt, res["issued"], actor(user))
    except Exception as e:  # the report is already filed; keep the reason for the manager
        log.warning("service parts settle %s failed: %s", rpt["_id"], e)
        await db.service_reports.update_one({"_id": rpt["_id"]}, {"$set": {"parts_error": str(getattr(e, "detail", e))}})
        return
    await db.service_reports.update_one({"_id": rpt["_id"]}, {"$set": {
        "parts_issued": res["issued"], "parts_short": res["short"], "parts_billing": billing}})
