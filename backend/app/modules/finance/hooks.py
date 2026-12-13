"""Entry points other modules call when a business event should reach the books (FIN-05: validated
transactions posted automatically). A failure here never blocks the source document: it is recorded and
the nightly `finance_sync` job (idempotent) picks the document up again."""

import logging
from datetime import date, timedelta

from app.core import fx
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.modules.finance import invoices as inv_mod
from app.modules.finance import ledger
from app.modules.finance.common import ACC, EXPENSE_CATEGORIES

log = logging.getLogger(__name__)
SYSTEM = {"id": "system", "name": "System"}


async def _safe(kind: str, ref: str, coro):
    try:
        return await coro
    except Exception as e:  # recorded and retried by finance_sync
        detail = getattr(e, "detail", None) or str(e)
        log.warning("finance hook %s %s failed: %s", kind, ref, detail)
        await db.finance_hook_failures.insert_one({"_id": new_id("fhf"), "kind": kind, "ref": ref, "error": str(detail),
                                                   "at": now(), "resolved": False})
        return None


async def so_created(so: dict, by: dict | None = None):
    """PO accepted: set the billing plan and raise any 'on PO acceptance' milestone invoice (FIN-01)."""
    await _safe("so_created", so["_id"], inv_mod.run_trigger(so, "po_accepted", by=by or SYSTEM, on=so.get("po_date")))


async def so_delivered(so_id: str, by: dict | None = None, on: str | None = None):
    so = await db.sales_orders.find_one({"_id": so_id})
    if not so:
        return
    on = on or so.get("delivered_date") or local_today().isoformat()
    await _safe("so_delivered", so_id, inv_mod.run_trigger(so, "delivered", by=by or SYSTEM, on=on))


async def record_customer_payment(pay_id: str, so: dict, *, invoice_no: str, method: str, currency: str,
                                  amount_minor: int, bank_reference: str, received_date: str, proof: dict,
                                  by: dict) -> dict:
    """A customer payment logged against a sales order (LOG-07): stored with its PHP equivalent, then applied to the
    order's invoice. Logistics records payments only through this."""
    try:
        conv = await fx.convert(amount_minor, currency, "PHP", date.fromisoformat(received_date))
    except LookupError:
        conv = {"amount_minor": None, "rate": None, "rate_date": None}
    pay = {"_id": pay_id, "so_id": so["_id"], "so_number": so["number"], "company_id": so["company_id"],
           "customer_code": so["customer_code"], "customer_name": so["customer_name"], "invoice_no": invoice_no,
           "method": method, "currency": currency, "amount_minor": amount_minor, "bank_reference": bank_reference,
           "received_date": received_date, "php_equivalent_minor": conv["amount_minor"], "fx_rate": conv["rate"],
           "fx_rate_date": conv["rate_date"], "proof": proof, "recorded_by": by, "created_at": now()}
    await db.payments.insert_one(pay)
    await payment_recorded(pay_id, by)
    return pay


async def payment_recorded(pay_id: str, by: dict | None = None):
    pay = await db.payments.find_one({"_id": pay_id})
    if pay:
        await _safe("payment", pay_id, inv_mod.apply_payment_record(pay, by))


async def goods_received(gr_id: str):
    gr = await db.goods_receipts.find_one({"_id": gr_id})
    po = gr and await db.purchase_orders.find_one({"_id": gr["po_id"]})
    if gr and po:
        await _safe("goods_receipt", gr_id, inv_mod.post_goods_receipt(gr, po))


async def supplier_invoice_changed(inv_id: str):
    inv = await db.supplier_invoices.find_one({"_id": inv_id})
    if inv:
        await _safe("supplier_invoice", inv_id, inv_mod.open_payable(inv))


# ---------- P5 expenses, payroll and commissions ----------
# Status values the P5 modules use; a document in one of these states must have its journal.
CLAIM_POSTABLE = ("approved", "in_payroll", "reimbursed")
ADVANCE_RELEASED = ("released", "liquidating", "liquidated", "overdue", "closed")
COMMISSION_POSTABLE = ("approved", "in_payroll", "paid")
PAYROLL_POSTABLE = ("approved", "paid")


