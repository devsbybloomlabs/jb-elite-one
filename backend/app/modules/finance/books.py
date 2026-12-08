"""Manager.io books depth (P13c): credit and debit notes, fixed assets with monthly depreciation and disposal, and the
lock date. Every posting goes through ledger.post as one balanced entry in the company currency.

- Credit note: corrects a sales invoice (post-on-create means no edits). Reverses revenue and output VAT pro rata and
  lowers what the customer owes.
- Debit note: a supplier return or overcharge against a purchase invoice. Lowers what we owe the supplier.
- Fixed assets: register at cost, straight-line monthly depreciation (one entry per company per month, run once),
  disposal with gain or loss.
- Lock date: no entry on or before it. Manual entries are refused; automatic ones move to the day after."""

from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core import audit, seq
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, out
from app.modules.finance import ledger
from app.modules.finance.common import ACC, REVENUE_BY_CATEGORY
from app.rules import get, put, seed

router = APIRouter(tags=["finance"])

ACC_ACCUM_DEP = "1590"
ACC_DEP_EXP = "6800"
ACC_DISPOSAL = "7200"
ACC_FIXED = "1500"
EXTRA_ACCOUNTS = [(ACC_ACCUM_DEP, "Accumulated depreciation", "asset", "investing", {}),
                  (ACC_DEP_EXP, "Depreciation expense", "expense", None, {}),
                  (ACC_DISPOSAL, "Gain or loss on disposal of assets", "expense", None, {})]


async def seed_rules(db_):
    await seed(db_, "finance_lock_date", {}, category="finance", label="Lock date",
               description="Per company: no journal entry may be dated on or before this date (Manager.io lock date, P13c).",
               placeholder=False)


async def _ensure_accounts(company_id: str):
    for code, name, typ, cf, _ in EXTRA_ACCOUNTS:
        await db.accounts.update_one({"_id": f"{company_id}:{code}"}, {"$setOnInsert": {
            "company_id": company_id, "code": code, "name": name, "type": typ, "cf": cf, "intercompany": False,
            "control": None, "category": None, "active": True, "placeholder": True, "created_at": now()}}, upsert=True)


def _fx(amount: int, rate) -> int:
    return int((Decimal(amount) * Decimal(str(rate or 1))).quantize(Decimal(1)))


def _err(e: ledger.LedgerError):
    raise e  # LedgerError is already an HTTPException with the right status


# ---------- lock date ----------

class LockIn(BaseModel):
    company_id: str
    lock_date: date | None = None
    reason: str = Field(..., min_length=3)


@router.get("/finance/lock-date")
async def get_lock(company_id: str, user: dict = Depends(require("finance"))):
    return {"company_id": company_id, "lock_date": (await get("finance_lock_date", {}) or {}).get(company_id)}


@router.put("/finance/lock-date")
async def set_lock(body: LockIn, user: dict = Depends(require("finance", "approve"))):
    ensure_company(user, body.company_id)
    cur = await get("finance_lock_date", {}) or {}
    if body.lock_date:
        cur[body.company_id] = body.lock_date.isoformat()
    else:
        cur.pop(body.company_id, None)
    await put("finance_lock_date", cur, user, reason=body.reason)
    return {"company_id": body.company_id, "lock_date": cur.get(body.company_id)}


# ---------- credit notes ----------

class NoteIn(BaseModel):
    amount_minor: int = Field(..., gt=0, description="in the document's currency, tax included")
    reason: str = Field(..., min_length=3, max_length=300)
    on: date | None = None


