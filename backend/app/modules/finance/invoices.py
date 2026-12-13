"""FIN-01 milestone invoicing and FIN-02 receivables and payables.

Customer invoices come from a sales order's billing milestones (rule `billing_milestones`, PLACEHOLDER until
input 3) or are raised by hand (service work). A milestone invoice is created as a draft when its trigger
happens (PO accepted, delivered) and posts to the ledger when finance issues it. Receipts (finance entry,
LOG-07 wires recorded by logistics, or matched bank lines) apply to invoices and post with realised FX.
Supplier invoices from purchasing (PUR-06) become payables once matched or accepted; payments out need
the `payment` approval chain (AI-07) before they can be marked paid."""

import datetime as dt
from decimal import Decimal
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, constr, field_validator

from app.core import approvals, audit, seq
from app.core.dates import local_today
from app.core.db import db
from app.core.export import Dataset, register
from app.core.ids import new_id, now
from app.core.money import CURRENCIES
from app.core.notifications import notify
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, get_scoped, out, search
from app.modules.finance import ledger, queries
from app.modules.finance.common import (ACC, AP_UNPAID, INVOICE_OPEN, DEFAULT_COGS_PCT, DEFAULT_MILESTONES, REVENUE_BY_CATEGORY, company,
                                        convert, due_date, split_pct)
from app.rules import get
from app.modules.finance.common import AP_UNPAID

register(Dataset("invoices", "Customer invoices", "invoices", "finance",
                 [("number", "Invoice"), ("company_id", "Company"), ("customer_name", "Customer"),
                  ("so_number", "Sales order"), ("milestone.label", "Milestone"), ("issue_date", "Issued"),
                  ("due_date", "Due"), ("total_minor", "Total", "money"), ("balance_minor", "Balance", "money"),
                  ("status", "Status")], scoped=True, sort=[("created_at", -1)]))
register(Dataset("payables", "Supplier invoices (payables)", "supplier_invoices", "finance",
                 [("invoice_no", "Invoice"), ("company_id", "Company"), ("supplier_name", "Supplier"),
                  ("po_number", "PO"), ("invoice_date", "Invoice date"), ("ap.due_date", "Due"),
                  ("total_minor", "Total", "money"), ("ap.balance_minor", "Balance", "money"), ("ap.status", "Status")],
                 scoped=True, sort=[("invoice_date", -1)], base_filter={"ap": {"$exists": True}}))

router = APIRouter(prefix="/finance", tags=["finance"])
SYSTEM = {"id": "system", "name": "System"}
OPEN = INVOICE_OPEN
AP_READY = ("matched", "accepted_with_variance")


def today() -> str:
    return local_today().isoformat()


def share(total_f: int, total: int, paid_before: int, amount: int) -> int:
    """Booked (functional) amount cleared by a payment, as the difference of cumulative shares. Each payment's
    share depends only on what was paid before it (read atomically), so concurrent payments sum exactly to the
    booked total when the document is fully paid."""
    cum = lambda paid: total_f if paid >= total else int(round(total_f * paid / total))  # noqa: E731
    return cum(paid_before + amount) - cum(paid_before)


# ---------- milestones ----------

async def billing_plan(so: dict) -> dict:
    rule = await get("billing_milestones", DEFAULT_MILESTONES)
    project = any(ln.get("category") in rule.get("project_categories", []) for ln in so["lines"])
    steps = rule["project" if project else "standard"]
    return {"plan": "project" if project else "standard",
            "milestones": [{**s, "status": "pending", "invoice_id": None, "invoice_number": None} for s in steps]}


async def ensure_billing(so: dict) -> dict:
    if not so.get("billing"):
        so["billing"] = await billing_plan(so)
        await db.sales_orders.update_one({"_id": so["_id"], "billing": {"$exists": False}},
                                         {"$set": {"billing": so["billing"]}})
        so = await db.sales_orders.find_one({"_id": so["_id"]})
    return so


def _milestone_lines(so: dict, ms: dict, last: bool) -> list[dict]:
    lines = []
    for i, ln in enumerate(so["lines"]):
        total = ln["line_total_minor"]
        if last:  # the final milestone takes what is left, so rounding never drifts
            billed = sum(split_pct(total, m["pct"]) for m in so["billing"]["milestones"] if m["key"] != ms["key"])
            amt = total - billed
        else:
            amt = split_pct(total, ms["pct"])
        if amt:
            lines.append({"sku": ln.get("sku"), "description": f"{ln.get('description') or ln.get('sku')} ({ms['pct']:g}%)",
                          "category": ln.get("category"), "qty": ln["qty"], "unit_price_minor": ln["unit_price_minor"],
                          "amount_minor": amt})
    return lines


async def _customer(company_id: str, code: str) -> dict:
    return await db.customers.find_one({"code": code, "company_id": company_id}) or \
        await db.customers.find_one({"code": code}) or {}


async def _new_invoice(*, company_id: str, customer_code: str, customer_name: str, currency: str, lines: list[dict],
                       so: dict | None, milestone: dict | None, by: dict, issue_date: str | None = None) -> dict:
    await company(company_id)  # 404 for an unknown company
    cust = await _customer(company_id, customer_code)
    rate = await queries.sales_tax_rate(company_id, cust.get("country"))  # zero-rated export (PLACEHOLDER treatment)
    subtotal = sum(ln["amount_minor"] for ln in lines)
    tax = split_pct(subtotal, rate)
    inv = {"_id": new_id("inv"), "number": None, "company_id": company_id, "customer_code": customer_code,
           "customer_name": customer_name, "customer_email": None, "so_id": so["_id"] if so else None,
           "so_number": so["number"] if so else None, "milestone": milestone, "currency": currency, "lines": lines,
           "subtotal_minor": subtotal, "tax_rate_pct": rate, "tax_minor": tax, "total_minor": subtotal + tax,
           "paid_minor": 0, "balance_minor": subtotal + tax, "terms_days": int(cust.get("payment_terms_days") or 30),
           "issue_date": issue_date, "due_date": None, "status": "draft", "functional": None, "entry_id": None,
           "reminders": [], "notes": [], "hold": False, "created_by": by, "created_at": now(), "updated_at": now()}
    contact = (so or {}).get("contact") or {}
    inv["customer_email"] = contact.get("email")
    if not inv["customer_email"]:
        c = await db.contacts.find_one({"customer_code": customer_code, "is_primary": True}, {"email": 1})
        inv["customer_email"] = c.get("email") if c else None
    await db.invoices.insert_one(inv)
    return inv


