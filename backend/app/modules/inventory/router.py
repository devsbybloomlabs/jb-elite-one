"""Inventory and warehouse (INV-01..07): stock by location, movements, reservations and low-stock alerts."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, jobs
from app.core.db import db
from app.core.export import Dataset, register
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, out, page, search
from app.modules.inventory import stock

register(Dataset("inventory", "Inventory", "inventory_items", "inventory",
                 [("sku", "SKU"), ("description", "Description"), ("category", "Category"), ("location", "Location"),
                  ("country", "Country"), ("company_id", "Company"), ("qty_on_hand", "On hand"),
                  ("qty_reserved", "Reserved"), ("reorder_point", "Reorder point"), ("safety_stock", "Safety stock"),
                  ("unit_cost", "Unit cost", "money"), ("currency", "Currency")],
                 scoped=True, sort=[("sku", 1), ("location", 1)]))
register(Dataset("stock_movements", "Stock movements", "stock_movements", "inventory",
                 [("at", "When", "date"), ("kind", "Type"), ("sku", "SKU"), ("location", "Location"), ("qty", "Qty"),
                  ("ref_type", "Reference type"), ("ref_id", "Reference"), ("note", "Note"), ("by.name", "By")],
                 scoped=True, sort=[("at", -1)]))

jobs.register("reservation_expiry", stock.expire_reservations, description="Release expired quotation reservations (INV-03)",
              minute=5)

router = APIRouter(prefix="/inventory", tags=["inventory"])


def tier(row: dict) -> str | None:
    avail = row.get("qty_on_hand", 0) - row.get("qty_reserved", 0)
    if avail <= 0 or avail <= row.get("safety_stock", 0):
        return "urgent"
    if avail <= row.get("reorder_point", 0):
        return "standard"
    return None


def _row(r: dict) -> dict:
    d = out(r)
    d["available"] = r.get("qty_on_hand", 0) - r.get("qty_reserved", 0)
    d["alert"] = tier(r)
    return d


@router.get("/locations")
async def locations(user: dict = Depends(require("inventory"))):
    return {"items": [out(d) async for d in db.locations.find(scope_filter(user)).sort("_id", 1)]}


@router.get("/items")
async def items(user: dict = Depends(require("inventory")), q: str | None = None, location: str | None = None,
                country: str | None = None, company_id: str | None = None, category: str | None = None,
                low: bool = False, limit: int = Query(500, le=2000)):
    f = {**scope_filter(user), **search(q, "sku", "description")}
    for k, v in (("location", location), ("country", country), ("category", category)):
        if v:
            f[k] = v
    if company_id:
        allowed = f.get("company_id", {}).get("$in")
        f["company_id"] = company_id if allowed is None or company_id in allowed else "__none__"
    rows = [_row(r) async for r in db.inventory_items.find(f).sort([("sku", 1), ("location", 1)]).limit(limit)]
    if low:
        rows = [r for r in rows if r["alert"]]
    return {"items": rows, "total": len(rows)}


@router.get("/summary")
async def summary(user: dict = Depends(require("inventory"))):
    by_loc: dict[str, dict] = {}
    async for r in db.inventory_items.find(scope_filter(user)):
        s = by_loc.setdefault(r["location"], {"location": r["location"], "country": r.get("country"), "skus": 0,
                                              "units": 0, "reserved": 0, "low": 0})
        s["skus"] += 1
        s["units"] += r.get("qty_on_hand", 0)
        s["reserved"] += r.get("qty_reserved", 0)
        s["low"] += 1 if tier(r) else 0
    return {"locations": sorted(by_loc.values(), key=lambda x: x["location"])}


@router.get("/availability/{sku}")
async def availability(sku: str, company_id: str | None = None, user: dict = Depends(require("inventory"))):
    """INV-02: what can be promised right now. Group-wide locations are shown on purpose (stock can be
    transferred between countries); `available` counts only the company's own warehouses."""
    company_id = company_id or next((c for c in user.get("company_ids", []) if c != "*"), None)
    return await stock.availability(sku, company_id)