def _who(doc: dict) -> dict:
    emp = doc.get("employee") or {}
    return {"department": doc.get("department"), "employee": emp.get("id")}


async def _post_expense(claim: dict, by: dict | None):
    """EXP-06: Dr the category's expense account; Cr reimbursements payable (paid through payroll), the employee's
    advance when the claim liquidates one, or the petty cash fund when it was paid in cash from the fund."""
    cat = EXPENSE_CATEGORIES.get(claim.get("category")) or EXPENSE_CATEGORIES["other"]
    credit = {"advance": ACC["advances"], "petty_cash": ACC["petty_cash"]}.get(claim.get("settle_via"), ACC["reimb_payable"])
    amt = int(claim["amount_minor"])
    return await ledger.post(
        company_id=claim["company_id"], on=claim.get("approved_on") or local_today().isoformat(),
        memo=f"Expense {claim.get('number', claim['_id'])}: {cat['label']}", by=by,
        source={"type": "expense_claim", "id": claim["_id"], "number": claim.get("number")},
        idempotency_key=f"exp:{claim['_id']}",
        lines=[{"account": cat["account"], "debit_minor": amt, "dims": _who(claim)},
               {"account": credit, "credit_minor": amt, "dims": _who(claim)}])


async def expense_approved(claim_id: str, by: dict | None = None):
    claim = await db.expense_claims.find_one({"_id": claim_id})
    if claim and int(claim.get("amount_minor") or 0) > 0:
        return await _safe("expense", claim_id, _post_expense(claim, by))


async def _post_advance(adv: dict, by: dict | None):
    src = ACC["petty_cash"] if adv.get("source") == "petty_cash" else ACC["bank"]
    amt = int(adv["amount_minor"])
    return await ledger.post(
        company_id=adv["company_id"], on=adv.get("released_on") or local_today().isoformat(),
        memo=f"Cash advance {adv.get('number', adv['_id'])} released", by=by,
        source={"type": "cash_advance", "id": adv["_id"], "number": adv.get("number")},
        idempotency_key=f"adv:{adv['_id']}",
        lines=[{"account": ACC["advances"], "debit_minor": amt, "dims": _who(adv)},
               {"account": src, "credit_minor": amt, "dims": _who(adv)}])


async def advance_released(adv_id: str, by: dict | None = None):
    """EXP-03: Dr employee advances, Cr bank (or the petty cash fund it was paid from)."""
    adv = await db.cash_advances.find_one({"_id": adv_id})
    if adv:
        return await _safe("advance", adv_id, _post_advance(adv, by))


async def advance_cash_returned(adv_id: str, amount_minor: int, *, ref: str, on: str | None = None,
                                by: dict | None = None):
    """Unspent advance handed back: Dr bank/petty cash, Cr employee advances."""
    adv = await db.cash_advances.find_one({"_id": adv_id})
    if not adv or amount_minor <= 0:
        return None
    dest = ACC["petty_cash"] if adv.get("source") == "petty_cash" else ACC["bank"]
    return await _safe("advance_return", adv_id, ledger.post(
        company_id=adv["company_id"], on=on or local_today().isoformat(), by=by,
        memo=f"Cash advance {adv.get('number', adv_id)}: unspent cash returned",
        source={"type": "cash_advance", "id": adv_id, "number": adv.get("number")},
        idempotency_key=f"advret:{adv_id}:{ref}",
        lines=[{"account": dest, "debit_minor": int(amount_minor), "dims": _who(adv)},
               {"account": ACC["advances"], "credit_minor": int(amount_minor), "dims": _who(adv)}]))


