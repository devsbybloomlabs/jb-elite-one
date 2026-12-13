"""Inventory and warehouse (INV-01..07): stock by location, movements, reservations and low-stock alerts."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, jobs
from app.core.db import db
from app.core.export import Dataset, register
from app.core.rbac import can, require, scope_filter
from app.modules.common import actor, ensure_company, out, page, search
from app.modules.inventory import stock
from app.modules.inventory.stock import tier
from app.modules.purchasing.service import PO_OPEN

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





def _row(r: dict) -> dict:
    d = out(r)
    d["available"] = r.get("qty_on_hand", 0) - r.get("qty_reserved", 0)
    d["alert"] = tier(r)
    return d


async def _redact(user: dict, rows: list[dict]) -> list[dict]:
    """P28 (SEC4-6): landed cost is for the people who buy and book stock (purchasing or finance view), not for sales
    representatives or field engineers who only need availability."""
    if await can(user, "purchasing", "view") or await can(user, "finance", "view"):
        return rows
    for r in rows:
        r.pop("unit_cost", None)
        r.pop("currency", None)
    return rows


@router.get("/locations")
async def locations(user: dict = Depends(require("inventory"))):
    return {"items": [out(d) async for d in db.locations.find(scope_filter(user)).sort("_id", 1)]}


@router.get("/items")
async def items(user: dict = Depends(require("inventory")), q: str | None = None, location: str | None = None,
                country: str | None = None, company_id: str | None = None, category: str | None = None,
                low: bool = False, alert: str | None = Query(None, pattern="^(urgent|standard)$"),
                in_stock: bool = False, limit: int = Query(500, le=2000)):
    """`low` keeps rows with any reorder alert, `alert` one tier (stock.tier: urgent = at or below safety stock),
    `in_stock` the rows with units on hand (what the inventory value adds up). Command Deck tiles link here with
    them (P21 D). Alert filters run over every matching row before the limit, so `total` is the true count."""
    f = {**scope_filter(user), **search(q, "sku", "description")}
    for k, v in (("location", location), ("country", country), ("category", category)):
        if v:
            f[k] = v
    if company_id:
        allowed = f.get("company_id", {}).get("$in")
        f["company_id"] = company_id if allowed is None or company_id in allowed else "__none__"
    if in_stock:
        f["qty_on_hand"] = {"$gt": 0}
    cur = db.inventory_items.find(f).sort([("sku", 1), ("location", 1)])
    rows = await _redact(user, [_row(r) async for r in (cur if (low or alert) else cur.limit(limit))])
    if low or alert:
        rows = [r for r in rows if (r["alert"] == alert if alert else r["alert"])]
    return {"items": rows[:limit], "total": len(rows) if (low or alert) else await db.inventory_items.count_documents(f)}


@router.get("/parts")
async def parts(user: dict = Depends(require("inventory")), q: str | None = None, company_id: str | None = None,
                limit: int = Query(25, le=100)):
    """Part picker for operations (purchase requests, after-work reports): one row per SKU with availability.
    Inventory-view roles may read it; it carries no sales list price (that stays on the sales-only /catalog)."""
    f = search(q, "sku", "description")
    seen, rows = set(), []
    async for r in db.inventory_items.find(f, {"sku": 1, "description": 1, "category": 1}).sort("sku", 1):
        if r["sku"] in seen:
            continue
        seen.add(r["sku"])
        rows.append({"sku": r["sku"], "description": r.get("description"), "category": r.get("category", "part")})
        if len(rows) >= limit:
            break
    if company_id:
        ensure_company(user, company_id)
    company = company_id or next((c for c in user.get("company_ids", []) if c != "*"), "JBE-PH")
    for it in rows:
        av = await stock.availability(it["sku"], company)
        it["available"], it["group_available"] = av["available"], av["group_available"]
    return {"items": rows}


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
    rows = await _redact(user, [_row(r) async for r in db.inventory_items.find({"sku": sku, **scope_filter(user)})])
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
    for k, v in (("location", location), ("kind", kind)):
        if v:
            f[k] = v
    f.update(search(sku, "sku"))
    res = await page("stock_movements", f, [("at", -1)], limit)
    await _name_refs(res["items"])
    return res


async def _name_refs(items: list[dict]):
    """OPS-6: give each movement its document number and an app link, so a receipt jumps to its PO and an issue to its order."""
    def ids(t):
        return list({m["ref_id"] for m in items if m.get("ref_type") == t and m.get("ref_id")})
    gr = {d["_id"]: d async for d in db.goods_receipts.find({"_id": {"$in": ids("goods_receipt")}}, {"number": 1, "po_id": 1})}
    sh = {d["_id"]: d async for d in db.shipments.find({"_id": {"$in": ids("shipment")}}, {"number": 1, "so_id": 1})}
    qt = {d["_id"]: d async for d in db.quotations.find({"_id": {"$in": ids("quotation")}}, {"number": 1})}
    for m in items:
        t, i = m.get("ref_type"), m.get("ref_id")
        if t == "goods_receipt" and i in gr:
            m["ref_number"], m["ref_link"] = gr[i]["number"], f"/purchasing/orders/{gr[i]['po_id']}"
        elif t == "shipment" and i in sh:
            m["ref_number"], m["ref_link"] = sh[i]["number"], f"/logistics/orders/{sh[i]['so_id']}"
        elif t == "quotation" and i in qt:
            m["ref_number"], m["ref_link"] = qt[i]["number"], f"/sales/quotations/{i}"


ADJUST_SIGNOFF_QTY = 1000


class AdjustIn(BaseModel):
    sku: str
    location: str
    qty: int = Field(..., ge=-1_000_000, le=1_000_000, description="Positive adds stock, negative removes it")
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
    if abs(body.qty) > ADJUST_SIGNOFF_QTY and not await can(user, "inventory", "approve"):
        # P28 (SEC4-7): an adjustment mints or removes stock with no document behind it; a large one needs an approver
        raise HTTPException(403, f"Adjustments over {ADJUST_SIGNOFF_QTY} units need someone who can approve inventory")
    before = await db.inventory_items.find_one({"sku": body.sku, "location": body.location})
    row = await stock.move("adjustment", body.sku, body.location, body.qty, by=actor(user), note=body.reason,
                           defaults={"description": (before or {}).get("description") or body.sku})
    await audit.log(user, "stock.adjusted", "inventory", f"{body.sku}@{body.location}",
                    before={"qty_on_hand": (before or {}).get("qty_on_hand", 0)}, after={"qty_on_hand": row["qty_on_hand"]},
                    reason=body.reason, company_id=loc["company_id"])
    return (await _redact(user, [_row(row)]))[0]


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
    ensure_company(user, dst_loc["company_id"])  # P28 (SEC4-7): the destination must be one of the caller's companies too
    ref = f"trf:{body.sku}:{body.from_location}>{body.to_location}"
    await stock.move("transfer_out", body.sku, body.from_location, body.qty, by=actor(user), ref_type="transfer",
                     ref_id=ref, note=body.note)
    defaults = {k: src.get(k) for k in ("description", "category", "unit_cost", "currency")}
    defaults.update(reorder_point=0, safety_stock=0)
    try:
        dst = await stock.move("transfer_in", body.sku, body.to_location, body.qty, by=actor(user), ref_type="transfer",
                               ref_id=ref, note=body.note, defaults=defaults)
    except Exception:
        # the units already left the source: put them back so a failure between the two writes loses nothing
        await stock.move("transfer_in", body.sku, body.from_location, body.qty, by=actor(user), ref_type="transfer",
                         ref_id=ref + ":undo", note="Transfer failed, units returned")
        raise
    await audit.log(user, "stock.transferred", "inventory", body.sku,
                    after={"from": body.from_location, "to": body.to_location, "qty": body.qty}, company_id=src["company_id"])
    both = await _redact(user, [_row(await db.inventory_items.find_one({"_id": src["_id"]})), _row(dst)])
    return {"from": both[0], "to": both[1]}


async def _covering_requests(rows: list[dict]):
    """OPS-8: the open purchase request or order that already covers each alert (same company and SKU)."""
    skus = list({r["sku"] for r in rows})
    cover: dict[tuple, dict] = {}
    async for po in db.purchase_orders.find({"status": {"$in": list(PO_OPEN)},
                                             "lines.sku": {"$in": skus}}, {"number": 1, "company_id": 1, "lines.sku": 1}):
        for ln in po["lines"]:
            cover[(po["company_id"], ln["sku"])] = {"number": po["number"], "link": f"/purchasing/orders/{po['_id']}"}
    async for pr in db.purchase_requests.find({"status": {"$in": ["submitted", "approved", "rfq"]}, "lines.sku": {"$in": skus}},
                                              {"number": 1, "company_id": 1, "lines.sku": 1}):
        for ln in pr["lines"]:
            cover.setdefault((pr["company_id"], ln["sku"]), {"number": pr["number"], "link": f"/purchasing/requests/{pr['_id']}"})
    for r in rows:
        r["covered_by"] = cover.get((r.get("company_id"), r["sku"]))


@router.get("/alerts")
async def alerts(user: dict = Depends(require("inventory"))):
    """INV-05: low stock sorted into urgent and standard."""
    rows = await _redact(user, [_row(r) async for r in db.inventory_items.find(scope_filter(user))])
    rows = [r for r in rows if r["alert"]]
    rows.sort(key=lambda r: (r["alert"] != "urgent", r["available"]))
    await _covering_requests(rows)
    return {"items": rows, "urgent": sum(r["alert"] == "urgent" for r in rows),
            "standard": sum(r["alert"] == "standard" for r in rows)}
