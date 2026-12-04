"""P7 shared catalog lookups (owner: Agent A). Everyone imports these instead of re-reading the catalog.

Product line = inventory item `category` (handler, kit, part, consumable, ...). The supplier of a SKU is not stored on
`inventory_items`; it lives on `price_list_items.supplier_code` (seed/p1.py), so it is read from there. List prices are
the PHP list (company JBE-PH) with the USD list (JBE-US) as fallback."""

import time

from app.core.db import db

UNSPECIFIED = "unspecified"
_TTL = 300  # seconds; the catalog changes rarely
_cache: dict = {"at": 0.0, "skus": {}, "suppliers": {}}


async def _load() -> dict:
    if time.monotonic() - _cache["at"] < _TTL and _cache["skus"]:
        return _cache
    skus: dict[str, dict] = {}
    async for it in db.inventory_items.find({}, {"sku": 1, "description": 1, "category": 1}):
        skus.setdefault(it["sku"], {"sku": it["sku"], "description": it.get("description"),
                                    "category": it.get("category") or UNSPECIFIED, "supplier_code": None,
                                    "list_price": {}})
    async for p in db.price_list_items.find({}, {"sku": 1, "unit_price": 1, "currency": 1, "supplier_code": 1,
                                                 "valid_from": 1}).sort("valid_from", 1):
        row = skus.setdefault(p["sku"], {"sku": p["sku"], "description": None, "category": UNSPECIFIED,
                                         "supplier_code": None, "list_price": {}})
        if p.get("supplier_code"):
            row["supplier_code"] = p["supplier_code"]
        row["list_price"][p.get("currency") or "PHP"] = p.get("unit_price") or 0  # latest valid_from wins
    suppliers = {s["code"]: s.get("name") async for s in db.suppliers.find({}, {"code": 1, "name": 1})}
    _cache.update(at=time.monotonic(), skus=skus, suppliers=suppliers)
    return _cache


def clear_cache():
    _cache["at"] = 0.0


async def sku_info(sku: str) -> dict:
    """{sku, description, category (product line), supplier_code, supplier_name, list_price: {currency: minor}}."""
    c = await _load()
    row = c["skus"].get(sku) or {"sku": sku, "description": None, "category": UNSPECIFIED, "supplier_code": None,
                                 "list_price": {}}
    return {**row, "supplier_name": c["suppliers"].get(row.get("supplier_code"))}


async def supplier_name(code: str | None) -> str | None:
    return (await _load())["suppliers"].get(code) if code else None


async def list_price(sku: str, currency: str = "PHP") -> int:
    """List unit price in `currency` minor units, or 0 when the SKU has no list price in that currency."""
    return int((await sku_info(sku))["list_price"].get(currency) or 0)


async def price_php(sku: str) -> int:
    """PHP list price; converts the USD list when there is no PHP list (PLACEHOLDER price lists)."""
    info = await sku_info(sku)
    if info["list_price"].get("PHP"):
        return int(info["list_price"]["PHP"])
    usd = info["list_price"].get("USD")
    if not usd:
        return 0
    from app.modules.field.common import PhpConverter
    return await PhpConverter()(usd, "USD")


def model_sku(model: str | None) -> str | None:
    """'Test handler TH-5800' -> 'TH-5800' (installed equipment stores a model label, not a SKU)."""
    if not model:
        return None
    for part in reversed(model.split()):
        if "-" in part:
            return part
    return None