async def invoice_milestone(so: dict, key: str, *, by: dict, on: str | None = None) -> dict | None:
    """Create the draft invoice for one milestone (idempotent per SO + milestone)."""
    so = await ensure_billing(so)
    ms_list = so["billing"]["milestones"]
    ms = next((m for m in ms_list if m["key"] == key), None)
    if not ms:
        raise HTTPException(404, "Milestone not found")
    if ms.get("invoice_id"):
        return await db.invoices.find_one({"_id": ms["invoice_id"]})
    # claim the milestone first so two triggers can't both invoice it
    claimed = await db.sales_orders.update_one(
        {"_id": so["_id"], "billing.milestones": {"$elemMatch": {"key": key, "status": "pending"}}},
        {"$set": {"billing.milestones.$.status": "invoicing"}})
    if not claimed.modified_count:
        fresh = await db.sales_orders.find_one({"_id": so["_id"]})
        m = next(m for m in fresh["billing"]["milestones"] if m["key"] == key)
        return await db.invoices.find_one({"_id": m["invoice_id"]}) if m.get("invoice_id") else None
    last = ms is ms_list[-1]
    try:
        inv = await _new_invoice(company_id=so["company_id"], customer_code=so["customer_code"],
                                 customer_name=so["customer_name"], currency=so["currency"],
                                 lines=_milestone_lines(so, ms, last), so=so,
                                 milestone={k: ms[k] for k in ("key", "label", "pct", "trigger")}, by=by, issue_date=on)
    except BaseException:  # give the claim back, so the trigger or the nightly sync can invoice it later
        await db.sales_orders.update_one(
            {"_id": so["_id"], "billing.milestones": {"$elemMatch": {"key": key, "status": "invoicing"}}},
            {"$set": {"billing.milestones.$.status": "pending"}})
        raise
    await db.sales_orders.update_one({"_id": so["_id"], "billing.milestones.key": key},
                                     {"$set": {"billing.milestones.$.status": "invoiced",
                                               "billing.milestones.$.invoice_id": inv["_id"]}})
    rule = await get("billing_milestones", DEFAULT_MILESTONES)
    if rule.get("auto_issue"):
        inv = await issue(inv, by=by, on=on)
    else:
        await notify(title=f"Invoice ready to issue: {so['number']} {ms['label']}",
                     body=f"{so['customer_name']}: draft {so['currency']} {inv['total_minor'] / 100:,.2f}",
                     roles=["accountant", "finance_manager"], link=f"/finance/sales-invoices/{inv['_id']}",
                     entity="invoice", entity_id=inv["_id"])
    return inv


async def run_trigger(so: dict, trigger: str, *, by: dict, on: str | None = None) -> list[dict]:
    so = await ensure_billing(so)
    made = []
    for m in so["billing"]["milestones"]:
        if m["trigger"] == trigger and m["status"] == "pending":
            inv = await invoice_milestone(so, m["key"], by=by, on=on)
            if inv:
                made.append(inv)
    return made


# ---------- issuing and posting ----------

async def issue(inv: dict, *, by: dict, on: str | None = None) -> dict:
    if inv["status"] != "draft":
        raise HTTPException(409, "Only a draft invoice can be issued")
    on = on or today()
    claimed = await db.invoices.update_one({"_id": inv["_id"], "status": "draft"}, {"$set": {"status": "issuing"}})
    if not claimed.modified_count:
        raise HTTPException(409, "This invoice is already being issued")
    try:
        number = inv.get("number") or await seq.next_number("INV", inv["company_id"])
        func_cur = (await company(inv["company_id"]))["currency"]
        total_f, rate = await convert(inv["total_minor"], inv["currency"], func_cur, on)
        rev: dict[str, int] = {}
        for ln in inv["lines"]:
            acct = ln.get("account") or REVENUE_BY_CATEGORY.get(ln.get("category") or "", ACC["service"])
            rev[acct] = rev.get(acct, 0) + ln["amount_minor"]
        rev_f = {a: (await convert(v, inv["currency"], func_cur, on))[0] for a, v in rev.items()}
        tax_f = total_f - sum(rev_f.values())
        dims = {"customer": inv["customer_code"]}
        lines = [{"account": ACC["ar"], "debit_minor": total_f, "dims": dims}]
        lines += [{"account": a, "credit_minor": v, "dims": {**dims, "product_line": _cat_of(a)}} for a, v in rev_f.items()]
        if tax_f > 0:
            lines.append({"account": ACC["vat_out"], "credit_minor": tax_f, "dims": dims})
        elif tax_f < 0:  # rounding when there's no tax: fold into the first revenue line
            lines[1]["credit_minor"] += tax_f
        je = await ledger.post(company_id=inv["company_id"], on=on, lines=lines, memo=f"Invoice {number} {inv['customer_name']}",
                               source={"type": "invoice", "id": inv["_id"], "number": number},
                               idempotency_key=f"invoice:{inv['_id']}", by=by,
                               txn={"currency": inv["currency"], "amount_minor": inv["total_minor"], "rate": rate})
    except Exception:
        await db.invoices.update_one({"_id": inv["_id"], "status": "issuing"}, {"$set": {"status": "draft"}})
        raise
    upd = {"number": number, "status": "issued", "issue_date": je["date"], "due_date": due_date(je["date"], inv["terms_days"]),
           "functional": {"currency": func_cur, "rate": rate, "total_minor": total_f, "relieved_minor": 0},
           "entry_id": je["_id"], "issued_by": by, "updated_at": now()}
    await db.invoices.update_one({"_id": inv["_id"]}, {"$set": upd})
    if inv.get("so_id") and (inv.get("milestone") or {}).get("trigger") == "delivered":
        so = await db.sales_orders.find_one({"_id": inv["so_id"]})
        if so:  # cost of sales is recognised with the delivery invoice, so margin lands in one period
            await post_cogs(so, je["date"])
    await audit.log(by, "invoice.issued", "invoice", inv["_id"], after={"number": number, "total_minor": inv["total_minor"],
                                                                       "currency": inv["currency"]},
                    company_id=inv["company_id"])
    return await db.invoices.find_one({"_id": inv["_id"]})


def _cat_of(account: str) -> str | None:
    return next((c for c, a in REVENUE_BY_CATEGORY.items() if a == account), None)


async def post_cogs(so: dict, on: str) -> dict | None:
    """Cost of the goods delivered (posted with the delivery invoice): Dr COGS / Cr Inventory at item cost (estimate when no cost is known)."""
    func_cur = (await company(so["company_id"]))["currency"]
    lines, total = [], 0
    for ln in so["lines"]:
        item = await db.inventory_items.find_one({"sku": ln.get("sku"), "unit_cost": {"$gt": 0}},
                                                 {"unit_cost": 1, "currency": 1})
        if item:
            cost, cur = item["unit_cost"] * ln["qty"], item.get("currency") or "USD"
        else:
            cost, cur = split_pct(ln["line_total_minor"], DEFAULT_COGS_PCT), so["currency"]
        f, _ = await convert(cost, cur, func_cur, on)
        if f:
            lines.append({"account": ACC["cogs"], "debit_minor": f,
                          "dims": {"product_line": ln.get("category"), "customer": so["customer_code"]}})
            total += f
    if not total:
        return None
    lines.append({"account": ACC["inventory"], "credit_minor": total, "dims": {"customer": so["customer_code"]}})
    return await ledger.post(company_id=so["company_id"], on=on, lines=lines, memo=f"Cost of goods delivered {so['number']}",
                             source={"type": "delivery", "id": so["_id"], "number": so["number"]},
                             idempotency_key=f"cogs:{so['_id']}")