@router.post("/finance/invoices/{iid}/credit-notes")
async def credit_note(iid: str, body: NoteIn, user: dict = Depends(require("finance", "create"))):
    inv = await db.invoices.find_one({"_id": iid, **scope_filter(user)})
    if not inv:
        raise HTTPException(404, "Invoice not found")
    if inv.get("status") in ("draft", "void", "cancelled"):
        raise HTTPException(409, "Only issued invoices take a credit note")
    credited = sum([n["amount_minor"] async for n in db.credit_notes.find({"invoice_id": iid}, {"amount_minor": 1})])
    room = int(inv["total_minor"]) - credited
    if body.amount_minor > room:
        raise HTTPException(422, f"The credit is more than is left to credit on this invoice ({room / 100:,.2f} {inv['currency']})")
    rate = (inv.get("functional") or {}).get("rate") or 1
    tax_rate = Decimal(str(inv.get("tax_rate_pct") or 0))
    tax = int((Decimal(body.amount_minor) * tax_rate / (100 + tax_rate)).quantize(Decimal(1))) if tax_rate else 0
    net = body.amount_minor - tax
    cat = ((inv.get("lines") or [{}])[0]).get("category")
    revenue = REVENUE_BY_CATEGORY.get(cat, ACC["service"])
    net_f, tax_f = _fx(net, rate), _fx(tax, rate)
    on = (body.on or date.today()).isoformat()
    nid = new_id("cn")
    number = await seq.next_number("CN", inv["company_id"])
    lines = [{"account": revenue, "debit_minor": net_f, "memo": body.reason},
             {"account": ACC["vat_out"], "debit_minor": tax_f},
             {"account": ACC["ar"], "credit_minor": net_f + tax_f, "dims": {"customer": inv.get("customer_code")}}]
    try:
        je = await ledger.post(company_id=inv["company_id"], on=on, lines=lines, memo=f"Credit note {number} on {inv['number']}",
                               source={"type": "credit_note", "id": nid, "number": number}, idempotency_key=f"cn:{nid}",
                               by=actor(user), auto=False)
    except ledger.LedgerError as e:
        _err(e)
    cut = min(body.amount_minor, int(inv.get("balance_minor") or 0))
    upd = {"$inc": {"balance_minor": -cut, "credited_minor": body.amount_minor}, "$set": {"updated_at": now()}}
    if int(inv.get("balance_minor") or 0) - cut <= 0 and inv.get("status") != "paid":
        upd["$set"]["status"] = "paid"
    await db.invoices.update_one({"_id": iid}, upd)
    doc = {"_id": nid, "number": number, "invoice_id": iid, "invoice_number": inv["number"], "company_id": inv["company_id"],
           "customer_code": inv.get("customer_code"), "customer_name": inv.get("customer_name"), "currency": inv["currency"],
           "amount_minor": body.amount_minor, "tax_minor": tax, "net_minor": net, "applied_minor": cut,
           "refund_due_minor": body.amount_minor - cut, "reason": body.reason, "date": je["date"], "entry_id": je["_id"],
           "created_by": actor(user), "created_at": now()}
    await db.credit_notes.insert_one(doc)
    await audit.log(user, "credit_note.created", "credit_note", nid, after=doc, company_id=inv["company_id"])
    return out(doc)


@router.get("/finance/credit-notes")
async def list_credit_notes(user: dict = Depends(require("finance")), company_id: str | None = None,
                            limit: int = Query(100, le=500), skip: int = 0):
    q = {**scope_filter(user), **({"company_id": company_id} if company_id else {})}
    return {"items": [out(n) async for n in db.credit_notes.find(q).sort("created_at", -1).skip(skip).limit(limit)],
            "total": await db.credit_notes.count_documents(q)}


class DebitNoteIn(NoteIn):
    tax_minor: int = Field(0, ge=0)
    account: str = Field(ACC["inventory"], description="what the return reduces: inventory by default")


@router.post("/finance/supplier-invoices/{sid}/debit-notes")
async def debit_note(sid: str, body: DebitNoteIn, user: dict = Depends(require("finance", "create"))):
    si = await db.supplier_invoices.find_one({"_id": sid, **scope_filter(user)})
    if not si:
        raise HTTPException(404, "Supplier invoice not found")
    noted = sum([n["amount_minor"] async for n in db.debit_notes.find({"supplier_invoice_id": sid}, {"amount_minor": 1})])
    room = int(si.get("total_minor") or 0) - noted
    if body.amount_minor > room or body.tax_minor >= body.amount_minor:
        raise HTTPException(422, f"The debit note is more than is left on this bill ({room / 100:,.2f} {si['currency']}), "
                                 "or its tax is not less than its amount")
    rate = ((si.get("ap") or {}).get("functional") or {}).get("rate") or 1
    total_f, tax_f = _fx(body.amount_minor, rate), _fx(body.tax_minor, rate)
    on = (body.on or date.today()).isoformat()
    nid = new_id("dn")
    number = await seq.next_number("DN", si["company_id"])
    lines = [{"account": ACC["ap"], "debit_minor": total_f, "dims": {"supplier": si.get("supplier_code")}},
             {"account": body.account, "credit_minor": total_f - tax_f, "memo": body.reason},
             {"account": ACC["vat_in"], "credit_minor": tax_f}]
    try:
        je = await ledger.post(company_id=si["company_id"], on=on, lines=lines, memo=f"Debit note {number} on {si.get('invoice_no')}",
                               source={"type": "debit_note", "id": nid, "number": number}, idempotency_key=f"dn:{nid}",
                               by=actor(user), auto=False)
    except ledger.LedgerError as e:
        _err(e)
    bal = int((si.get("ap") or {}).get("balance_minor") or 0)
    cut = min(body.amount_minor, bal)
    await db.supplier_invoices.update_one({"_id": sid}, {"$inc": {"ap.balance_minor": -cut, "debited_minor": body.amount_minor},
                                                         "$set": {"updated_at": now()}})
    doc = {"_id": nid, "number": number, "supplier_invoice_id": sid, "invoice_no": si.get("invoice_no"), "company_id": si["company_id"],
           "supplier_code": si.get("supplier_code"), "supplier_name": si.get("supplier_name"), "currency": si["currency"],
           "amount_minor": body.amount_minor, "tax_minor": body.tax_minor, "applied_minor": cut, "reason": body.reason,
           "date": je["date"], "entry_id": je["_id"], "created_by": actor(user), "created_at": now()}
    await db.debit_notes.insert_one(doc)
    await audit.log(user, "debit_note.created", "debit_note", nid, after=doc, company_id=si["company_id"])
    return out(doc)