@router.get("/items/{sku}")
async def item(sku: str, user: dict = Depends(require("inventory"))):
    rows = [_row(r) async for r in db.inventory_items.find({"sku": sku, **scope_filter(user)})]
    if not rows:
        raise HTTPException(404, "Item not found")
    moves = [out(m) async for m in db.stock_movements.find({"sku": sku, **scope_filter(user)}).sort("at", -1).limit(100)]
    rsv = [out(r) async for r in db.stock_reservations.find({"sku": sku, "status": "active", **scope_filter(user)})]
    return {"sku": sku, "description": rows[0].get("description"), "category": rows[0].get("category"),
            "locations": rows, "movements": moves, "reservations": rsv}


@router.get("/movements")
async def movements(user: dict = Depends(require("inventory")), sku: str | None = None, location: str | None = None,
                    kind: str | None = None, limit: int = Query(200, le=1000)):
    f = {**scope_filter(user)}
    for k, v in (("sku", sku), ("location", location), ("kind", kind)):
        if v:
            f[k] = v
    return await page("stock_movements", f, [("at", -1)], limit)


class AdjustIn(BaseModel):
    sku: str
    location: str
    qty: int = Field(..., description="Positive adds stock, negative removes it")
    reason: str = Field(..., min_length=3)


@router.post("/adjust")
async def adjust(body: AdjustIn, user: dict = Depends(require("inventory", "edit"))):
    """INV-01: warehouse staff keep counts current (cycle counts, damage, found stock)."""
    if body.qty == 0:
        raise HTTPException(400, "Quantity can't be zero")
    loc = await db.locations.find_one({"_id": body.location})
    if not loc:
        raise HTTPException(400, "Unknown location")
    ensure_company(user, loc["company_id"])
    before = await db.inventory_items.find_one({"sku": body.sku, "location": body.location})
    row = await stock.move("adjustment", body.sku, body.location, body.qty, by=actor(user), note=body.reason,
                           defaults={"description": (before or {}).get("description") or body.sku})
    await audit.log(user, "stock.adjusted", "inventory", f"{body.sku}@{body.location}",
                    before={"qty_on_hand": (before or {}).get("qty_on_hand", 0)}, after={"qty_on_hand": row["qty_on_hand"]},
                    reason=body.reason, company_id=loc["company_id"])
    return _row(row)


class TransferIn(BaseModel):
    sku: str
    from_location: str
    to_location: str
    qty: int = Field(..., gt=0, le=1_000_000)
    note: str | None = None


@router.post("/transfer")
async def transfer(body: TransferIn, user: dict = Depends(require("inventory", "edit"))):
    """INV-04/07: move stock between locations or countries."""
    if body.from_location == body.to_location:
        raise HTTPException(400, "Pick two different locations")
    src = await db.inventory_items.find_one({"sku": body.sku, "location": body.from_location})
    dst_loc = await db.locations.find_one({"_id": body.to_location})
    if not src or not dst_loc:
        raise HTTPException(400, "Unknown item or location")
    ensure_company(user, src["company_id"])
    ref = f"trf:{body.sku}:{body.from_location}>{body.to_location}"
    await stock.move("transfer_out", body.sku, body.from_location, body.qty, by=actor(user), ref_type="transfer",
                     ref_id=ref, note=body.note)
    defaults = {k: src.get(k) for k in ("description", "category", "unit_cost", "currency")}
    defaults.update(reorder_point=0, safety_stock=0)
    dst = await stock.move("transfer_in", body.sku, body.to_location, body.qty, by=actor(user), ref_type="transfer",
                           ref_id=ref, note=body.note, defaults=defaults)
    await audit.log(user, "stock.transferred", "inventory", body.sku,
                    after={"from": body.from_location, "to": body.to_location, "qty": body.qty}, company_id=src["company_id"])
    return {"from": _row(await db.inventory_items.find_one({"_id": src["_id"]})), "to": _row(dst)}


@router.get("/alerts")
async def alerts(user: dict = Depends(require("inventory"))):
    """INV-05: low stock sorted into urgent and standard."""
    rows = [_row(r) async for r in db.inventory_items.find(scope_filter(user))]
    rows = [r for r in rows if r["alert"]]
    rows.sort(key=lambda r: (r["alert"] != "urgent", r["available"]))
    return {"items": rows, "urgent": sum(r["alert"] == "urgent" for r in rows),
            "standard": sum(r["alert"] == "standard" for r in rows)}