# ---------- receipts ----------

async def apply_receipt(inv: dict, *, amount_minor: int, on: str, by: dict, method: str, reference: str | None,
                        payment_id: str | None = None, bank_line_id: str | None = None,
                        cash_account: str | None = None) -> dict:
    if inv["status"] not in OPEN:
        raise HTTPException(409, "Receipts apply to issued invoices with a balance")
    if amount_minor <= 0:
        raise HTTPException(400, "Amount must be positive")
    if amount_minor > inv["balance_minor"]:
        raise HTTPException(400, f"Amount is more than the {inv['currency']} {inv['balance_minor'] / 100:,.2f} still owed")
    # reserve the amount atomically against the balance so concurrent receipts can't overpay
    res = await db.invoices.find_one_and_update(
        {"_id": inv["_id"], "balance_minor": {"$gte": amount_minor}, "status": {"$in": list(OPEN)}},
        {"$inc": {"balance_minor": -amount_minor, "paid_minor": amount_minor}})
    if not res:
        raise HTTPException(409, "The invoice changed; reload and try again")
    rcp_id = new_id("rcp")
    try:
        func = inv["functional"]
        bank_f, rate = await convert(amount_minor, inv["currency"], func["currency"], on)
        relieve = share(func["total_minor"], inv["total_minor"], res["paid_minor"], amount_minor)
        diff = bank_f - relieve
        dims = {"customer": inv["customer_code"]}
        lines = [{"account": cash_account or ACC["bank"], "debit_minor": bank_f, "dims": dims},
                 {"account": ACC["ar"], "credit_minor": relieve, "dims": dims}]
        if diff > 0:
            lines.append({"account": ACC["fx"], "credit_minor": diff, "memo": "Realised FX gain"})
        elif diff < 0:
            lines.append({"account": ACC["fx"], "debit_minor": -diff, "memo": "Realised FX loss"})
        je = await ledger.post(company_id=inv["company_id"], on=on, lines=lines,
                               memo=f"Receipt {reference or ''} for {inv['number']}".strip(),
                               source={"type": "receipt", "id": rcp_id, "number": inv["number"]},
                               idempotency_key=f"receipt:{payment_id or bank_line_id or rcp_id}", by=by,
                               txn={"currency": inv["currency"], "amount_minor": amount_minor, "rate": rate})
    except Exception:
        await db.invoices.update_one({"_id": inv["_id"]}, {"$inc": {"balance_minor": amount_minor, "paid_minor": -amount_minor}})
        raise
    rcp = {"_id": rcp_id, "company_id": inv["company_id"], "customer_code": inv["customer_code"],
           "customer_name": inv["customer_name"], "invoice_id": inv["_id"], "invoice_number": inv["number"],
           "currency": inv["currency"], "amount_minor": amount_minor, "date": je["date"], "method": method,
           "reference": reference, "payment_id": payment_id, "bank_line_id": bank_line_id,
           "functional_minor": bank_f, "fx_diff_minor": diff, "entry_id": je["_id"], "reconciled": bool(bank_line_id),
           "recorded_by": by, "created_at": now()}
    await db.receipts.insert_one(rcp)
    await db.invoices.update_one({"_id": inv["_id"]}, {"$inc": {"functional.relieved_minor": relieve}})
    # status from the stored balance, not this receipt's snapshot: two receipts finishing out of order must
    # still leave a fully paid invoice "paid"
    zero = {"$lte": ["$balance_minor", 0]}
    await db.invoices.update_one({"_id": inv["_id"], "status": {"$in": [*OPEN, "paid"]}}, [{"$set": {
        "status": {"$cond": [zero, "paid", "partially_paid"]},
        "paid_date": {"$cond": [zero, {"$ifNull": ["$paid_date", je["date"]]}, "$$REMOVE"]},
        "updated_at": now()}}])
    await audit.log(by, "receipt.applied", "invoice", inv["_id"], after={"amount_minor": amount_minor, "reference": reference,
                                                                        "receipt": rcp_id}, company_id=inv["company_id"])
    if inv.get("so_id"):  # P28 (FLOW4-17): a delivered order that is now fully paid closes
        from app.modules.logistics.orders import close_if_settled
        try:
            await close_if_settled(inv["so_id"], by)
        except Exception:  # the receipt is in the books; the order closes on the next payment or delivery check
            pass
    return rcp


async def apply_payment_record(pay: dict, by: dict | None = None) -> dict | None:
    """A LOG-07 payment (USD wire recorded by logistics) applied to the order's invoice. Unmatched payments
    stay 'unapplied' for finance to place by hand."""
    if pay.get("receipt_id") or pay.get("finance_status") in ("applied", "unapplied"):
        return None
    # claim the payment first, so the hook and the nightly sync (or a retry) can't both apply it
    stale = now() - timedelta(minutes=10)
    claim = await db.payments.update_one(
        {"_id": pay["_id"], "receipt_id": None,
         "$or": [{"finance_status": None}, {"finance_status": "applying", "applying_at": {"$lt": stale}}]},
        {"$set": {"finance_status": "applying", "applying_at": now()}})
    if not claim.modified_count:
        return None
    try:
        return await _apply_payment_record(pay, by)
    except BaseException:
        await db.payments.update_one({"_id": pay["_id"], "finance_status": "applying"},
                                     {"$unset": {"finance_status": "", "applying_at": ""}})
        raise


async def _apply_payment_record(pay: dict, by: dict | None) -> dict | None:
    f = {"company_id": pay["company_id"], "status": {"$in": list(OPEN)}, "currency": pay["currency"]}
    inv = None
    if pay.get("invoice_no"):
        inv = await db.invoices.find_one({**f, "number": pay["invoice_no"].strip()})
    if not inv and pay.get("so_id"):
        inv = await db.invoices.find_one({**f, "so_id": pay["so_id"], "balance_minor": {"$gte": pay["amount_minor"]}},
                                         sort=[("issue_date", 1)])
    if not inv or inv["balance_minor"] < pay["amount_minor"]:
        await db.payments.update_one({"_id": pay["_id"]}, {"$set": {"finance_status": "unapplied"},
                                                            "$unset": {"applying_at": ""}})
        return None
    on = min(pay["received_date"], today())  # a wire dated ahead is booked today, never in the future
    rcp = await apply_receipt(inv, amount_minor=pay["amount_minor"], on=max(on, inv["issue_date"]),
                              by=by or pay.get("recorded_by") or SYSTEM, method=pay.get("method") or "wire",
                              reference=pay.get("bank_reference"), payment_id=pay["_id"])
    await db.payments.update_one({"_id": pay["_id"]}, {"$set": {"finance_status": "applied", "receipt_id": rcp["_id"],
                                                                "applied_invoice": inv["number"]},
                                                       "$unset": {"applying_at": ""}})
    return rcp


