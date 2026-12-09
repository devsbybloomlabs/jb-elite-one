"""Stock service (INV-01..04, INV-07). Every quantity change goes through here and is logged.

Availability = qty_on_hand - qty_reserved. Reservations use one conditional update per location,
so two quotations prepared at the same time can never promise the same units (INV-03).
"""

from datetime import timedelta

from fastapi import HTTPException
from pymongo import ReturnDocument

from app.core.db import db
from app.core.ids import new_id, now
from app.rules import get

AVAILABLE = {"$subtract": ["$qty_on_hand", {"$ifNull": ["$qty_reserved", 0]}]}
KINDS = ("receipt", "issue", "transfer_in", "transfer_out", "adjustment", "reserve", "release")


async def log_movement(kind: str, row: dict, qty: int, *, by: dict | None, ref_type: str | None = None,
                       ref_id: str | None = None, note: str | None = None):
    await db.stock_movements.insert_one({
        "_id": new_id("mov"), "at": now(), "kind": kind, "sku": row["sku"], "location": row["location"],
        "company_id": row.get("company_id"), "country": row.get("country"), "qty": qty, "ref_type": ref_type,
        "ref_id": ref_id, "note": note, "by": by or {"id": "system", "name": "System"},
    })


def tier(row: dict) -> str | None:
    """Reorder urgency of a stock row: "urgent" at or below safety stock, "standard" at the reorder point.
    OPS-11: a row with no reorder point and no safety stock is not restocked from stock (capital equipment such as
    handlers, one-off stock a transfer created), so it never raises a reorder alert or an automatic request."""
    if not (row.get("reorder_point") or 0) and not (row.get("safety_stock") or 0):
        return None
    avail = row.get("qty_on_hand", 0) - row.get("qty_reserved", 0)
    if avail <= 0 or avail <= row.get("safety_stock", 0):
        return "urgent"
    if avail <= row.get("reorder_point", 0):
        return "standard"
    return None


async def availability(sku: str, company_id: str | None = None) -> dict:
    q = {"sku": sku}
    rows = [r async for r in db.inventory_items.find(q)]
    locs = []
    for r in rows:
        avail = r.get("qty_on_hand", 0) - r.get("qty_reserved", 0)
        locs.append({"location": r["location"], "company_id": r.get("company_id"), "country": r.get("country"),
                     "on_hand": r.get("qty_on_hand", 0), "reserved": r.get("qty_reserved", 0), "available": avail,
                     "own_company": r.get("company_id") == company_id})
    locs.sort(key=lambda x: (not x["own_company"], -x["available"]))
    own = [x for x in locs if x["own_company"]] if company_id else locs
    return {"sku": sku, "available": sum(x["available"] for x in own), "group_available": sum(x["available"] for x in locs),
            "locations": locs}


async def _try_reserve(row_id, qty: int) -> bool:
    res = await db.inventory_items.update_one(
        {"_id": row_id, "$expr": {"$gte": [AVAILABLE, qty]}}, {"$inc": {"qty_reserved": qty}})
    return res.modified_count == 1


async def reserve(sku: str, qty: int, *, company_id: str, ref_type: str, ref_id: str, by: dict | None,
                  hold_days: int | None = None) -> list[dict]:
    """Reserve up to `qty` units of `sku` in the company's own locations. Returns [{location, qty}]."""
    if hold_days is None:
        hold_days = await get("reservation_hold_days", 14)
    expires = now() + timedelta(days=hold_days) if hold_days else None
    taken, left = [], qty
    for _ in range(5):  # retry if another quotation took units between the read and the update
        if left <= 0:
            break
        rows = [r async for r in db.inventory_items.find({"sku": sku, "company_id": company_id})]
        rows.sort(key=lambda r: -(r.get("qty_on_hand", 0) - r.get("qty_reserved", 0)))
        progressed = False
        for r in rows:
            avail = r.get("qty_on_hand", 0) - r.get("qty_reserved", 0)
            n = min(avail, left)
            if n <= 0:
                continue
            if await _try_reserve(r["_id"], n):
                progressed = True
                left -= n
                taken.append({"location": r["location"], "qty": n})
                await db.stock_reservations.insert_one({
                    "_id": new_id("rsv"), "sku": sku, "location": r["location"], "company_id": company_id, "qty": n,
                    "ref_type": ref_type, "ref_id": ref_id, "status": "active", "created_at": now(), "expires_at": expires,
                })
                await log_movement("reserve", r, n, by=by, ref_type=ref_type, ref_id=ref_id)
                if left <= 0:
                    break
        if not progressed:
            break
    return taken


async def _release_one(r: dict, *, by: dict | None, reason: str) -> int:
    """Close one reservation and give its units back. The reservation is claimed first (still active), so two
    callers racing (expiry job vs. a cancel) never return the same units twice."""
    cur = await db.stock_reservations.find_one_and_update({"_id": r["_id"], "status": "active"},
                                                          {"$set": {"status": reason, "closed_at": now()}})
    if not cur or cur["qty"] <= 0:  # gone, or a shipment drew it down to nothing meanwhile
        return 0
    qty = cur["qty"]  # what was still held at the claim, not the (possibly stale) row we were handed
    await db.inventory_items.update_one({"sku": cur["sku"], "location": cur["location"]}, {"$inc": {"qty_reserved": -qty}})
    await log_movement("release", cur, qty, by=by, ref_type=cur["ref_type"], ref_id=cur["ref_id"], note=reason)
    return qty