async def petty_cash_replenished(fund: dict, amount_minor: int, *, ref: str, on: str | None = None,
                                 by: dict | None = None):
    """Petty cash fund topped up from the bank: Dr petty cash fund, Cr bank."""
    if amount_minor <= 0:
        return None
    return await _safe("petty_cash", fund["_id"], ledger.post(
        company_id=fund["company_id"], on=on or local_today().isoformat(), by=by,
        memo=f"Petty cash fund {fund.get('name', fund['_id'])} replenished",
        source={"type": "petty_cash_fund", "id": fund["_id"]}, idempotency_key=f"pcf:{fund['_id']}:{ref}",
        lines=[{"account": ACC["petty_cash"], "debit_minor": int(amount_minor), "dims": {"department": fund.get("department")}},
               {"account": ACC["bank"], "credit_minor": int(amount_minor)}]))


async def _post_commission(run: dict, by: dict | None):
    lines = []
    for ln in run.get("lines") or []:
        amt = int(ln.get("amount_minor") or 0)
        if amt > 0:
            dims = {"department": ln.get("department"), "employee": (ln.get("employee") or {}).get("id")}
            lines += [{"account": ACC["commissions"], "debit_minor": amt, "dims": dims},
                      {"account": ACC["comm_payable"], "credit_minor": amt, "dims": dims}]
    if not lines:
        return None
    return await ledger.post(
        company_id=run["company_id"], on=run.get("approved_on") or local_today().isoformat(), by=by,
        memo=f"Commissions {run.get('period')} ({run.get('number', run['_id'])})",
        source={"type": "commission_run", "id": run["_id"], "number": run.get("number")},
        idempotency_key=f"comm:{run['_id']}", lines=lines)


async def commission_approved(run_id: str, by: dict | None = None):
    """KPI-04: accrue approved commissions: Dr sales commissions, Cr commissions payable (paid through payroll)."""
    run = await db.commission_runs.find_one({"_id": run_id})
    if run:
        return await _safe("commission", run_id, _post_commission(run, by))


def payroll_lines(run: dict) -> list[dict]:
    """HR-04 payroll journal from a run's totals (company currency, minor units):
    Dr salaries (gross, by department), Dr benefits (employer contributions), Dr commissions payable, Dr reimbursements
    payable; Cr statutory payable (employee + employer), Cr withholding tax, Cr accrued (other deductions),
    Cr employee advances (unliquidated advances deducted), Cr salaries payable (net pay)."""
    t = run["totals"]
    lines = []
    for dept, v in (run.get("by_department") or {}).items():
        lines.append({"account": ACC["salaries"], "debit_minor": int(v.get("gross_minor") or 0), "dims": {"department": dept}})
        lines.append({"account": ACC["benefits"], "debit_minor": int(v.get("employer_minor") or 0),
                      "dims": {"department": dept}})
    lines += [
        {"account": ACC["comm_payable"], "debit_minor": int(t.get("commission_minor") or 0)},
        {"account": ACC["reimb_payable"], "debit_minor": int(t.get("reimbursement_minor") or 0)},
        {"account": ACC["statutory"], "credit_minor": int(t.get("employee_contrib_minor") or 0) + int(t.get("employer_contrib_minor") or 0)},
        {"account": ACC["wht"], "credit_minor": int(t.get("withholding_minor") or 0)},
        {"account": ACC["accrued"], "credit_minor": int(t.get("other_deductions_minor") or 0)},
        {"account": ACC["advances"], "credit_minor": int(t.get("advance_deductions_minor") or 0)},
        {"account": ACC["salaries_payable"], "credit_minor": int(t.get("net_minor") or 0)},
    ]
    return lines


async def _post_payroll(run: dict, by: dict | None):
    # accrue on the pay date, or today when the run is approved early, so pay never precedes its accrual
    on = min(run.get("pay_date") or local_today().isoformat(), local_today().isoformat())
    return await ledger.post(
        company_id=run["company_id"], on=on, by=by,
        memo=f"Payroll {run.get('period')} ({run.get('number', run['_id'])})",
        source={"type": "payroll_run", "id": run["_id"], "number": run.get("number")},
        idempotency_key=f"pay:{run['_id']}", lines=payroll_lines(run))