# ---------- payables ----------

async def open_payable(inv: dict) -> dict | None:
    """Matched or accepted supplier invoice -> payable: Dr GRNI / Cr AP in the company's currency."""
    if inv.get("ap") or inv.get("status") not in AP_READY:
        return None
    func_cur = (await company(inv["company_id"]))["currency"]
    total_f, rate = await convert(inv["total_minor"], inv["currency"], func_cur, inv["invoice_date"])
    dims = {"supplier": inv["supplier_code"]}
    je = await ledger.post(company_id=inv["company_id"], on=inv["invoice_date"],
                           lines=[{"account": ACC["grni"], "debit_minor": total_f, "dims": dims},
                                  {"account": ACC["ap"], "credit_minor": total_f, "dims": dims}],
                           memo=f"Supplier invoice {inv['invoice_no']} {inv['supplier_name']}",
                           source={"type": "supplier_invoice", "id": inv["_id"], "number": inv["invoice_no"]},
                           idempotency_key=f"ap:{inv['_id']}",
                           txn={"currency": inv["currency"], "amount_minor": inv["total_minor"], "rate": rate})
    sup = await db.suppliers.find_one({"code": inv["supplier_code"]}, {"payment_terms_days": 1}) or {}
    ap = {"due_date": due_date(je["date"], sup.get("payment_terms_days") or 30), "paid_minor": 0, "scheduled_minor": 0,
          "balance_minor": inv["total_minor"], "status": "open", "entry_id": je["_id"],
          "functional": {"currency": func_cur, "rate": rate, "total_minor": total_f, "relieved_minor": 0}}
    await db.supplier_invoices.update_one({"_id": inv["_id"], "ap": {"$exists": False}}, {"$set": {"ap": ap}})
    return ap


async def post_goods_receipt(gr: dict, po: dict) -> dict | None:
    """Goods in: Dr Inventory / Cr GRNI at the PO price."""
    func_cur = (await company(gr["company_id"]))["currency"]
    total = sum(ln["qty"] * ln["unit_price_minor"] for ln in gr["lines"])
    f, rate = await convert(total, po["currency"], func_cur, gr["received_date"])
    if not f:
        return None
    dims = {"supplier": gr["supplier_code"]}
    return await ledger.post(company_id=gr["company_id"], on=gr["received_date"],
                             lines=[{"account": ACC["inventory"], "debit_minor": f, "dims": dims},
                                    {"account": ACC["grni"], "credit_minor": f, "dims": dims}],
                             memo=f"Goods received {gr['number']} on {po['number']}",
                             source={"type": "goods_receipt", "id": gr["_id"], "number": gr["number"]},
                             idempotency_key=f"grni:{gr['_id']}",
                             txn={"currency": po["currency"], "amount_minor": total, "rate": rate})


async def settle_direct_payment(pmt: dict, *, on: str, by: dict, bank_line_id: str | None = None) -> dict:
    """An approved direct payment (P12 Payments tab, no supplier invoice) confirmed as paid: Dr each account / Cr Bank."""
    claimed = await db.ap_payments.update_one({"_id": pmt["_id"], "status": "approved"}, {"$set": {"status": "paying"}})
    if not claimed.modified_count:
        raise HTTPException(409, "This payment is already being settled")
    try:
        func_cur = (await company(pmt["company_id"]))["currency"]
        lines, total_f = [], 0
        for ln in pmt["lines"]:
            f, _ = await convert(ln["amount_minor"], pmt["currency"], func_cur, on)
            lines.append({"account": ln["account"], "debit_minor": f, "memo": ln.get("description")})
            total_f += f
        lines.append({"account": ACC["bank"], "credit_minor": total_f,
                      "dims": {"bank_account": pmt.get("bank_account_id")}})
        je = await ledger.post(company_id=pmt["company_id"], on=on, lines=lines,
                               memo=f"Payment {pmt['number']} to {pmt.get('payee') or pmt.get('supplier_name') or ''}".strip(),
                               source={"type": "ap_payment", "id": pmt["_id"], "number": pmt["number"]},
                               idempotency_key=f"ap_payment:{pmt['_id']}", by=by,
                               txn={"currency": pmt["currency"], "amount_minor": pmt["amount_minor"]})
    except Exception:
        await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {"status": "approved"}})
        raise
    await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {
        "status": "paid", "paid_date": je["date"], "entry_id": je["_id"], "bank_line_id": bank_line_id,
        "reconciled": bool(bank_line_id), "paid_by": by}})
    await audit.log(by, "ap_payment.paid", "ap_payment", pmt["_id"], after={"payment": pmt["number"],
                                                                         "amount_minor": pmt["amount_minor"]},
                    company_id=pmt["company_id"])
    return await db.ap_payments.find_one({"_id": pmt["_id"]})