@router.get("/finance/debit-notes")
async def list_debit_notes(user: dict = Depends(require("finance")), company_id: str | None = None,
                           limit: int = Query(100, le=500), skip: int = 0):
    q = {**scope_filter(user), **({"company_id": company_id} if company_id else {})}
    return {"items": [out(n) async for n in db.debit_notes.find(q).sort("created_at", -1).skip(skip).limit(limit)],
            "total": await db.debit_notes.count_documents(q)}


# ---------- fixed assets ----------

class AssetIn(BaseModel):
    company_id: str
    name: str = Field(..., min_length=2, max_length=160)
    category: str = Field("equipment", max_length=60)
    cost_minor: int = Field(..., gt=0)
    salvage_minor: int = Field(0, ge=0)
    life_months: int = Field(..., ge=1, le=600)
    acquired_on: date
    serial_no: str | None = None
    post_acquisition: bool = False
    paid_from: str = Field(ACC["bank"], description="account credited when post_acquisition is on")


def _monthly(a: dict) -> int:
    return max(0, (a["cost_minor"] - a["salvage_minor"]) // a["life_months"])


@router.post("/finance/fixed-assets")
async def create_asset(body: AssetIn, user: dict = Depends(require("finance", "create"))):
    ensure_company(user, body.company_id)
    if body.salvage_minor >= body.cost_minor:
        raise HTTPException(422, "Salvage value must be less than cost")
    await ledger.ensure_coa(body.company_id)
    await _ensure_accounts(body.company_id)
    aid = new_id("fa")
    number = await seq.next_number("FA", body.company_id)
    entry_id = None
    if body.post_acquisition:
        try:
            je = await ledger.post(company_id=body.company_id, on=body.acquired_on.isoformat(),
                                   lines=[{"account": ACC_FIXED, "debit_minor": body.cost_minor, "memo": body.name},
                                          {"account": body.paid_from, "credit_minor": body.cost_minor}],
                                   memo=f"Acquired {number} {body.name}", source={"type": "fixed_asset", "id": aid, "number": number},
                                   idempotency_key=f"fa-acq:{aid}", by=actor(user), auto=False)
            entry_id = je["_id"]
        except ledger.LedgerError as e:
            _err(e)
    doc = {"_id": aid, "number": number, **body.model_dump(exclude={"post_acquisition", "paid_from"}),
           "acquired_on": body.acquired_on.isoformat(), "method": "straight_line", "accumulated_minor": 0,
           "status": "active", "acquisition_entry_id": entry_id, "created_by": actor(user), "created_at": now()}
    doc["monthly_minor"] = _monthly(doc)
    await db.fixed_assets.insert_one(doc)
    await audit.log(user, "fixed_asset.created", "fixed_asset", aid, after=doc, company_id=body.company_id)
    return out(doc)


@router.get("/finance/fixed-assets")
async def list_assets(user: dict = Depends(require("finance")), company_id: str | None = None, status: str | None = None,
                      limit: int = Query(100, le=500), skip: int = 0):
    q = {**scope_filter(user), **({"company_id": company_id} if company_id else {}), **({"status": status} if status else {})}
    items = []
    async for a in db.fixed_assets.find(q).sort("acquired_on", -1).skip(skip).limit(limit):
        a = out(a)
        a["book_value_minor"] = a["cost_minor"] - a["accumulated_minor"]
        items.append(a)
    return {"items": items, "total": await db.fixed_assets.count_documents(q)}


class RunIn(BaseModel):
    company_id: str
    period: str = Field(..., pattern=r"^\d{4}-\d{2}$")


@router.post("/finance/depreciation-runs")
async def depreciation_run(body: RunIn, user: dict = Depends(require("finance", "approve"))):
    """Depreciate every active asset for one month in one balanced entry. Runs once per company and month."""
    ensure_company(user, body.company_id)
    y, m = int(body.period[:4]), int(body.period[5:])
    end = (date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1))
    if await db.depreciation_runs.find_one({"company_id": body.company_id, "period": body.period}):
        raise HTTPException(409, f"Depreciation for {body.period} has already been run")
    await _ensure_accounts(body.company_id)
    lines, touched, total = [], [], 0
    async for a in db.fixed_assets.find({"company_id": body.company_id, "status": "active", "acquired_on": {"$lte": end.isoformat()}}):
        left = a["cost_minor"] - a["salvage_minor"] - a["accumulated_minor"]
        amt = min(_monthly(a), left)
        if amt <= 0:
            continue
        touched.append((a["_id"], amt))
        total += amt
    if not total:
        raise HTTPException(409, "Nothing to depreciate for that month")
    rid = new_id("dep")
    lines = [{"account": ACC_DEP_EXP, "debit_minor": total, "memo": f"Depreciation {body.period}"},
             {"account": ACC_ACCUM_DEP, "credit_minor": total}]
    try:
        await db.depreciation_runs.insert_one({"_id": rid, "company_id": body.company_id, "period": body.period, "status": "posting",
                                               "created_at": now()})
    except Exception:
        raise HTTPException(409, f"Depreciation for {body.period} has already been run")
    try:
        je = await ledger.post(company_id=body.company_id, on=end.isoformat(), lines=lines, memo=f"Depreciation for {body.period}",
                               source={"type": "depreciation_run", "id": rid, "number": body.period},
                               idempotency_key=f"dep:{body.company_id}:{body.period}", by=actor(user), auto=False)
    except ledger.LedgerError as e:
        await db.depreciation_runs.delete_one({"_id": rid})
        _err(e)
    for aid, amt in touched:
        await db.fixed_assets.update_one({"_id": aid}, {"$inc": {"accumulated_minor": amt}, "$set": {"last_depreciated": body.period}})
    run = {"status": "posted", "entry_id": je["_id"], "total_minor": total, "assets": len(touched), "by": actor(user)}
    await db.depreciation_runs.update_one({"_id": rid}, {"$set": run})
    await audit.log(user, "depreciation.run", "depreciation_run", rid, after=run, company_id=body.company_id)
    return {"id": rid, "period": body.period, **run}