async def payroll_approved(run_id: str, by: dict | None = None):
    run = await db.payroll_runs.find_one({"_id": run_id})
    if run:
        return await _safe("payroll", run_id, _post_payroll(run, by))


async def _post_payroll_paid(run: dict, by: dict | None, on: str | None):
    net = int(run["totals"].get("net_minor") or 0)
    return await ledger.post(
        company_id=run["company_id"], on=on or run.get("paid_on") or local_today().isoformat(), by=by,
        memo=f"Payroll {run.get('period')} paid", source={"type": "payroll_run", "id": run["_id"], "number": run.get("number")},
        idempotency_key=f"paypaid:{run['_id']}",
        lines=[{"account": ACC["salaries_payable"], "debit_minor": net}, {"account": ACC["bank"], "credit_minor": net}])


async def payroll_paid(run_id: str, by: dict | None = None, on: str | None = None):
    run = await db.payroll_runs.find_one({"_id": run_id})
    if run and int(run["totals"].get("net_minor") or 0) > 0:
        return await _safe("payroll_paid", run_id, _post_payroll_paid(run, by, on))


async def _missing(key: str) -> bool:
    return not await db.journal_entries.find_one({"idempotency_key": key}, {"_id": 1})


async def sync_p5() -> dict:
    n = {"expenses": 0, "advances": 0, "commissions": 0, "payroll": 0, "payroll_paid": 0}
    async for c in db.expense_claims.find({"status": {"$in": list(CLAIM_POSTABLE)}}, {"_id": 1}):
        if await _missing(f"exp:{c['_id']}"):
            await expense_approved(c["_id"])
            n["expenses"] += 1
    async for a in db.cash_advances.find({"status": {"$in": list(ADVANCE_RELEASED)}}, {"_id": 1}):
        if await _missing(f"adv:{a['_id']}"):
            await advance_released(a["_id"])
            n["advances"] += 1
    async for r in db.commission_runs.find({"status": {"$in": list(COMMISSION_POSTABLE)}}, {"_id": 1}):
        if await _missing(f"comm:{r['_id']}"):
            await commission_approved(r["_id"])
            n["commissions"] += 1
    async for r in db.payroll_runs.find({"status": {"$in": list(PAYROLL_POSTABLE)}}, {"_id": 1, "status": 1}):
        if await _missing(f"pay:{r['_id']}"):
            await payroll_approved(r["_id"])
            n["payroll"] += 1
        if r["status"] == "paid" and await _missing(f"paypaid:{r['_id']}"):
            await payroll_paid(r["_id"])
            n["payroll_paid"] += 1
    return n


async def sync(full: bool = False) -> dict:
    """Catch up anything a hook missed. Every step is idempotent (keys on the source document)."""
    n = {"billing": 0, "delivered": 0, "payments": 0, "receipts_grni": 0, "payables": 0}
    started = now()
    live = {} if full else {"history": {"$ne": True}}
    async for so in db.sales_orders.find({**live, "status": {"$ne": "cancelled"}, "billing": {"$exists": False}}):
        await so_created(so)
        n["billing"] += 1
    async for so in db.sales_orders.find({**live, "status": {"$in": ["delivered", "closed"]},
                                          "billing.milestones": {"$elemMatch": {"trigger": "delivered",
                                                                                "status": "pending"}}}):
        await so_delivered(so["_id"])
        n["delivered"] += 1
    async for gr in db.goods_receipts.find({}, {"_id": 1}):
        if not await db.journal_entries.find_one({"idempotency_key": f"grni:{gr['_id']}"}, {"_id": 1}):
            await goods_received(gr["_id"])
            n["receipts_grni"] += 1
    async for si in db.supplier_invoices.find({"ap": {"$exists": False}, "status": {"$in": list(inv_mod.AP_READY)}},
                                              {"_id": 1}):
        await supplier_invoice_changed(si["_id"])
        n["payables"] += 1
    stale = now() - timedelta(minutes=10)  # an apply that died mid-way (process restart) is retried
    async for p in db.payments.find({"$or": [{"finance_status": {"$exists": False}},
                                             {"finance_status": "applying", "applying_at": {"$lt": stale}}]}, {"_id": 1}):
        await payment_recorded(p["_id"])
        n["payments"] += 1
    n.update(await sync_p5())
    # older failures count as fixed only when their source didn't fail again during this catch-up
    again = [{"kind": f["kind"], "ref": f["ref"]} async for f in db.finance_hook_failures.find(
        {"at": {"$gte": started}}, {"kind": 1, "ref": 1})]
    await db.finance_hook_failures.update_many(
        {"resolved": False, "at": {"$lt": started}, **({"$nor": again} if again else {})},
        {"$set": {"resolved": True, "resolved_at": now()}})
    return n


