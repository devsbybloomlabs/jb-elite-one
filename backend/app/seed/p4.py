"""P4 finance seed (runs when `journal_entries` is empty). Synthetic and deterministic:
chart of accounts per company, opening balances, invoices from history orders (milestones issued on their
trigger dates, most paid), supplier invoices and payments for history POs, monthly operating costs by
department (one spike so the spending-pattern view has something to find), an intercompany management fee
PH -> SG, budgets for this year, bank accounts and a bank statement with lines to match."""

import random
from datetime import date, timedelta

from app.core.dates import local_today
from app.core.ids import new_id, now
from app.modules.finance import hooks, ledger
from app.modules.finance import invoices as inv_mod
from app.modules.finance.bank import ingest
from app.modules.finance.common import ACC, DEFAULT_TAX

SYSTEM = {"id": "system", "name": "System"}
PHP_PER = {"PHP": 1.0, "THB": 1.62, "SGD": 43.6, "USD": 58.5}  # rough, only to size local amounts
# monthly operating costs in PHP: account, department, amount, seasonal swing
OPEX = [("6100", "Sales", 900_000, 0.0), ("6100", "Service", 650_000, 0.0), ("6100", "Purchasing", 280_000, 0.0),
        ("6100", "Logistics", 320_000, 0.0), ("6100", "Finance", 300_000, 0.0), ("6200", "Finance", 420_000, 0.05),
        ("6300", "Sales", 180_000, 0.25), ("6400", "Logistics", 240_000, 0.2), ("6500", "Sales", 120_000, 0.4),
        ("6600", "Finance", 8_000, 0.1)]
OPEX_SCALE = 0.3  # keeps the synthetic group near break-even against seeded sales
SIZE = {"JBE-PH": 1.0, "JBE-TH": 0.45, "JBE-SG": 0.35, "JBE-US": 0.12}
BANKS = [("JBE-PH", "BDO Peso current", "BDO Unibank", "PHP", "4417", None),
         ("JBE-PH", "BDO Dollar savings", "BDO Unibank", "USD", "8820", None),
         ("JBE-TH", "Bangkok Bank current", "Bangkok Bank", "THB", "3091", None),
         ("JBE-SG", "DBS business", "DBS Bank", "SGD", "5560", None),
         ("JBE-US", "Chase operating", "JPMorgan Chase", "USD", "7714", "mock")]


def _local(php: float, cur: str) -> int:
    return int(round(php / PHP_PER[cur] * 100, -2))  # minor units, rounded to whole currency units


def _month_starts(n: int) -> list[date]:
    t = local_today()
    out, y, m = [], t.year, t.month
    for _ in range(n):
        out.append(date(y, m, 1))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return list(reversed(out))