async def settle_ap_payment(pmt: dict, *, on: str, by: dict, bank_line_id: str | None = None) -> dict:
    """An approved payment confirmed as paid (by hand or by a matched bank line): Dr AP / Cr Bank (+ FX)."""
    if pmt["status"] != "approved":
        raise HTTPException(409, "Only an approved payment can be marked paid")
    if pmt.get("kind") == "direct":
        return await settle_direct_payment(pmt, on=on, by=by, bank_line_id=bank_line_id)
    claimed = await db.ap_payments.update_one({"_id": pmt["_id"], "status": "approved"}, {"$set": {"status": "paying"}})
    if not claimed.modified_count:
        raise HTTPException(409, "This payment is already being settled")
    amt = pmt["amount_minor"]
    # take the amount off the payable atomically; refuses to go below zero, so two settles can't overpay
    inv = await db.supplier_invoices.find_one_and_update(
        {"_id": pmt["supplier_invoice_id"], "ap.balance_minor": {"$gte": amt}},
        {"$inc": {"ap.balance_minor": -amt, "ap.paid_minor": amt, "ap.scheduled_minor": -amt}})
    if not inv:
        await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {"status": "approved"}})
        raise HTTPException(409, "This payment is more than the invoice still owes")
    try:
        func = inv["ap"]["functional"]
        bank_f, rate = await convert(pmt["amount_minor"], pmt["currency"], func["currency"], on)
        relieve = share(func["total_minor"], inv["total_minor"], inv["ap"]["paid_minor"], amt)
        diff = relieve - bank_f  # paying less (in our currency) than booked is a gain
        dims = {"supplier": inv["supplier_code"]}
        lines = [{"account": ACC["ap"], "debit_minor": relieve, "dims": dims},
                 {"account": ACC["bank"], "credit_minor": bank_f, "dims": dims}]
        if diff > 0:
            lines.append({"account": ACC["fx"], "credit_minor": diff, "memo": "Realised FX gain"})
        elif diff < 0:
            lines.append({"account": ACC["fx"], "debit_minor": -diff, "memo": "Realised FX loss"})
        je = await ledger.post(company_id=inv["company_id"], on=on, lines=lines,
                               memo=f"Payment to {inv['supplier_name']} for {inv['invoice_no']}",
                               source={"type": "ap_payment", "id": pmt["_id"], "number": pmt["number"]},
                               idempotency_key=f"ap_payment:{pmt['_id']}", by=by,
                               txn={"currency": pmt["currency"], "amount_minor": pmt["amount_minor"], "rate": rate})
    except Exception:
        await db.supplier_invoices.update_one({"_id": inv["_id"]}, {"$inc": {
            "ap.balance_minor": amt, "ap.paid_minor": -amt, "ap.scheduled_minor": amt}})
        await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {"status": "approved"}})
        raise
    await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {
        "status": "paid", "paid_date": je["date"], "entry_id": je["_id"], "bank_line_id": bank_line_id,
        "reconciled": bool(bank_line_id), "paid_by": by}})
    await db.supplier_invoices.update_one({"_id": inv["_id"]}, {"$inc": {"ap.functional.relieved_minor": relieve}})
    # status from the stored balances (not this payment's snapshot), so racing payments can't leave it wrong
    await db.supplier_invoices.update_one({"_id": inv["_id"]}, [{"$set": {"ap.status": {"$cond": [
        {"$lte": ["$ap.balance_minor", 0]}, "paid",
        {"$cond": [{"$gt": [{"$ifNull": ["$ap.scheduled_minor", 0]}, 0]}, "scheduled", "partially_paid"]}]}}}])
    await audit.log(by, "ap_payment.paid", "supplier_invoice", inv["_id"], after={"payment": pmt["number"],
                                                                                 "amount_minor": pmt["amount_minor"]},
                    company_id=inv["company_id"])
    return await db.ap_payments.find_one({"_id": pmt["_id"]})


# ---------- routes: receivables ----------

def _days_overdue(inv: dict, as_of: str) -> int:
    if not inv.get("due_date") or inv["status"] not in OPEN:
        return 0
    return max(0, (date.fromisoformat(as_of) - date.fromisoformat(inv["due_date"])).days)


def _view(inv: dict, as_of: str | None = None) -> dict:
    d = out(inv)
    d["days_overdue"] = _days_overdue(inv, as_of or today())
    d["overdue"] = d["days_overdue"] > 0
    return d


@router.get("/invoices")
async def list_invoices(user: dict = Depends(require("finance")), status: str | None = None,
                        company_id: str | None = None, customer: str | None = None, overdue: bool = False,
                        so_id: str | None = None, q: str | None = None, limit: int = Query(300, ge=1, le=1000)):
    f = scope_filter(user)
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if status == "open":
        f["status"] = {"$in": list(OPEN)}
    elif status:
        f["status"] = status
    else:
        f["status"] = {"$ne": "issuing"}
    if customer:
        f["customer_code"] = customer
    if so_id:
        f["so_id"] = so_id
    if overdue:  # one definition with the first screens (P21)
        from app.modules.finance.queries import overdue_filter
        f = overdue_filter(f, today())
    if q:
        f.update(search(q, "number", "customer_name", "so_number"))
    items = [_view(i) async for i in db.invoices.find(f).sort([("created_at", -1)]).limit(limit)]
    return {"items": items}


@router.get("/invoices/{iid}")
async def get_invoice(iid: str, user: dict = Depends(require("finance"))):
    inv = await get_scoped("invoices", iid, user, "Invoice")
    d = _view(inv)
    d["receipts"] = [out(r) async for r in db.receipts.find({"invoice_id": iid}).sort("date", 1)]
    d["entries"] = [out(j) async for j in db.journal_entries.find(
        {"$or": [{"source.id": iid}, {"source.id": {"$in": [r["id"] for r in d["receipts"]]}},
                 {"reversal_of": inv.get("entry_id") or "-"}]}).sort("created_at", 1)]
    return d


class InvLineIn(BaseModel):
    description: constr(strip_whitespace=True, min_length=2, max_length=200)
    category: str | None = None
    qty: int = Field(1, gt=0, le=100_000)
    unit_price_minor: int = Field(..., ge=0, le=10 ** 13)


class InvoiceIn(BaseModel):
    company_id: str
    customer_code: str
    currency: str
    lines: list[InvLineIn] = Field(..., min_length=1, max_length=100)
    so_id: str | None = None

    @field_validator("currency")
    @classmethod
    def _cur(cls, v):
        if v not in CURRENCIES:
            raise ValueError(f"currency must be one of {', '.join(CURRENCIES)}")
        return v


@router.get("/customers")
async def billable_customers(company_id: str, user: dict = Depends(require("finance"))):
    """Customers finance can bill (without needing access to the sales module)."""
    ensure_company(user, company_id)
    rows = db.customers.find({"company_id": company_id, "active": {"$ne": False}},
                             {"code": 1, "name": 1, "currency": 1, "payment_terms_days": 1}).sort("name", 1)
    return {"items": [out(c) async for c in rows]}


@router.post("/invoices")
async def create_invoice(body: InvoiceIn, user: dict = Depends(require("finance", "create"))):
    """A manual invoice (service work, one-off charges) outside a sales order's milestones."""
    ensure_company(user, body.company_id)
    cust = await db.customers.find_one({"code": body.customer_code, "company_id": body.company_id})
    if not cust:
        raise HTTPException(404, "Customer not found in that company")
    so = None
    if body.so_id:
        so = await db.sales_orders.find_one({"_id": body.so_id, "company_id": body.company_id})
        if not so:
            raise HTTPException(404, "Sales order not found in that company")
    lines = [{"sku": None, "description": ln.description, "category": ln.category if ln.category in REVENUE_BY_CATEGORY else None,
              "account": None if ln.category in REVENUE_BY_CATEGORY else ACC["service"], "qty": ln.qty,
              "unit_price_minor": ln.unit_price_minor, "amount_minor": ln.qty * ln.unit_price_minor} for ln in body.lines]
    if sum(ln["amount_minor"] for ln in lines) <= 0:
        raise HTTPException(400, "The invoice total must be more than zero")
    inv = await _new_invoice(company_id=body.company_id, customer_code=cust["code"], customer_name=cust["name"],
                             currency=body.currency, lines=lines, so=so, milestone=None, by=actor(user))
    await audit.log(user, "invoice.created", "invoice", inv["_id"], after={"total_minor": inv["total_minor"]},
                    company_id=body.company_id)
    return _view(inv)


class IssueIn(BaseModel):
    issue_date: date | None = None


