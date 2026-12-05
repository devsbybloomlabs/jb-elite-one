"""Automatic quotation pricing (SAL-04): approved price list, live stock and standard lead times."""

from datetime import timedelta

from fastapi import HTTPException

from app.core import fx
from app.core.dates import local_today
from app.core.db import db
from app.rules import get


async def item_info(sku: str) -> dict | None:
    return await db.inventory_items.find_one({"sku": sku}, {"description": 1, "category": 1, "unit_cost": 1, "currency": 1})


async def list_price(sku: str, currency: str, company_id: str) -> dict | None:
    """Price from the approved list, preferring this company and currency; converts at BSP rate if needed."""
    for q in ({"sku": sku, "currency": currency, "company_id": company_id}, {"sku": sku, "currency": currency}):
        p = await db.price_list_items.find_one(q, sort=[("valid_from", -1)])
        if p:
            return {"minor": p["unit_price"], "source": "price_list", "supplier_code": p.get("supplier_code"),
                    "placeholder": p.get("placeholder", False)}
    p = await db.price_list_items.find_one({"sku": sku, "company_id": company_id}, sort=[("valid_from", -1)]) \
        or await db.price_list_items.find_one({"sku": sku}, sort=[("valid_from", -1)])
    if not p:
        return None
    conv = await fx.convert(p["unit_price"], p["currency"], currency)
    return {"minor": conv["amount_minor"], "source": f"price_list ({p['currency']} at BSP {conv['rate_date']})",
            "supplier_code": p.get("supplier_code"), "placeholder": p.get("placeholder", False)}


async def lead_time_days(sku: str, category: str | None, supplier_code: str | None) -> int:
    if supplier_code:
        s = await db.suppliers.find_one({"code": supplier_code}, {"lead_time_days": 1})
        if s and s.get("lead_time_days"):
            return int(s["lead_time_days"])
    defaults = await get("lead_time_defaults", {"part": 14, "handler": 180})
    return int(defaults.get(category or "part", defaults.get("part", 14)))


async def price_lines(lines_in: list[dict], currency: str, company_id: str) -> list[dict]:
    lines = []
    for i, ln in enumerate(lines_in):
        sku, qty = ln["sku"].strip(), int(ln["qty"])
        if qty <= 0:
            raise HTTPException(400, f"Line {i + 1}: quantity must be positive")
        info = await item_info(sku) or {}
        lp = await list_price(sku, currency, company_id)
        if not lp and ln.get("unit_price_minor") is None:
            raise HTTPException(400, f"{sku}: no approved price. Enter a price (it will need approval).")
        list_minor = lp["minor"] if lp else None
        if ln.get("unit_price_minor") is not None:
            unit = int(ln["unit_price_minor"])
        else:
            unit = round(list_minor * (1 - float(ln.get("discount_pct") or 0) / 100))
        disc = max(0.0, round((list_minor - unit) / list_minor * 100, 2)) if list_minor else None
        lines.append({
            "sku": sku, "description": ln.get("description") or info.get("description") or sku,
            "category": info.get("category") or "part", "qty": qty, "list_price_minor": list_minor,
            "price_source": lp["source"] if lp else "manual", "price_placeholder": bool(lp and lp["placeholder"]),
            "unit_price_minor": unit, "discount_pct": disc, "line_total_minor": unit * qty,
            "supplier_code": lp.get("supplier_code") if lp else None, "pricing_exception": list_minor is None,
        })
    return lines


async def needs_approval(lines: list[dict]) -> tuple[bool, float, list[str]]:
    free = float(await get("quote_discount_free_pct", 0))
    reasons, top = [], 0.0
    for ln in lines:
        if ln["pricing_exception"]:
            reasons.append(f"{ln['sku']}: no list price (pricing exception)")
            top = max(top, 100.0)
        elif ln["discount_pct"] and ln["discount_pct"] > free:
            reasons.append(f"{ln['sku']}: {ln['discount_pct']:g}% below list")
            top = max(top, ln["discount_pct"])
    return bool(reasons), top, reasons


def eta(days: int) -> str:
    return (local_today() + timedelta(days=days)).isoformat()