class DisposeIn(BaseModel):
    on: date
    proceeds_minor: int = Field(0, ge=0)
    to_account: str = Field(ACC["bank"])
    reason: str = Field(..., min_length=3)


@router.post("/finance/fixed-assets/{aid}/dispose")
async def dispose(aid: str, body: DisposeIn, user: dict = Depends(require("finance", "approve"))):
    a = await db.fixed_assets.find_one({"_id": aid, **scope_filter(user)})
    if not a:
        raise HTTPException(404, "Asset not found")
    if a["status"] != "active":
        raise HTTPException(409, "This asset is already disposed")
    book = a["cost_minor"] - a["accumulated_minor"]
    gain = body.proceeds_minor - book
    lines = [{"account": ACC_ACCUM_DEP, "debit_minor": a["accumulated_minor"]},
             {"account": body.to_account, "debit_minor": body.proceeds_minor},
             {"account": ACC_FIXED, "credit_minor": a["cost_minor"], "memo": a["name"]},
             {"account": ACC_DISPOSAL, **({"credit_minor": gain} if gain > 0 else {"debit_minor": -gain})}]
    try:
        je = await ledger.post(company_id=a["company_id"], on=body.on.isoformat(), lines=lines, memo=f"Disposal of {a['number']} {a['name']}",
                               source={"type": "fixed_asset_disposal", "id": aid, "number": a["number"]},
                               idempotency_key=f"fa-disp:{aid}", by=actor(user), auto=False)
    except ledger.LedgerError as e:
        _err(e)
    upd = {"status": "disposed", "disposed_on": body.on.isoformat(), "proceeds_minor": body.proceeds_minor, "gain_minor": gain,
           "disposal_entry_id": je["_id"], "disposal_reason": body.reason}
    await db.fixed_assets.update_one({"_id": aid}, {"$set": upd})
    await audit.log(user, "fixed_asset.disposed", "fixed_asset", aid, after=upd, company_id=a["company_id"])
    return out(await db.fixed_assets.find_one({"_id": aid}))