@router.post("/invoices/{iid}/issue")
async def issue_invoice(iid: str, body: IssueIn | None = None, user: dict = Depends(require("finance", "edit"))):
    inv = await get_scoped("invoices", iid, user, "Invoice")
    on = (body.issue_date.isoformat() if body and body.issue_date else None)
    if on and on > today():
        raise HTTPException(400, "Issue date can't be in the future")
    return _view(await issue(inv, by=actor(user), on=on))


class ReasonIn(BaseModel):
    reason: constr(strip_whitespace=True, min_length=5, max_length=500)


@router.post("/invoices/{iid}/void")
async def void_invoice(iid: str, body: ReasonIn, user: dict = Depends(ledger.finance_manager)):
    """Void = credit note: a draft is cancelled; an issued invoice with no receipts is reversed in the ledger."""
    inv = await get_scoped("invoices", iid, user, "Invoice")
    if inv["status"] not in ("draft", "issued"):
        raise HTTPException(409, "Only a draft, or an issued invoice with nothing received, can be voided")
    if inv["paid_minor"]:
        raise HTTPException(409, "Money was received against this invoice; refund or reallocate it first")
    claimed = await db.invoices.update_one({"_id": iid, "status": inv["status"], "paid_minor": 0},
                                           {"$set": {"status": "voiding"}})
    if not claimed.modified_count:
        raise HTTPException(409, "The invoice changed; reload and try again")
    credit_note = None
    if inv.get("entry_id"):
        try:
            rev = await ledger.reverse(inv["entry_id"], reason=f"Credit note for {inv['number']}: {body.reason}",
                                       by=actor(user))
        except BaseException:  # e.g. no open period: the invoice stays as it was instead of stuck "voiding"
            await db.invoices.update_one({"_id": iid, "status": "voiding"}, {"$set": {"status": inv["status"]}})
            raise
        credit_note = {"number": await seq.next_number("CN", inv["company_id"]), "entry_id": rev["_id"]}
    await db.invoices.update_one({"_id": iid}, {"$set": {"status": "void", "balance_minor": 0, "credit_note": credit_note,
                                                         "void_reason": body.reason.strip(), "updated_at": now()}})
    if inv.get("so_id") and inv.get("milestone"):  # the milestone can be invoiced again
        await db.sales_orders.update_one({"_id": inv["so_id"], "billing.milestones.invoice_id": iid},
                                         {"$set": {"billing.milestones.$.status": "pending",
                                                   "billing.milestones.$.invoice_id": None}})
    await audit.log(user, "invoice.voided", "invoice", iid, reason=body.reason, company_id=inv["company_id"])
    return _view(await db.invoices.find_one({"_id": iid}))


class ReceiptIn(BaseModel):
    amount_minor: int = Field(..., gt=0, le=10 ** 15)
    date: dt.date | None = None
    method: str = Field("bank_transfer", pattern=r"^(bank_transfer|usd_wire|check|cash|card)$")
    reference: constr(strip_whitespace=True, min_length=2, max_length=80)


@router.post("/invoices/{iid}/receipts")
async def record_receipt(iid: str, body: ReceiptIn, user: dict = Depends(require("finance", "edit"))):
    inv = await get_scoped("invoices", iid, user, "Invoice")
    on = (body.date or local_today()).isoformat()
    if on > today():
        raise HTTPException(400, "Receipt date can't be in the future")
    if inv.get("issue_date") and on < inv["issue_date"]:
        raise HTTPException(400, "Receipt date is before the invoice was issued")
    return out(await apply_receipt(inv, amount_minor=body.amount_minor, on=on, by=actor(user), method=body.method,
                                   reference=body.reference.strip()))


class HoldIn(BaseModel):
    hold: bool
    reason: constr(strip_whitespace=True, min_length=3, max_length=300)


@router.post("/invoices/{iid}/hold")
async def hold_invoice(iid: str, body: HoldIn, user: dict = Depends(require("finance", "edit"))):
    """Pause (or resume) collection reminders, e.g. while a dispute is open."""
    inv = await get_scoped("invoices", iid, user, "Invoice")
    if inv["status"] not in OPEN:
        raise HTTPException(409, "Only an unpaid issued invoice has reminders to pause")
    await db.invoices.update_one({"_id": iid}, {"$set": {"hold": body.hold}, "$push": {"notes": {
        "at": now(), "by": actor(user), "kind": "hold" if body.hold else "resume", "text": body.reason.strip()}}})
    await audit.log(user, "invoice.hold" if body.hold else "invoice.resume", "invoice", iid, reason=body.reason,
                    company_id=inv["company_id"])
    return _view(await db.invoices.find_one({"_id": iid}))


class NoteIn(BaseModel):
    text: constr(strip_whitespace=True, min_length=2, max_length=1000)
    promise_date: date | None = None
    promise_amount_minor: int | None = Field(None, gt=0, le=10 ** 15)


@router.post("/invoices/{iid}/notes")
async def add_note(iid: str, body: NoteIn, user: dict = Depends(require("finance", "edit"))):
    """Collection follow-up note, optionally a promise to pay (reminders wait until the promised date)."""
    inv = await get_scoped("invoices", iid, user, "Invoice")
    if body.promise_date and body.promise_date.isoformat() < today():
        raise HTTPException(400, "A promised payment date can't be in the past")
    if body.promise_amount_minor and body.promise_amount_minor > inv["balance_minor"]:
        raise HTTPException(400, "The promised amount is more than the invoice still owes")
    note = {"at": now(), "by": actor(user), "kind": "promise" if body.promise_date else "note", "text": body.text.strip(),
            "promise_date": body.promise_date.isoformat() if body.promise_date else None,
            "promise_amount_minor": body.promise_amount_minor}
    upd = {"$push": {"notes": note}}
    if body.promise_date:
        upd["$set"] = {"promise_date": note["promise_date"]}
    await db.invoices.update_one({"_id": iid}, upd)
    await audit.log(user, "invoice.note", "invoice", iid, after={"kind": note["kind"]}, company_id=inv["company_id"])
    return _view(await db.invoices.find_one({"_id": iid}))


@router.get("/orders/{sid}/billing")
async def order_billing(sid: str, user: dict = Depends(require("finance"))):
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    so = await ensure_billing(so)
    invs = {i["_id"]: _view(i) async for i in db.invoices.find({"so_id": sid})}
    return {"so": {k: so.get(k) for k in ("number", "customer_name", "currency", "total_minor", "status", "company_id")},
            "plan": so["billing"]["plan"], "milestones": [{**m, "invoice": invs.get(m.get("invoice_id"))}
                                                          for m in so["billing"]["milestones"]],
            "invoices": list(invs.values())}