async def seed_p4(db):
    if await db.journal_entries.find_one({}, {"_id": 1}):
        return
    rng = random.Random(404)
    companies = [c async for c in db.companies.find().sort("_id", 1)]
    months = _month_starts(12)
    opening = months[0].isoformat()
    for c in companies:
        await ledger.ensure_coa(c["_id"])
        await db.companies.update_one({"_id": c["_id"], "tax_rate_pct": {"$exists": False}}, {"$set": {
            "tax_rate_pct": DEFAULT_TAX.get(c["country"], 0.0),
            "tax_name": {"SG": "GST", "US": "Sales tax"}.get(c["country"], "VAT"),
            "fiscal_year_start_month": 1, "finance_placeholder": True}})
        s, cur = SIZE.get(c["_id"], 0.2), c["currency"]
        bank, inv, eq = _local(60_000_000 * s, cur), _local(30_000_000 * s, cur), _local(12_000_000 * s, cur)
        loan, cap = _local(15_000_000 * s, cur), _local(50_000_000 * s, cur)
        await ledger.post(company_id=c["_id"], on=opening, memo="Opening balances (synthetic, replaced by migration INT-06)",
                          lines=[{"account": ACC["bank"], "debit_minor": bank}, {"account": ACC["inventory"], "debit_minor": inv},
                                 {"account": "1500", "debit_minor": eq}, {"account": "2500", "credit_minor": loan},
                                 {"account": "3000", "credit_minor": cap},
                                 {"account": ACC["retained"], "credit_minor": bank + inv + eq - loan - cap}],
                          source={"type": "opening", "id": c["_id"], "number": None}, idempotency_key=f"opening:{c['_id']}")

    # bank accounts
    t = now()
    await db.bank_accounts.insert_many([
        {"_id": new_id("bank"), "company_id": co, "name": n, "bank": b, "currency": cur, "account_last4": l4, "api": api,
         "gl_account": ACC["bank"], "active": True, "statement_balance_minor": None, "placeholder": True, "created_at": t}
        for co, n, b, cur, l4, api in BANKS])

    # monthly operating costs (an import from the current accounting tool, INT-06 parallel run)
    today = local_today()
    for c in companies:
        s, cur = SIZE.get(c["_id"], 0.2), c["currency"]
        for i, m in enumerate(months):
            on = min(date(m.year, m.month, 25), today).isoformat()
            lines, total = [], 0
            for acct, dept, base, swing in OPEX:
                factor = 1 + swing * (0.5 - rng.random())
                if acct == "6300" and m == months[-1]:
                    factor = 1.7  # this month's travel spike for the analyst and the pattern view
                if acct == "6500" and m.month in (3, 9):
                    factor += 0.6  # trade show months
                amt = _local(base * s * factor * OPEX_SCALE, cur)
                if amt:
                    lines.append({"account": acct, "debit_minor": amt, "dims": {"department": dept}})
                    total += amt
            lines.append({"account": ACC["bank"], "credit_minor": total})
            await ledger.post(company_id=c["_id"], on=on, lines=lines, memo=f"Operating costs {m:%b %Y} (imported)",
                              source={"type": "import", "id": f"opex:{c['_id']}:{m:%Y-%m}", "number": f"OPEX-{m:%Y%m}"},
                              idempotency_key=f"opex:{c['_id']}:{m:%Y-%m}")

    # intercompany management fee PH -> SG, last 6 months
    sg = next((c for c in companies if c["_id"] == "JBE-SG"), None)
    if sg:
        from app.modules.finance.common import convert
        for m in months[-6:]:
            on = min(date(m.year, m.month, 28), today).isoformat()
            fee = 45_000_000  # PHP 450,000
            await ledger.post(company_id="JBE-PH", on=on, memo=f"Management fee to JBE-SG {m:%b %Y}",
                              lines=[{"account": ACC["ic_ar"], "debit_minor": fee, "dims": {"customer": "JBE-SG"}},
                                     {"account": ACC["ic_rev"], "credit_minor": fee}],
                              source={"type": "intercompany", "id": f"ic:{m:%Y-%m}", "number": f"IC-{m:%Y%m}"},
                              idempotency_key=f"ic:PH:{m:%Y-%m}")
            sgd, _ = await convert(fee, "PHP", "SGD", on)
            await ledger.post(company_id="JBE-SG", on=on, memo=f"Management fee from JBE-PH {m:%b %Y}",
                              lines=[{"account": ACC["ic_exp"], "debit_minor": sgd, "dims": {"department": "Finance"}},
                                     {"account": ACC["ic_ap"], "credit_minor": sgd, "dims": {"supplier": "JBE-PH"}}],
                              source={"type": "intercompany", "id": f"ic:{m:%Y-%m}", "number": f"IC-{m:%Y%m}"},
                              idempotency_key=f"ic:SG:{m:%Y-%m}")

    # customer invoices from history orders, issued on their trigger dates
    async for so in db.sales_orders.find({"history": True}).sort("po_date", 1):
        so = await inv_mod.ensure_billing(so)
        for m in so["billing"]["milestones"]:
            on = so["po_date"] if m["trigger"] == "po_accepted" else so.get("delivered_date") or so["po_date"]
            if on > today.isoformat():
                continue
            draft = await inv_mod.invoice_milestone(so, m["key"], by=SYSTEM, on=on)
            if draft and draft["status"] == "draft":
                await inv_mod.issue(draft, by=SYSTEM, on=on)
    # history wires (LOG-07) spread over the order's invoices
    async for pay in db.payments.find({"history": True}):
        if pay["received_date"] > today.isoformat():
            continue
        last, applied = None, 0  # the synthetic wire settles the order's invoices in full (VAT included)
        async for inv in db.invoices.find({"so_id": pay["so_id"], "status": {"$in": list(inv_mod.OPEN)}}).sort("issue_date", 1):
            amt = inv["balance_minor"]
            last = await inv_mod.apply_receipt(inv, amount_minor=amt, on=max(pay["received_date"], inv["issue_date"]),
                                               by=SYSTEM, method="usd_wire", reference=pay["bank_reference"],
                                               payment_id=f"{pay['_id']}:{inv['_id']}")
            applied += amt
        await db.payments.update_one({"_id": pay["_id"]}, {"$set": {
            "finance_status": "applied" if last else "unapplied", "receipt_id": last["_id"] if last else None,
            **({"amount_minor": applied} if applied else {})}})
    # one older receipt left unreconciled per currency is normal; mark the older ones reconciled
    cutoff = (today - timedelta(days=40)).isoformat()
    await db.receipts.update_many({"date": {"$lt": cutoff}}, {"$set": {"reconciled": True, "bank_line_id": "seed"}})

    # supplier invoices, payables and payments for history POs
    async for po in db.purchase_orders.find({"history": True}).sort("received_date", 1):
        gr = {"_id": f"hist-{po['_id']}", "number": f"GR-{po['number']}", "company_id": po["company_id"],
              "supplier_code": po["supplier_code"], "received_date": po["received_date"],
              "lines": [{"sku": ln["sku"], "qty": ln["qty"], "unit_price_minor": ln["unit_price_minor"]} for ln in po["lines"]]}
        await inv_mod.post_goods_receipt(gr, po)
        if rng.random() < 0.15:
            continue  # not yet invoiced by the supplier: stays in GRNI
        inv_date = min(date.fromisoformat(po["received_date"]) + timedelta(days=rng.randint(1, 6)), today).isoformat()
        si = {"_id": new_id("sinv"), "invoice_no": f"SI-{rng.randint(10000, 99999)}", "po_id": po["_id"],
              "po_number": po["number"], "company_id": po["company_id"], "supplier_code": po["supplier_code"],
              "supplier_name": po["supplier_name"], "invoice_date": inv_date, "currency": po["currency"],
              "lines": [{"sku": ln["sku"], "qty": ln["qty"], "unit_price_minor": ln["unit_price_minor"]} for ln in po["lines"]],
              "stated_total_minor": po["total_minor"], "total_minor": po["total_minor"],
              "match": {"status": "matched", "issues": [], "lines": [], "checked_at": now(), "tolerance": {}},
              "status": "matched", "history": True, "created_by": SYSTEM, "created_at": now()}
        await db.supplier_invoices.insert_one(si)
        await db.purchase_orders.update_one({"_id": po["_id"]}, {"$push": {"invoice_ids": si["_id"]}})
        ap = await inv_mod.open_payable(si)
        if ap and ap["due_date"] < (today - timedelta(days=5)).isoformat() and rng.random() < 0.85:
            pmt = {"_id": new_id("app"), "number": f"PAY-PH-H{rng.randint(1000, 9999)}", "company_id": si["company_id"],
                   "supplier_invoice_id": si["_id"], "invoice_no": si["invoice_no"], "supplier_code": si["supplier_code"],
                   "supplier_name": si["supplier_name"], "currency": si["currency"], "amount_minor": si["total_minor"],
                   "pay_date": ap["due_date"], "bank_account_id": None, "note": "History", "status": "approved",
                   "requested_by": SYSTEM, "created_at": now(), "history": True}
            await db.ap_payments.insert_one(pmt)
            await db.supplier_invoices.update_one({"_id": si["_id"]}, {"$inc": {"ap.scheduled_minor": pmt["amount_minor"]}})
            await inv_mod.settle_ap_payment(pmt, on=ap["due_date"], by=SYSTEM)
            await db.ap_payments.update_one({"_id": pmt["_id"]}, {"$set": {"reconciled": ap["due_date"] < cutoff}})

    # live orders and anything else: the same path the nightly sync uses
    await hooks.sync()

    # budgets for this year: last year's run-rate, rounded, with revenue targets
    year = today.year
    for c in companies:
        s, cur = SIZE.get(c["_id"], 0.2), c["currency"]
        for acct, dept, base, _swing in OPEX:
            monthly = _local(base * s * OPEX_SCALE, cur)
            if monthly:
                await db.budgets.insert_one({
                    "_id": f"{c['_id']}:{year}:{acct}:{dept}", "company_id": c["_id"], "year": year, "account": acct,
                    "account_name": (await db.accounts.find_one({"_id": f"{c['_id']}:{acct}"}))["name"], "type": "expense",
                    "department": dept, "months": [monthly] * 12, "currency": cur, "placeholder": True,
                    "updated_by": SYSTEM, "updated_at": now()})
        rev = _local(4_000_000 * s, cur)
        await db.budgets.insert_one({  # cost of sales budgeted at the placeholder 65% cost ratio
            "_id": f"{c['_id']}:{year}:5000:-", "company_id": c["_id"], "year": year, "account": "5000",
            "account_name": "Cost of goods sold", "type": "expense", "department": None,
            "months": [int(rev * 0.65)] * 12, "currency": cur, "placeholder": True, "updated_by": SYSTEM, "updated_at": now()})
        for acct, share in (("4020", 0.55), ("4030", 0.25), ("4000", 0.2)):
            await db.budgets.insert_one({
                "_id": f"{c['_id']}:{year}:{acct}:-", "company_id": c["_id"], "year": year, "account": acct,
                "account_name": (await db.accounts.find_one({"_id": f"{c['_id']}:{acct}"}))["name"], "type": "income",
                "department": None, "months": [int(rev * share)] * 12, "currency": cur, "placeholder": True,
                "updated_by": SYSTEM, "updated_at": now()})

    # a statement for the PH dollar account: recent receipts (auto-match), an open invoice paid in full
    # (suggested), a bank charge and an unknown deposit
    usd = await db.bank_accounts.find_one({"company_id": "JBE-PH", "currency": "USD"})
    rows = []
    async for r in db.receipts.find({"company_id": "JBE-PH", "currency": "USD", "reconciled": False}).sort("date", 1):
        rows.append({"date": r["date"], "description": f"INWARD TT {r['customer_name'][:30].upper()}",
                     "reference": r.get("reference") or "", "amount_minor": r["amount_minor"], "balance_minor": None})
    open_inv = await db.invoices.find_one({"company_id": "JBE-PH", "currency": "USD", "status": "issued",
                                           "due_date": {"$lt": today.isoformat()}}, sort=[("due_date", -1)])
    if open_inv:
        rows.append({"date": (today - timedelta(days=2)).isoformat(), "description": f"INWARD TT {open_inv['customer_name'][:30].upper()}",
                     "reference": f"FT{rng.randint(10 ** 9, 10 ** 10)} {open_inv['number']}",
                     "amount_minor": open_inv["balance_minor"], "balance_minor": None})
    rows.append({"date": (today - timedelta(days=3)).isoformat(), "description": "TT SERVICE CHARGE", "reference": "SC-TT",
                 "amount_minor": -2_500, "balance_minor": None})
    rows.append({"date": (today - timedelta(days=1)).isoformat(), "description": "CASH DEPOSIT UNIDENTIFIED",
                 "reference": "", "amount_minor": 125_000, "balance_minor": None})
    if usd and rows:
        await ingest(usd, sorted(rows, key=lambda r: r["date"]), by=SYSTEM, source="seed", filename="bdo-usd-statement.csv")

    from app.modules.finance import analyst
    await analyst.run()
