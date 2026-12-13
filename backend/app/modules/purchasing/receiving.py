"""Goods receipts, supplier invoices with three-way matching, lead-time tracking and reorder (PUR-03/06, INV-05/06)."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core import audit, jobs, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, get_scoped, out
from app.modules.inventory import stock
from app.modules.inventory.stock import tier
from app.modules.logistics.orders import add_event, allocate_received
from app.modules.purchasing.service import open_request_skus, raise_request
from app.rules import get

register(Dataset("supplier_invoices", "Supplier invoices", "supplier_invoices", "purchasing",
                 [("invoice_no", "Invoice no."), ("supplier_name", "Supplier"), ("po_number", "PO"), ("invoice_date", "Date"),
                  ("currency", "Currency"), ("total_minor", "Total", "money"), ("match.status", "Match"),
                  ("status", "Status")],
                 scoped=True, sort=[("created_at", -1)]))

router = APIRouter(prefix="/purchasing", tags=["purchasing"])


class ReceiptLine(BaseModel):
    sku: str
    qty: int = Field(..., gt=0, le=1_000_000)
    location: str | None = None


class ReceiptIn(BaseModel):
    lines: list[ReceiptLine] = Field(..., min_length=1)
    received_date: date | None = None
    delivery_note: str | None = None


@router.post("/orders/{pid}/receipts")
async def receive(pid: str, body: ReceiptIn, user: dict = Depends(require("purchasing", "edit"))):
    """Goods in: stock goes up, and actual vs committed delivery is recorded per line (PUR-03)."""
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    if po["status"] not in ("sent", "partially_received", "approved"):
        raise HTTPException(409, f"Can't receive against a {po['status']} PO")
    received_on = (body.received_date or local_today()).isoformat()
    by = actor(user)
    for rl in body.lines:
        idx = next((i for i, ln in enumerate(po["lines"]) if ln["sku"] == rl.sku), None)
        if idx is None:
            raise HTTPException(400, f"{rl.sku} is not on {po['number']}")
        ln = po["lines"][idx]
        if ln["received_qty"] + rl.qty > ln["qty"]:
            raise HTTPException(400, f"{rl.sku}: receiving {rl.qty} would exceed the {ln['qty']} ordered")
    gr = {"_id": new_id("gr"), "number": await seq.next_number("GR", po["company_id"]), "po_id": pid, "po_number": po["number"],
          "company_id": po["company_id"], "supplier_code": po["supplier_code"], "received_date": received_on,
          "delivery_note": body.delivery_note, "lines": [], "received_by": by, "received_at": now()}
    for rl in body.lines:
        idx = next(i for i, ln in enumerate(po["lines"]) if ln["sku"] == rl.sku)
        ln = po["lines"][idx]
        loc = rl.location or ln["location"]
        await stock.move("receipt", rl.sku, loc, rl.qty, by=by, ref_type="goods_receipt", ref_id=gr["_id"],
                         defaults={"description": ln["description"], "category": "part", "unit_cost": ln["unit_price_minor"],
                                   "currency": po["currency"]}, cost=(ln["unit_price_minor"], po["currency"]))
        ln["received_qty"] += rl.qty
        ln["actual_date"] = received_on
        ln["days_late"] = (date.fromisoformat(received_on) - date.fromisoformat(ln["committed_date"])).days
        gr["lines"].append({"sku": rl.sku, "qty": rl.qty, "location": loc, "unit_price_minor": ln["unit_price_minor"]})
    done = all(ln["received_qty"] >= ln["qty"] for ln in po["lines"])
    upd = {"lines": po["lines"], "status": "received" if done else "partially_received", "updated_at": now()}
    if done:
        upd["received_date"] = received_on
        first = po.get("original_committed_date") or po["committed_date"]
        upd["days_late"] = (date.fromisoformat(received_on) - date.fromisoformat(first)).days
    await db.goods_receipts.insert_one(gr)
    await db.purchase_orders.update_one({"_id": pid}, {"$set": upd, "$push": {"receipt_ids": gr["_id"]}})
    from app.modules.finance import hooks  # FIN-05: inventory in, goods received not invoiced
    await hooks.goods_received(gr["_id"])
    await audit.log(user, "goods.received", "purchase_order", pid, after={"receipt": gr["number"], "lines": gr["lines"]},
                    company_id=po["company_id"])
    for so_id in po.get("sales_order_ids", []):
        await add_event(so_id, "receipt", f"{gr['number']}: goods received on {po['number']}", by)
    allocated = 0
    for rl in body.lines:
        allocated += await allocate_received(rl.sku, po["company_id"])
    await _rematch(pid)
    return {**out(gr), "allocated_to_orders": allocated, "po_status": upd["status"]}


class CloseShortIn(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/orders/{pid}/close-short")
async def close_short(pid: str, body: CloseShortIn, user: dict = Depends(require("purchasing", "approve"))):
    """P28 (FLOW4-6): the supplier will never send the rest. A partly received PO is closed as received with what came in:
    it stops counting as open (tile, Command Deck, late flags), the unfilled quantity goes back to its purchase request so
    it can be ordered again, and the customer orders waiting on it get a timeline line and logistics a heads-up."""
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    short = [{"sku": ln["sku"], "short": ln["qty"] - ln.get("received_qty", 0)} for ln in po["lines"]
             if ln.get("received_qty", 0) < ln["qty"]]
    if po["status"] != "partially_received" or not short:
        raise HTTPException(409, f"Only a partly received PO can be closed short (this one is {po['status'].replace('_', ' ')})")
    today = local_today().isoformat()
    first = po.get("original_committed_date") or po["committed_date"]
    res = await db.purchase_orders.update_one({"_id": pid, "status": "partially_received"}, {"$set": {
        "status": "received", "closed_short": True, "closed_short_reason": body.reason.strip(), "short_lines": short,
        "closed_short_by": actor(user), "received_date": today, "updated_at": now(),
        "days_late": (date.fromisoformat(today) - date.fromisoformat(first)).days}})
    if not res.modified_count:
        raise HTTPException(409, "The purchase order changed meanwhile; reload it")
    from app.modules.purchasing.service import PO_OPEN
    if po.get("purchase_request_id") and not await db.purchase_orders.find_one(
            {"purchase_request_id": po["purchase_request_id"], "_id": {"$ne": pid}, "status": {"$in": list(PO_OPEN)}}, {"_id": 1}):
        await db.purchase_requests.update_one({"_id": po["purchase_request_id"], "status": "ordered"},
                                              {"$set": {"status": "approved", "updated_at": now()}, "$unset": {"rfq_id": ""}})
    text = ", ".join(f"{s['short']} x {s['sku']}" for s in short[:4])
    for so_id in po.get("sales_order_ids", []):
        await add_event(so_id, "procurement", f"{po['number']} closed short ({text} will not arrive): {body.reason.strip()}",
                        actor(user))
    if po.get("sales_order_ids"):
        await notify(title=f"{po['number']} closed short", body=f"{text} will not arrive. {body.reason.strip()}", tier="urgent",
                     roles=["logistics_manager"], link=f"/purchasing/orders/{pid}", entity="purchase_order", entity_id=pid,
                     company_id=po["company_id"])
    await audit.log(user, "purchase_order.closed_short", "purchase_order", pid, after={"short": short}, reason=body.reason,
                    company_id=po["company_id"])
    await _rematch(pid)
    return out(await db.purchase_orders.find_one({"_id": pid}))


# ---------- supplier invoices + three-way match (PUR-06) ----------

class InvoiceLine(BaseModel):
    sku: str
    qty: int = Field(..., gt=0, le=1_000_000)
    unit_price_minor: int = Field(..., ge=0, le=10 ** 13)


class InvoiceIn(BaseModel):
    invoice_no: str = Field(..., min_length=1)
    invoice_date: date | None = None
    currency: str
    lines: list[InvoiceLine] = Field(..., min_length=1)
    total_minor: int | None = Field(None, ge=0, le=10 ** 15)


async def three_way(po: dict, inv: dict) -> dict:
    tol = await get("three_way_match_tolerance", {"qty": 0, "price_pct": 1.0})
    po_lines = {ln["sku"]: ln for ln in po["lines"]}
    other_invoiced: dict[str, int] = {}
    async for o in db.supplier_invoices.find({"po_id": po["_id"], "_id": {"$ne": inv["_id"]}, "status": {"$ne": "void"}}):
        for ln in o["lines"]:
            other_invoiced[ln["sku"]] = other_invoiced.get(ln["sku"], 0) + ln["qty"]
    issues, rows = [], []
    if inv["currency"] != po["currency"]:
        issues.append(f"Invoice is in {inv['currency']}, PO is in {po['currency']}")
    for ln in inv["lines"]:
        p = po_lines.get(ln["sku"])
        if not p:
            issues.append(f"{ln['sku']} is not on the PO")
            rows.append({"sku": ln["sku"], "ordered": 0, "received": 0, "invoiced": ln["qty"], "ok": False})
            continue
        invoiced_total = other_invoiced.get(ln["sku"], 0) + ln["qty"]
        ok = True
        if invoiced_total > p["received_qty"] + tol["qty"]:
            issues.append(f"{ln['sku']}: invoiced {invoiced_total}, received {p['received_qty']}")
            ok = False
        if invoiced_total > p["qty"] + tol["qty"]:
            issues.append(f"{ln['sku']}: invoiced {invoiced_total}, ordered {p['qty']}")
            ok = False
        diff_pct = abs(ln["unit_price_minor"] - p["unit_price_minor"]) / p["unit_price_minor"] * 100 if p["unit_price_minor"] else 0
        if diff_pct > tol["price_pct"]:
            issues.append(f"{ln['sku']}: price {ln['unit_price_minor'] / 100:,.2f} vs PO {p['unit_price_minor'] / 100:,.2f}")
            ok = False
        rows.append({"sku": ln["sku"], "ordered": p["qty"], "received": p["received_qty"], "invoiced": invoiced_total,
                     "po_price_minor": p["unit_price_minor"], "invoice_price_minor": ln["unit_price_minor"], "ok": ok})
    computed = sum(ln["qty"] * ln["unit_price_minor"] for ln in inv["lines"])
    if inv.get("stated_total_minor") is not None and abs(inv["stated_total_minor"] - computed) > 100:
        issues.append("Invoice total doesn't equal its lines")
    return {"status": "matched" if not issues else "discrepancy", "issues": issues, "lines": rows, "checked_at": now(),
            "tolerance": tol}


async def _rematch(po_id: str):
    """A later receipt can clear a discrepancy on an invoice that arrived first."""
    po = await db.purchase_orders.find_one({"_id": po_id})
    async for inv in db.supplier_invoices.find({"po_id": po_id, "status": "discrepancy"}):
        m = await three_way(po, inv)
        if m["status"] == "matched":
            await db.supplier_invoices.update_one({"_id": inv["_id"]}, {"$set": {"match": m, "status": "matched"}})
            from app.modules.finance import hooks
            await hooks.supplier_invoice_changed(inv["_id"])


@router.post("/orders/{pid}/invoices")
async def add_invoice(pid: str, body: InvoiceIn, user: dict = Depends(require("purchasing", "edit"))):
    po = await get_scoped("purchase_orders", pid, user, "Purchase order")
    if po["status"] in ("draft", "pending_approval", "cancelled"):
        raise HTTPException(409, f"Can't record an invoice on a {po['status'].replace('_', ' ')} PO")
    if await db.supplier_invoices.find_one({"supplier_code": po["supplier_code"], "invoice_no": body.invoice_no}):
        raise HTTPException(409, "That supplier invoice number is already recorded")
    inv = {"_id": new_id("sinv"), "invoice_no": body.invoice_no, "po_id": pid, "po_number": po["number"],
           "company_id": po["company_id"], "supplier_code": po["supplier_code"], "supplier_name": po["supplier_name"],
           "invoice_date": (body.invoice_date or local_today()).isoformat(), "currency": body.currency,
           "lines": [ln.model_dump() for ln in body.lines], "stated_total_minor": body.total_minor,
           "total_minor": sum(ln.qty * ln.unit_price_minor for ln in body.lines), "created_by": actor(user), "created_at": now()}
    inv["match"] = await three_way(po, inv)
    inv["status"] = inv["match"]["status"]
    await db.supplier_invoices.insert_one(inv)
    await db.purchase_orders.update_one({"_id": pid}, {"$push": {"invoice_ids": inv["_id"]}})
    from app.modules.finance import hooks  # FIN-02: a matched invoice becomes a payable
    await hooks.supplier_invoice_changed(inv["_id"])
    await audit.log(user, "supplier_invoice.recorded", "purchase_order", pid,
                    after={"invoice_no": body.invoice_no, "match": inv["status"], "issues": inv["match"]["issues"]},
                    company_id=po["company_id"])
    if inv["status"] == "discrepancy":
        await notify(title=f"Invoice {body.invoice_no} doesn't match {po['number']}", body="\n".join(inv["match"]["issues"]),
                     tier="urgent", roles=["purchasing_manager", "finance_manager"], link=f"/purchasing/orders/{pid}",
                     entity="supplier_invoice", entity_id=inv["_id"])
    return out(inv)


class ResolveIn(BaseModel):
    reason: str = Field(..., min_length=5)


@router.post("/invoices/{iid}/accept-variance")
async def accept_variance(iid: str, body: ResolveIn, user: dict = Depends(require("purchasing", "approve"))):
    inv = await get_scoped("supplier_invoices", iid, user, "Invoice")
    if inv["status"] != "discrepancy":
        raise HTTPException(409, "Only a flagged invoice needs this")
    await db.supplier_invoices.update_one({"_id": iid}, {"$set": {"status": "accepted_with_variance", "resolution": {
        "reason": body.reason, "by": actor(user), "at": now()}}})
    await audit.log(user, "supplier_invoice.variance_accepted", "purchase_order", inv["po_id"], reason=body.reason,
                    company_id=inv["company_id"])
    from app.modules.finance import hooks
    await hooks.supplier_invoice_changed(iid)
    return out(await db.supplier_invoices.find_one({"_id": iid}))


@router.get("/invoices")
async def list_invoices(user: dict = Depends(require("purchasing")), status: str | None = None):
    f = {**scope_filter(user), **({"status": status} if status else {})}
    return {"items": [out(i) async for i in db.supplier_invoices.find(f).sort("created_at", -1).limit(500)]}


# ---------- lead-time tracking (PUR-03) ----------

@router.get("/suppliers/{code}/performance")
async def performance(code: str, user: dict = Depends(require("purchasing"))):
    sup = await db.suppliers.find_one({"code": code})
    if not sup:
        raise HTTPException(404, "Supplier not found")
    lines, prices = [], {}
    async for po in db.purchase_orders.find({"supplier_code": code, **scope_filter(user)}).sort("created_at", 1):
        for ln in po["lines"]:
            prices.setdefault(ln["sku"], []).append({"po": po["number"], "date": po["created_at"].date().isoformat(),
                                                     "unit_price_minor": ln["unit_price_minor"], "currency": po["currency"]})
            if ln.get("actual_date"):
                lines.append({"po": po["number"], "sku": ln["sku"], "committed": ln["committed_date"],
                              "actual": ln["actual_date"], "days_late": ln["days_late"],
                              "quoted_lead_days": ln.get("lead_time_days")})
    n = len(lines)
    on_time = sum(1 for x in lines if x["days_late"] <= 0)
    return {"supplier": out(sup), "deliveries": lines, "count": n,
            "on_time_pct": round(on_time / n * 100, 1) if n else None,
            "avg_days_late": round(sum(max(0, x["days_late"]) for x in lines) / n, 1) if n else None,
            "price_history": prices}


@router.get("/lead-times")
async def lead_times(user: dict = Depends(require("purchasing"))):
    out_rows = []
    async for s in db.suppliers.find().sort("name", 1):
        perf = await performance(s["code"], user)
        out_rows.append({"supplier_code": s["code"], "name": s["name"], "standard_lead_days": s.get("lead_time_days"),
                         "deliveries": perf["count"], "on_time_pct": perf["on_time_pct"], "avg_days_late": perf["avg_days_late"]})
    return {"items": out_rows}


# ---------- reorder alerts and automatic purchase requests (INV-05/06) ----------

async def reorder_sweep() -> dict:
    alerts = {"urgent": 0, "standard": 0}
    requests = 0
    by_company: dict[str, list[dict]] = {}
    async for row in db.inventory_items.find({}):
        t = tier(row)
        if not t:
            continue
        alerts[t] += 1
        by_company.setdefault(row["company_id"], []).append({**row, "tier": t})
    for company_id, rows in by_company.items():
        covered = await open_request_skus(company_id)
        lines = []
        for r in rows:
            if r["sku"] in covered:
                continue
            target = max(r.get("reorder_point", 0) * 2, r.get("safety_stock", 0) + 1)
            qty = target - (r.get("qty_on_hand", 0) - r.get("qty_reserved", 0))
            if qty > 0:
                lines.append({"sku": r["sku"], "qty": qty, "description": r.get("description"), "location": r["location"]})
                covered.add(r["sku"])
        urgent = [r for r in rows if r["tier"] == "urgent"]
        if urgent:
            await notify(title=f"{len(urgent)} items out of or below safety stock ({company_id})",
                         body=", ".join(r["sku"] for r in urgent[:8]), tier="urgent",
                         roles=["purchasing_manager"], link="/inventory?low=1", entity="inventory")
        if lines:
            await raise_request(company_id=company_id, lines=lines, source="reorder", by=None,
                                note="Raised automatically from low-stock alerts")
            requests += 1
    return {**alerts, "purchase_requests": requests}


jobs.register("reorder_sweep", reorder_sweep, description="Low-stock alerts and automatic purchase requests (INV-05/06)",
              hour="7,13", minute=30)