@router.post("/orders/{sid}/milestones/{key}/invoice")
async def invoice_now(sid: str, key: str, user: dict = Depends(require("finance", "create"))):
    """Raise a milestone invoice by hand (manual milestones, or billing ahead of the trigger)."""
    so = await get_scoped("sales_orders", sid, user, "Sales order")
    if so["status"] == "cancelled":
        raise HTTPException(409, "The order is cancelled")
    inv = await invoice_milestone(so, key, by=actor(user))
    if not inv:
        raise HTTPException(409, "That milestone is already being invoiced")
    return _view(inv)


# ---------- unapplied payments (LOG-07 wires that didn't match an invoice) ----------

@router.get("/unapplied")
async def unapplied(user: dict = Depends(require("finance"))):
    f = {**scope_filter(user), "finance_status": "unapplied"}
    return {"items": [out(p) async for p in db.payments.find(f).sort("received_date", -1).limit(200)]}


class ApplyIn(BaseModel):
    invoice_id: str


@router.post("/unapplied/{pid}/apply")
async def apply_unapplied(pid: str, body: ApplyIn, user: dict = Depends(require("finance", "edit"))):
    pay = await get_scoped("payments", pid, user, "Payment")
    inv = await get_scoped("invoices", body.invoice_id, user, "Invoice")
    if inv["currency"] != pay["currency"] or inv["company_id"] != pay["company_id"]:
        raise HTTPException(400, "The invoice must be in the same company and currency as the payment")
    # claim the payment first so two requests can't apply the same money twice
    claimed = await db.payments.update_one({"_id": pid, "finance_status": "unapplied"},
                                           {"$set": {"finance_status": "applying"}})
    if not claimed.modified_count:
        raise HTTPException(409, "This payment is already applied")
    try:
        rcp = await apply_receipt(inv, amount_minor=pay["amount_minor"],
                                  on=max(min(pay["received_date"], today()), inv["issue_date"]),
                                  by=actor(user), method=pay.get("method") or "wire", reference=pay.get("bank_reference"),
                                  payment_id=pay["_id"])
    except Exception:
        await db.payments.update_one({"_id": pid}, {"$set": {"finance_status": "unapplied"}})
        raise
    await db.payments.update_one({"_id": pid}, {"$set": {"finance_status": "applied", "receipt_id": rcp["_id"],
                                                         "applied_invoice": inv["number"]}})
    return out(rcp)


# ---------- routes: payables ----------

@router.get("/payables")
async def list_payables(user: dict = Depends(require("finance")), status: str | None = None,
                        company_id: str | None = None, q: str | None = None):
    f = {**scope_filter(user), "ap": {"$exists": True}}
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
    if status == "open":
        f["ap.status"] = {"$in": list(AP_UNPAID)}
    elif status:
        f["ap.status"] = status
    if q:
        f.update(search(q, "invoice_no", "supplier_name", "po_number"))
    t = today()
    items = []
    async for i in db.supplier_invoices.find(f).sort("ap.due_date", 1).limit(500):
        d = out(i)
        d["days_overdue"] = max(0, (date.fromisoformat(t) - date.fromisoformat(i["ap"]["due_date"])).days) \
            if i["ap"]["status"] != "paid" else 0
        items.append(d)
    pending = {p["supplier_invoice_id"]: out(p) async for p in db.ap_payments.find(
        {**scope_filter(user), "status": {"$in": ["pending_approval", "approved"]}})}
    for d in items:
        d["pending_payment"] = pending.get(d["id"])
    awaiting = await db.supplier_invoices.count_documents({**scope_filter(user), "ap": {"$exists": False},
                                                           "status": "discrepancy"})
    return {"items": items, "awaiting_match": awaiting}


@router.get("/payables/{iid}")
async def get_payable(iid: str, user: dict = Depends(require("finance"))):
    inv = await get_scoped("supplier_invoices", iid, user, "Supplier invoice")
    d = out(inv)
    d["payments"] = [out(p) async for p in db.ap_payments.find({"supplier_invoice_id": iid}).sort("created_at", 1)]
    return d


class PayIn(BaseModel):
    amount_minor: int = Field(..., gt=0, le=10 ** 15)
    pay_date: date | None = None
    bank_account_id: str | None = None
    note: str | None = Field(None, max_length=300)


async def schedule_payment(inv: dict, *, amount_minor: int, pay_date: str, bank_account_id: str | None, note: str | None,
                           user: dict, group: dict | None = None) -> dict:
    """Schedule a supplier payment against an open payable; it waits for the payment approval chain (AI-07)."""
    if not inv.get("ap") or inv["ap"]["status"] == "paid":
        raise HTTPException(409, "This invoice isn't an open payable")
    # reserve the amount against the unscheduled balance in one conditional update (no over-scheduling)
    reserved = await db.supplier_invoices.find_one_and_update(
        {"_id": inv["_id"], "ap.status": {"$ne": "paid"}, "$expr": {"$gte": [
            {"$subtract": ["$ap.balance_minor", {"$ifNull": ["$ap.scheduled_minor", 0]}]}, amount_minor]}},
        {"$inc": {"ap.scheduled_minor": amount_minor}})
    if not reserved:
        raise HTTPException(400, "Amount is more than the balance not already scheduled")
    pmt = {"_id": new_id("app"), "number": await seq.next_number("PAY", inv["company_id"]), "company_id": inv["company_id"],
           "supplier_invoice_id": inv["_id"], "invoice_no": inv["invoice_no"], "supplier_code": inv["supplier_code"],
           "supplier_name": inv["supplier_name"], "currency": inv["currency"], "amount_minor": amount_minor,
           "pay_date": pay_date, "bank_account_id": bank_account_id,
           "note": note, "status": "pending_approval", "requested_by": actor(user), "created_at": now()}
    await db.ap_payments.insert_one(pmt)
    apr = await approvals.request(doc_type="payment", doc_id=pmt["_id"],
                                  title=f"Pay {inv['supplier_name']} {inv['invoice_no']}", requester=user,
                                  amount_minor=amount_minor, currency=inv["currency"], company_id=inv["company_id"],
                                  reason=note, link=f"/finance/purchase-invoices/{inv['_id']}")
    await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {"approval_id": apr["_id"],
                                                                   **({"status": "approved"} if apr["status"] == "approved" else {})}})
    await db.supplier_invoices.update_one({"_id": inv["_id"], "ap.status": "open"}, {"$set": {"ap.status": "scheduled"}})
    if group:
        await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": group})
    return await db.ap_payments.find_one({"_id": pmt["_id"]})


@router.post("/payables/{iid}/payments")
async def request_payment(iid: str, body: PayIn, user: dict = Depends(require("finance", "create"))):
    """Schedule a supplier payment. Payments always need a person's approval (AI-07), by the payment chain."""
    inv = await get_scoped("supplier_invoices", iid, user, "Supplier invoice")
    pmt = await schedule_payment(inv, amount_minor=body.amount_minor, pay_date=(body.pay_date or local_today()).isoformat(),
                                 bank_account_id=body.bank_account_id, note=body.note, user=user)
    return out(pmt)