async def release(ref_id: str, *, by: dict | None, reason: str = "released", sku: str | None = None) -> int:
    q = {"ref_id": ref_id, "status": "active", **({"sku": sku} if sku else {})}
    n = 0
    async for r in db.stock_reservations.find(q):
        n += await _release_one(r, by=by, reason=reason)
    return n


async def hold(ref_id: str):
    """Keep a quotation's reservations with no expiry (it became a sales order)."""
    await db.stock_reservations.update_many({"ref_id": ref_id, "status": "active"}, {"$set": {"expires_at": None}})


async def reserved_for(ref_id: str) -> dict[str, int]:
    out: dict[str, int] = {}
    async for r in db.stock_reservations.find({"ref_id": ref_id, "status": "active"}):
        out[r["sku"]] = out.get(r["sku"], 0) + r["qty"]
    return out


async def consume(ref_id: str, sku: str, qty: int, *, by: dict | None, ref_type: str, ship_ref: str) -> int:
    """Ship reserved units: on hand and reserved both drop. Returns units issued.
    Each reservation is drawn down with a conditional update, so a racing release can't free the same units."""
    left = qty
    async for r in db.stock_reservations.find({"ref_id": ref_id, "sku": sku, "status": "active"}):
        if left <= 0:
            break
        n = min(r["qty"], left)
        drained = {"$lte": ["$qty", 0]}
        cur = await db.stock_reservations.find_one_and_update(  # draw down and close in one update
            {"_id": r["_id"], "status": "active", "qty": {"$gte": n}},
            [{"$set": {"qty": {"$subtract": ["$qty", n]}}},
             {"$set": {"status": {"$cond": [drained, "consumed", "$status"]},
                       "closed_at": {"$cond": [drained, now(), "$$REMOVE"]}}}],
            return_document=ReturnDocument.AFTER)
        if not cur:  # released or drawn down by someone else meanwhile
            continue
        await db.inventory_items.update_one({"sku": sku, "location": r["location"]},
                                            {"$inc": {"qty_on_hand": -n, "qty_reserved": -n}})
        await log_movement("issue", r, n, by=by, ref_type=ref_type, ref_id=ship_ref)
        left -= n
    return qty - left


async def move(kind: str, sku: str, location: str, qty: int, *, by: dict | None, ref_type: str | None = None,
               ref_id: str | None = None, note: str | None = None, defaults: dict | None = None,
               cost: tuple[int, str] | None = None) -> dict:
    """receipt / adjustment (+/-) / issue. Issues and negative adjustments can't touch reserved units.
    `cost` = (unit price in minor units, currency) of a receipt: the row's unit cost becomes the moving average,
    kept in the row's own currency (the price is converted at today's rate when the currencies differ)."""
    if kind not in ("receipt", "issue", "adjustment", "transfer_in", "transfer_out"):
        raise HTTPException(400, f"Unknown movement {kind}")
    row = await db.inventory_items.find_one({"sku": sku, "location": location})
    delta = qty if kind in ("receipt", "transfer_in") else (-qty if kind in ("issue", "transfer_out") else qty)
    if not row:
        if delta < 0:
            raise HTTPException(400, f"No stock of {sku} at {location}")
        loc = await db.locations.find_one({"_id": location})
        if not loc:
            raise HTTPException(400, f"Unknown location {location}")
        row = {"_id": new_id("itm"), "sku": sku, "location": location, "company_id": loc["company_id"],
               "country": loc["country"], "qty_on_hand": 0, "qty_reserved": 0, "reorder_point": 0, "safety_stock": 0,
               **(defaults or {})}
        await db.inventory_items.insert_one(row)
    if delta < 0:
        res = await db.inventory_items.update_one({"_id": row["_id"], "$expr": {"$gte": [AVAILABLE, -delta]}},
                                                  {"$inc": {"qty_on_hand": delta}})
        if not res.modified_count:
            raise HTTPException(409, f"Only {row.get('qty_on_hand', 0) - row.get('qty_reserved', 0)} of {sku} free at {location}")
    else:
        await db.inventory_items.update_one({"_id": row["_id"]}, {"$inc": {"qty_on_hand": delta}})
        if cost and kind == "receipt":
            await _average_cost(row, delta, *cost)
    await log_movement(kind, row, delta, by=by, ref_type=ref_type, ref_id=ref_id, note=note)
    return await db.inventory_items.find_one({"_id": row["_id"]})


async def _average_cost(row: dict, qty_in: int, price_minor: int, price_cur: str):
    """Moving-average unit cost after a receipt (OPS-7: a new receipt used to leave the seeded USD cost untouched)."""
    from app.core import fx
    have = max(row.get("qty_on_hand", 0), 0)
    row_cur = row.get("currency") or price_cur
    old = row.get("unit_cost") or 0
    new = price_minor
    if row_cur != price_cur:
        try:
            new = (await fx.convert(price_minor, price_cur, row_cur))["amount_minor"]
        except LookupError:  # no rate on file: restate the row in the price's currency only if nothing was on hand
            if have > 0 and old:
                return
            row_cur, new = price_cur, price_minor
    avg = round((have * old + qty_in * new) / (have + qty_in)) if have and old else new
    await db.inventory_items.update_one({"_id": row["_id"]}, {"$set": {"unit_cost": avg, "currency": row_cur}})


async def expire_reservations() -> dict:
    n = 0
    async for r in db.stock_reservations.find({"status": "active", "expires_at": {"$ne": None, "$lt": now()}}):
        n += await _release_one(r, by=None, reason="expired")  # only this expired row, not its siblings
    return {"released_units": n}