async def service_parts_used(rpt: dict, issued: list[dict], by: dict | None = None) -> dict:
    """P28 (FLOW4-2): parts an engineer used on a service report. `issued` = [{sku, qty}] that really left stock. Posts the
    cost of those parts (Dr COGS / Cr Inventory at item cost, once per report) and, unless a service contract covers the
    machine, puts the priced parts on a draft invoice for Treasury. Never raises; returns what it did."""
    from app.modules.sales.pricing import list_price
    from app.modules.service.common import active_contract
    res: dict = {"cost_posted": False, "invoice_id": None, "covered": False, "unpriced": []}
    if not issued:
        return res

    async def cost():
        func_cur = (await inv_mod.company(rpt["company_id"]))["currency"]
        lines, total = [], 0
        for p in issued:
            item = await db.inventory_items.find_one({"sku": p["sku"], "unit_cost": {"$gt": 0}}, {"unit_cost": 1, "currency": 1})
            if not item:
                continue
            f = (await fx.convert(item["unit_cost"] * p["qty"], item.get("currency") or "USD", func_cur,
                                  local_today()))["amount_minor"]
            if f:
                lines.append({"account": ACC["cogs"], "debit_minor": f, "dims": {"customer": rpt["customer_code"]}})
                total += f
        if not total:
            return False
        lines.append({"account": ACC["inventory"], "credit_minor": total, "dims": {"customer": rpt["customer_code"]}})
        await ledger.post(company_id=rpt["company_id"], on=local_today().isoformat(), lines=lines,
                          memo=f"Parts used on service report {rpt['number']}",
                          source={"type": "service_report", "id": rpt["_id"], "number": rpt["number"]},
                          idempotency_key=f"svcparts:{rpt['_id']}")
        return True

    res["cost_posted"] = bool(await _safe("service_parts_cost", rpt["_id"], cost()))

    async def bill():
        contract = await active_contract(rpt["customer_code"], rpt.get("serial_no"))
        if contract:
            res["covered"] = True
            return None
        cust = await db.customers.find_one({"code": rpt["customer_code"], "company_id": rpt["company_id"]}) or {}
        cur = cust.get("currency") or (await inv_mod.company(rpt["company_id"]))["currency"]
        lines = []
        for p in issued:
            lp = await list_price(p["sku"], cur, rpt["company_id"])
            if not lp or not lp["minor"]:
                res["unpriced"].append(p["sku"])
                continue
            desc = next((x.get("description") for x in rpt["parts_used"] if x["sku"] == p["sku"]), None) or p["sku"]
            lines.append({"sku": p["sku"], "description": f"{desc} (service report {rpt['number']})", "category": None,
                          "account": ACC["service"], "qty": p["qty"], "unit_price_minor": lp["minor"],
                          "amount_minor": p["qty"] * lp["minor"]})
        if not lines:
            return None
        inv = await inv_mod._new_invoice(company_id=rpt["company_id"], customer_code=rpt["customer_code"],
                                         customer_name=rpt["customer_name"], currency=cur, lines=lines, so=None,
                                         milestone={"key": "service_parts", "label": f"Parts used, service report {rpt['number']}",
                                                 "report_id": rpt["_id"]}, by=by or SYSTEM)
        return inv["_id"]

    res["invoice_id"] = await _safe("service_parts_invoice", rpt["_id"], bill())
    return res