@approvals.on_decided("payment")
async def _on_payment(apr: dict):
    pmt = await db.ap_payments.find_one({"_id": apr["doc_id"]})
    if not pmt or pmt["status"] != "pending_approval":
        return
    if apr["status"] == "approved":
        await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {"status": "approved", "approved_at": now()}})
    else:
        await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {"status": "rejected"}})
        await _release_hold(pmt)


async def _release_hold(pmt: dict):
    """A payment that will not be made gives back the amount it held on its invoice."""
    if not pmt.get("supplier_invoice_id"):  # a direct payment (P12) holds nothing on an invoice
        return
    await db.supplier_invoices.update_one({"_id": pmt["supplier_invoice_id"]},
                                          {"$inc": {"ap.scheduled_minor": -pmt["amount_minor"]}})
    inv = await db.supplier_invoices.find_one({"_id": pmt["supplier_invoice_id"]})
    if inv and inv["ap"]["status"] == "scheduled" and not await db.ap_payments.find_one(
            {"supplier_invoice_id": inv["_id"], "status": {"$in": ["pending_approval", "approved"]}}):
        await db.supplier_invoices.update_one({"_id": inv["_id"]}, {"$set": {
            "ap.status": "partially_paid" if inv["ap"]["paid_minor"] else "open"}})


class CancelPaymentIn(BaseModel):
    reason: constr(strip_whitespace=True, min_length=3, max_length=300)


@router.post("/ap-payments/{pid}/cancel")
async def cancel_ap_payment(pid: str, body: CancelPaymentIn, user: dict = Depends(require("finance", "create"))):
    """P28 (FLOW4-9): a supplier payment scheduled in error (waiting for approval, or approved but not paid) is cancelled:
    the amount it held on the invoice is given back and its approval leaves the queue."""
    pmt = await get_scoped("ap_payments", pid, user, "Payment")
    res = await db.ap_payments.update_one({"_id": pid, "status": {"$in": ["pending_approval", "approved"]}}, {"$set": {
        "status": "cancelled", "cancelled_at": now(), "cancel_reason": body.reason, "cancelled_by": actor(user)}})
    if not res.modified_count:
        raise HTTPException(409, f"Only a payment not yet paid can be cancelled (this one is {pmt['status'].replace('_', ' ')})")
    await approvals.withdraw(pid, user, "payment cancelled")
    await _release_hold(pmt)
    await audit.log(user, "ap_payment.cancelled", "ap_payment", pid, before={"status": pmt["status"]}, reason=body.reason,
                    company_id=pmt["company_id"])
    return out(await db.ap_payments.find_one({"_id": pid}))


class PaidIn(BaseModel):
    paid_date: date | None = None


@router.post("/ap-payments/{pid}/paid")
async def mark_paid(pid: str, body: PaidIn | None = None, user: dict = Depends(require("finance", "edit"))):
    pmt = await get_scoped("ap_payments", pid, user, "Payment")
    on = (body.paid_date.isoformat() if body and body.paid_date else today())
    if on > today():
        raise HTTPException(400, "Paid date can't be in the future")
    return out(await settle_ap_payment(pmt, on=on, by=actor(user)))


@router.get("/ap-payments")
async def list_ap_payments(user: dict = Depends(require("finance")), status: str | None = None):
    f = {**scope_filter(user), **({"status": status} if status else {})}
    return {"items": [out(p) async for p in db.ap_payments.find(f).sort("created_at", -1).limit(300)]}


# ---------- aging ----------

BUCKETS = [("current", None, 0), ("1_30", 1, 30), ("31_60", 31, 60), ("61_90", 61, 90), ("over_90", 91, None)]


def bucket(days: int) -> str:
    for key, lo, hi in BUCKETS:
        if (lo is None and days <= 0) or (lo is not None and days >= lo and (hi is None or days <= hi)):
            return key
    return "current"


@router.get("/aging")
async def aging(kind: str = Query("ar", pattern="^(ar|ap)$"), company_id: str | None = None,
                user: dict = Depends(require("finance"))):
    """Receivables or payables by age, per counterparty: in the company's own currency when one company is asked
    for (the currency of its books), otherwise in PHP. Keys stay `*_php_minor` for older callers; `currency` says
    which it is.

    FIN-9: each document counts at what the books carry for it (its balance at the rate it was booked at, the same
    figure as Accounts receivable / payable), not at today's rate. The books keep no unrealized FX revaluation, so a
    today's-rate total drifted from the ledger by the rate move on open foreign-currency documents. Only a different
    currency of books (several companies in PHP) is converted at today's BSP rate."""
    from app.core import fx
    from app.modules.common import company_currency
    t = today()
    f = scope_filter(user)
    target = "PHP"
    if company_id:
        ensure_company(user, company_id)
        f["company_id"] = company_id
        target = await company_currency(company_id)
    rates: dict[str, float | None] = {target: 1.0}

    async def conv(minor: int, currency: str) -> int:
        if currency not in rates:
            try:
                rates[currency] = (await fx.convert(10 ** 8, currency, target, local_today()))["amount_minor"] / 10 ** 8
            except (LookupError, KeyError, ValueError):
                rates[currency] = None
        return int(round(minor * rates[currency])) if rates[currency] is not None else 0

    rows: dict[str, dict] = {}
    totals = {k: 0 for k, *_ in BUCKETS}
    if kind == "ar":
        cur = db.invoices.find({**f, "status": {"$in": list(OPEN)}})
    else:
        cur = db.supplier_invoices.find({**f, "ap.status": {"$in": list(AP_UNPAID)}})
    async for d in cur:
        if kind == "ar":
            key, name, bal, due = d["customer_code"], d["customer_name"], d["balance_minor"], d["due_date"]
        else:
            key, name, bal, due = d["supplier_code"], d["supplier_name"], d["ap"]["balance_minor"], d["ap"]["due_date"]
        days = (date.fromisoformat(t) - date.fromisoformat(due)).days
        b = bucket(days)
        func = (d.get("functional") if kind == "ar" else (d.get("ap") or {}).get("functional")) or {}
        if func.get("currency") and func["currency"] != d["currency"]:
            booked = int((Decimal(bal) * Decimal(str(func.get("rate") or 1))).quantize(Decimal(1)))
            p = await conv(booked, func["currency"])
        else:
            p = await conv(bal, d["currency"])
        r = rows.setdefault(key, {"code": key, "name": name, "company_id": d["company_id"], "documents": 0,
                                  "total_php_minor": 0, **{k: 0 for k, *_ in BUCKETS}})
        r[b] += p
        r["total_php_minor"] += p
        r["documents"] += 1
        totals[b] += p
    items = sorted(rows.values(), key=lambda r: -r["total_php_minor"])
    return {"kind": kind, "as_of": t, "buckets": [k for k, *_ in BUCKETS], "items": items, "basis": "booked",
            "currency": target,
            "totals": {**totals, "total_php_minor": sum(totals.values())}}
