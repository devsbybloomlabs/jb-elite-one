"""P4 invoice to ledger: FIN-01 milestone invoicing, FIN-02 receivables and payables, FIN-03 collections,
FIN-04 bank reconciliation, FIN-05 general ledger, FIN-06 statements, FIN-07 budget against actual,
FIN-08 segments, FIN-09 consolidation, INT-05 banks, PLT-04 multi-company, AI-05 financial analyst."""

from datetime import date, timedelta

import requests

from conftest import BASE
from p1_helpers import add_stock, approve_all, h, ok, run_job, uniq

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
TODAY = date.today()
LAST_MONTH = (TODAY.replace(day=1) - timedelta(days=1))


def accepted_order(sku: str, qty: int = 1, code: str = "CUS-0003") -> dict:
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={"customer_code": code,
                                                                          "lines": [{"sku": sku, "qty": qty}]}))
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    return ok(requests.post(f"{BASE}/quotations/{q['id']}/accept", headers=h("rep.ph"),
                            json={"customer_po": uniq("PO")}))["sales_order"]


def deliver(so_id: str):
    ship = ok(requests.post(f"{BASE}/logistics/orders/{so_id}/shipments", headers=h("logistics"), json={"carrier": "LBC"}))
    ok(requests.post(f"{BASE}/logistics/shipments/{ship['id']}/pod", headers=h("logistics"),
                     files={"file": ("pod.pdf", PDF, "application/pdf")}, data={"received_by": "Receiving clerk"}))


def billing(so_id: str, who: str = "accountant") -> dict:
    return ok(requests.get(f"{BASE}/finance/orders/{so_id}/billing", headers=h(who)))


def entry(eid: str, who: str = "finance") -> dict:
    return ok(requests.get(f"{BASE}/finance/journals/{eid}", headers=h(who)))


def balanced(je: dict) -> bool:
    return sum(ln["debit_minor"] for ln in je["lines"]) == sum(ln["credit_minor"] for ln in je["lines"]) > 0


def issued_invoice(amount_minor: int = 1_000_000, days_ago: int = 0, code: str = "CUS-0003") -> dict:
    inv = ok(requests.post(f"{BASE}/finance/invoices", headers=h("accountant"), json={
        "company_id": "JBE-PH", "customer_code": code, "currency": "PHP",
        "lines": [{"description": "Preventive maintenance visit", "qty": 1, "unit_price_minor": amount_minor}]}))
    body = {"issue_date": (TODAY - timedelta(days=days_ago)).isoformat()} if days_ago else {}
    return ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/issue", headers=h("accountant"), json=body))


# --- FIN-01 / FIN-02 / FIN-05 ------------------------------------------------------------------------------------

def test_fin01_parts_order_is_invoiced_on_delivery_and_posts_to_ledger():
    sku = "SPR-SUCTION"
    add_stock(sku, 3)
    so = accepted_order(sku, 2)
    b = billing(so["id"])
    assert b["plan"] == "standard" and [m["trigger"] for m in b["milestones"]] == ["delivered"]
    assert not b["invoices"]
    deliver(so["id"])
    b = billing(so["id"])
    inv = b["milestones"][0]["invoice"]
    assert inv["status"] == "draft" and inv["subtotal_minor"] == so["total_minor"]
    assert inv["tax_rate_pct"] == 12.0 and inv["tax_minor"] == round(so["total_minor"] * 0.12)
    issued = ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/issue", headers=h("accountant"), json={}))
    assert issued["status"] == "issued" and issued["number"].startswith("INV-PH-") and issued["due_date"]
    je = entry(issued["entry_id"])
    assert balanced(je) and je["source"]["type"] == "invoice"
    ar = next(ln for ln in je["lines"] if ln["account"] == "1100")
    vat = next(ln for ln in je["lines"] if ln["account"] == "2100")
    assert ar["debit_minor"] == issued["total_minor"] and vat["credit_minor"] == issued["tax_minor"]
    # issuing twice is refused; cost of sales posted with the delivery invoice
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/issue", headers=h("accountant"), json={}).status_code == 409
    cogs = ok(requests.get(f"{BASE}/finance/journals", headers=h("finance"), params={"source": "delivery", "q": so["number"]}))
    assert len(cogs["items"]) == 1 and balanced(cogs["items"][0])


def test_fin01_project_order_bills_down_payment_on_acceptance():
    add_stock("KIT-CHG-QFN55", 2)
    so = accepted_order("KIT-CHG-QFN55", 1)
    b = billing(so["id"])
    assert b["plan"] == "project" and [m["pct"] for m in b["milestones"]] == [30, 70]
    down = b["milestones"][0]["invoice"]
    assert down and down["status"] == "draft" and down["subtotal_minor"] == round(so["total_minor"] * 0.3)
    assert b["milestones"][1]["invoice"] is None
    # the balance milestone can be raised early by hand, and takes exactly the remainder
    bal = ok(requests.post(f"{BASE}/finance/orders/{so['id']}/milestones/delivery/invoice", headers=h("accountant")))
    assert bal["subtotal_minor"] + down["subtotal_minor"] == so["total_minor"]
    # voiding a draft frees the milestone again
    ok(requests.post(f"{BASE}/finance/invoices/{bal['id']}/void", headers=h("finance"), json={"reason": "Raised too early"}))
    assert billing(so["id"])["milestones"][1]["status"] == "pending"


def test_fin02_receipts_partial_then_full_with_validation():
    inv = issued_invoice(2_000_000)
    total = inv["total_minor"]
    url = f"{BASE}/finance/invoices/{inv['id']}/receipts"
    assert requests.post(url, headers=h("accountant"), json={"amount_minor": total + 1, "reference": "OVER"}).status_code == 400
    future = (TODAY + timedelta(days=2)).isoformat()
    assert requests.post(url, headers=h("accountant"),
                         json={"amount_minor": 100, "reference": "FUT", "date": future}).status_code == 400
    ok(requests.post(url, headers=h("accountant"), json={"amount_minor": 500_000, "reference": "CHK-1", "method": "check"}))
    d = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))
    assert d["status"] == "partially_paid" and d["balance_minor"] == total - 500_000
    ok(requests.post(url, headers=h("accountant"), json={"amount_minor": total - 500_000, "reference": "CHK-2"}))
    d = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))
    assert d["status"] == "paid" and d["balance_minor"] == 0 and len(d["receipts"]) == 2
    assert all(balanced(e) for e in d["entries"])
    # a paid invoice can't be voided
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/void", headers=h("finance"),
                         json={"reason": "Mistake here"}).status_code == 409


def test_fin02_void_issued_invoice_posts_credit_note_reversal():
    inv = issued_invoice(300_000)
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/void", headers=h("accountant"),
                         json={"reason": "Wrong customer"}).status_code == 403
    v = ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/void", headers=h("finance"), json={"reason": "Wrong customer"}))
    assert v["status"] == "void" and v["credit_note"]["number"].startswith("CN-PH-")
    orig = entry(inv["entry_id"])
    assert orig["status"] == "reversed" and orig["reversed_by"] == v["credit_note"]["entry_id"]


def test_fin02_log07_wire_applies_to_invoice_by_number():
    sku = "SPR-SUCTION"
    add_stock(sku, 1)
    so = accepted_order(sku, 1)
    deliver(so["id"])
    inv = billing(so["id"])["milestones"][0]["invoice"]
    inv = ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/issue", headers=h("finance"), json={}))
    amount = f"{inv['total_minor'] / 100:.2f}"
    pay = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=h("finance"),
                           files={"file": ("wire.pdf", PDF, "application/pdf")},
                           data={"amount": amount, "currency": "PHP", "bank_reference": uniq("FT"),
                                 "invoice_no": inv["number"], "method": "bank_transfer"}))
    assert pay["id"]
    d = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("finance")))
    assert d["status"] == "paid" and d["receipts"][0]["payment_id"] == pay["id"]


def test_fin02_payables_need_payment_approval_before_paid():
    sku = uniq("FINAP")
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"), json={
        "supplier_code": "SUP-0006", "company_id": "JBE-PH", "currency": "PHP",
        "lines": [{"sku": sku, "qty": 4, "unit_price_minor": 250_000}]}))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    approve_all(po["id"], ["purchasing"])
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/receipts", headers=h("buyer"), json={"lines": [{"sku": sku, "qty": 4}]}))
    grni = ok(requests.get(f"{BASE}/finance/journals", headers=h("finance"), params={"source": "goods_receipt", "q": po["number"]}))
    assert grni["items"] and balanced(grni["items"][0])
    si = ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/invoices", headers=h("buyer"), json={
        "invoice_no": uniq("SI"), "currency": "PHP", "lines": [{"sku": sku, "qty": 4, "unit_price_minor": 250_000}]}))
    assert si["status"] == "matched"
    p = ok(requests.get(f"{BASE}/finance/payables/{si['id']}", headers=h("accountant")))
    assert p["ap"]["status"] == "open" and p["ap"]["balance_minor"] == 1_000_000
    url = f"{BASE}/finance/payables/{si['id']}/payments"
    assert requests.post(url, headers=h("accountant"), json={"amount_minor": 1_000_001}).status_code == 400
    pmt = ok(requests.post(url, headers=h("accountant"), json={"amount_minor": 1_000_000, "note": "Due this week"}))
    assert pmt["status"] == "pending_approval"
    # can't mark paid until approved (AI-07: payments always need a person)
    assert requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/paid", headers=h("accountant"), json={}).status_code == 409
    approve_all(pmt["id"], ["finance"])
    paid = ok(requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/paid", headers=h("accountant"), json={}))
    assert paid["status"] == "paid" and balanced(entry(paid["entry_id"]))
    p = ok(requests.get(f"{BASE}/finance/payables/{si['id']}", headers=h("accountant")))
    assert p["ap"]["status"] == "paid" and p["ap"]["balance_minor"] == 0


def test_fin02_aging_buckets():
    issued_invoice(400_000, days_ago=75)  # 30-day terms -> 45 days overdue
    a = ok(requests.get(f"{BASE}/finance/aging", headers=h("finance"), params={"kind": "ar"}))
    assert a["buckets"] == ["current", "1_30", "31_60", "61_90", "over_90"]
    assert a["totals"]["31_60"] > 0
    assert a["totals"]["total_php_minor"] == sum(a["totals"][b] for b in a["buckets"])
    ap = ok(requests.get(f"{BASE}/finance/aging", headers=h("finance"), params={"kind": "ap"}))
    assert "items" in ap


# --- FIN-03 collections ------------------------------------------------------------------------------------------

def test_fin03_reminders_hold_and_escalation():
    inv = issued_invoice(700_000, days_ago=40)  # due 10 days ago -> stage +7
    held = issued_invoice(700_000, days_ago=40)
    ok(requests.post(f"{BASE}/finance/invoices/{held['id']}/hold", headers=h("accountant"),
                     json={"hold": True, "reason": "Customer disputes quantity"}))
    run_job("collection_reminders")
    d = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))
    assert d["reminders"] and d["reminders"][-1]["stage"] == 7 and d["reminders"][-1]["status"] == "sent"
    assert inv["number"] in d["reminders"][-1]["body"]
    assert not ok(requests.get(f"{BASE}/finance/invoices/{held['id']}", headers=h("accountant")))["reminders"]
    # running again doesn't repeat the same stage
    run_job("collection_reminders")
    d2 = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))
    assert len(d2["reminders"]) == len(d["reminders"])
    # promise to pay and manual reminder
    ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/notes", headers=h("accountant"),
                     json={"text": "Will pay Friday", "promise_date": (TODAY + timedelta(days=3)).isoformat()}))
    r = ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/remind", headers=h("accountant")))
    assert r["status"] == "sent"
    board = ok(requests.get(f"{BASE}/finance/collections", headers=h("accountant")))["items"]
    assert any(i["id"] == inv["id"] and i["reminders_sent"] >= 2 for i in board)


def test_fin03_escalates_long_overdue():
    inv = issued_invoice(250_000, days_ago=80)  # 50 days overdue, past the 30-day escalation
    run_job("collection_reminders")
    d = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("finance")))
    assert d.get("escalated_at")


# --- FIN-04 / INT-05 bank ----------------------------------------------------------------------------------------

def php_bank() -> dict:
    accts = ok(requests.get(f"{BASE}/finance/bank/accounts", headers=h("accountant")))["items"]
    return next(a for a in accts if a["company_id"] == "JBE-PH" and a["currency"] == "PHP")


def test_fin04_statement_import_match_post_ignore_and_dedupe():
    inv = issued_invoice(880_000)
    acct = php_bank()
    ref = uniq("FT")
    csv = ("date,description,reference,amount,balance\n"
           f"{TODAY.isoformat()},INWARD TT CAVITE,{ref} {inv['number']},{inv['total_minor'] / 100:.2f},\n"
           f"{TODAY.isoformat()},SERVICE CHARGE,{uniq('SC')},-150.00,\n"
           f"{TODAY.isoformat()},UNKNOWN DEPOSIT,{uniq('X')},12.34,1000.00\n")
    url = f"{BASE}/finance/bank/accounts/{acct['id']}/import"
    st = ok(requests.post(url, headers=h("accountant"), files={"file": ("stmt.csv", csv.encode(), "text/csv")}))
    assert st["lines"] == 3 and st["duplicates"] == 0
    again = ok(requests.post(url, headers=h("accountant"), files={"file": ("stmt.csv", csv.encode(), "text/csv")}))
    assert again["lines"] == 0 and again["duplicates"] == 3
    lines = ok(requests.get(f"{BASE}/finance/bank/accounts/{acct['id']}/lines", headers=h("accountant"),
                            params={"status": "unmatched"}))["items"]
    tt = next(ln for ln in lines if ref in ln["reference"])
    sug = tt["suggestions"][0]
    assert sug["type"] == "invoice" and sug["id"] == inv["id"] and sug["score"] >= 0.9
    m = ok(requests.post(f"{BASE}/finance/bank/lines/{tt['id']}/match", headers=h("accountant"),
                         json={"type": "invoice", "id": inv["id"]}))
    assert m["status"] == "matched" and m["match"]["created"]
    assert ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))["status"] == "paid"
    assert requests.post(f"{BASE}/finance/bank/lines/{tt['id']}/unmatch", headers=h("accountant")).status_code == 409
    fee = next(ln for ln in lines if ln["description"] == "SERVICE CHARGE")
    assert requests.post(f"{BASE}/finance/bank/lines/{fee['id']}/post", headers=h("accountant"),
                         json={"account": "1100", "memo": "Bad account"}).status_code == 400
    posted = ok(requests.post(f"{BASE}/finance/bank/lines/{fee['id']}/post", headers=h("accountant"),
                              json={"account": "6600", "memo": "TT charge"}))
    assert posted["match"]["type"] == "journal" and balanced(entry(posted["match"]["id"]))
    unk = next(ln for ln in lines if ln["description"] == "UNKNOWN DEPOSIT")
    assert ok(requests.post(f"{BASE}/finance/bank/lines/{unk['id']}/ignore", headers=h("accountant"),
                            json={"reason": "Asked bank to trace"}))["status"] == "ignored"
    rec = ok(requests.get(f"{BASE}/finance/bank/accounts/{acct['id']}/reconciliation", headers=h("accountant")))
    assert rec["statement_balance_minor"] == 100_000 and rec["matched"]["lines"] >= 2


def test_int05_ofx_import_bad_files_and_bank_api_sync():
    acct = php_bank()
    url = f"{BASE}/finance/bank/accounts/{acct['id']}/import"
    ofx = (f"OFXHEADER:100\n<OFX><BANKTRANLIST><STMTTRN><TRNTYPE>DEBIT<DTPOSTED>{TODAY:%Y%m%d}120000"
           f"<TRNAMT>-75.50<FITID>{uniq('OFX')}<NAME>ATM FEE</STMTTRN></BANKTRANLIST></OFX>")
    st = ok(requests.post(url, headers=h("accountant"), files={"file": ("s.ofx", ofx.encode(), "application/x-ofx")}))
    assert st["lines"] == 1
    assert requests.post(url, headers=h("accountant"), files={"file": ("s.pdf", PDF, "application/pdf")}).status_code == 415
    bad = b"date,description,amount\nnot-a-date,x,1\n"
    r = requests.post(url, headers=h("accountant"), files={"file": ("b.csv", bad, "text/csv")})
    assert r.status_code == 400 and "Row 2" in r.text
    # PH peso account has no API; the US account uses the mock bank feed
    assert requests.post(f"{BASE}/finance/bank/accounts/{acct['id']}/sync", headers=h("accountant")).status_code == 409
    us = next(a for a in ok(requests.get(f"{BASE}/finance/bank/accounts", headers=h("finance")))["items"] if a.get("api"))
    s = ok(requests.post(f"{BASE}/finance/bank/accounts/{us['id']}/sync", headers=h("finance")))
    assert "lines" in s


# --- FIN-05 ledger -----------------------------------------------------------------------------------------------

def test_fin05_manual_journal_needs_approval_and_is_reversible_not_editable():
    url = f"{BASE}/finance/journals"
    unbalanced = {"company_id": "JBE-PH", "date": TODAY.isoformat(), "memo": "Accrue rent", "reason": "Month-end accrual",
                  "lines": [{"account": "6200", "debit_minor": 100_000}, {"account": "2200", "credit_minor": 90_000}]}
    assert requests.post(url, headers=h("accountant"), json=unbalanced).status_code == 400
    bad_acct = {**unbalanced, "lines": [{"account": "9999", "debit_minor": 1}, {"account": "2200", "credit_minor": 1}]}
    assert requests.post(url, headers=h("accountant"), json=bad_acct).status_code == 400
    good = {**unbalanced, "lines": [{"account": "6200", "debit_minor": 100_000, "department": "Finance"},
                                    {"account": "2200", "credit_minor": 100_000}]}
    jr = ok(requests.post(url, headers=h("accountant"), json=good))
    assert jr["status"] == "pending_approval" and not jr["entry_id"]
    approve_all(jr["id"], ["finance"])
    jr = next(r for r in ok(requests.get(f"{BASE}/finance/journal-requests", headers=h("accountant")))["items"]
              if r["id"] == jr["id"])
    assert jr["status"] == "posted"
    je = entry(jr["entry_id"])
    assert balanced(je) and je["source"]["type"] == "manual"
    # no edit or delete route exists; corrections are reversals
    assert requests.put(f"{BASE}/finance/journals/{je['id']}", headers=h("finance"), json={}).status_code == 405
    assert requests.delete(f"{BASE}/finance/journals/{je['id']}", headers=h("finance")).status_code == 405
    assert requests.post(f"{BASE}/finance/journals/{je['id']}/reverse", headers=h("accountant"),
                         json={"reason": "Posted twice"}).status_code == 403
    rev = ok(requests.post(f"{BASE}/finance/journals/{je['id']}/reverse", headers=h("finance"), json={"reason": "Posted twice"}))
    assert rev["reversal_of"] == je["id"] and balanced(rev)
    assert requests.post(f"{BASE}/finance/journals/{je['id']}/reverse", headers=h("finance"),
                         json={"reason": "Again please"}).status_code == 409


def test_fin05_document_entries_are_corrected_on_the_document():
    inv = issued_invoice(120_000)
    r = requests.post(f"{BASE}/finance/journals/{inv['entry_id']}/reverse", headers=h("finance"), json={"reason": "Try it"})
    assert r.status_code == 409


def test_fin05_trial_balance_balances_and_drift_job_is_clean():
    for co in ("JBE-PH", "JBE-TH", "JBE-SG", "JBE-US"):
        tb = ok(requests.get(f"{BASE}/finance/trial-balance", headers=h("finance"), params={"company_id": co}))
        assert tb["balanced"] and tb["total_debit_minor"] > 0
    res = run_job("trial_balance")
    assert res.get("result", res).get("unbalanced_entries", 0) == 0 or "unbalanced_entries" not in res


def test_fin05_closed_period_rejects_manual_postings():
    period = LAST_MONTH.isoformat()[:7]
    ok(requests.post(f"{BASE}/finance/periods/close", headers=h("finance"), json={"company_id": "JBE-US", "period": period}))
    try:
        r = requests.post(f"{BASE}/finance/journals", headers=h("finance"), json={
            "company_id": "JBE-US", "date": LAST_MONTH.isoformat(), "memo": "Late accrual", "reason": "Forgot it",
            "lines": [{"account": "6200", "debit_minor": 1000}, {"account": "2200", "credit_minor": 1000}]})
        assert r.status_code == 409
        assert requests.post(f"{BASE}/finance/periods/close", headers=h("finance"),
                             json={"company_id": "JBE-US", "period": TODAY.isoformat()[:7]}).status_code == 409
    finally:
        assert requests.post(f"{BASE}/finance/periods/reopen", headers=h("finance"),
                             json={"company_id": "JBE-US", "period": period}).status_code == 400  # needs a reason
        ok(requests.post(f"{BASE}/finance/periods/reopen", headers=h("finance"),
                         json={"company_id": "JBE-US", "period": period, "reason": "Test cleanup"}))


def test_fin05_chart_of_accounts_per_company():
    a = ok(requests.get(f"{BASE}/finance/accounts", headers=h("finance"), params={"company_id": "JBE-TH"}))
    assert a["currency"] == "THB" and any(x["code"] == "1100" for x in a["items"])
    code = str(80000 + int(uniq("")[-4:], 16) % 9999)
    new = ok(requests.post(f"{BASE}/finance/accounts", headers=h("finance"), json={
        "company_id": "JBE-TH", "code": code, "name": f"Petty cash {code}", "type": "asset", "cf": "cash"}))
    assert new["code"] == code
    assert requests.post(f"{BASE}/finance/accounts", headers=h("finance"), json={
        "company_id": "JBE-TH", "code": code, "name": "Dup", "type": "asset", "cf": "cash"}).status_code == 409
    assert requests.post(f"{BASE}/finance/accounts", headers=h("finance"), json={  # same name, other code
        "company_id": "JBE-TH", "code": str(int(code) + 1), "name": f"petty CASH {code}", "type": "asset",
        "cf": "cash"}).status_code == 409
    assert requests.patch(f"{BASE}/finance/accounts/JBE-TH:1100", headers=h("finance"),
                          json={"active": False}).status_code == 409


# --- FIN-06 / FIN-09 statements and consolidation ----------------------------------------------------------------

def test_fin06_statements_tie_out_per_company():
    for co in ("JBE-PH", "JBE-SG"):
        bs = ok(requests.get(f"{BASE}/finance/statements/balance-sheet", headers=h("finance"), params={"company_id": co}))
        assert bs["balanced"] and bs["total_assets_minor"] > 0
        pnl = ok(requests.get(f"{BASE}/finance/statements/pnl", headers=h("finance"),
                              params={"company_id": co, "period": str(TODAY.year)}))
        c = pnl["current"]
        assert c["net_income_minor"] == c["total_income_minor"] - c["total_cost_of_sales_minor"] - c["total_expenses_minor"]
        cf = ok(requests.get(f"{BASE}/finance/statements/cash-flow", headers=h("finance"),
                             params={"company_id": co, "period": str(TODAY.year)}))
        assert cf["reconciles"] and cf["net_income_minor"] == c["net_income_minor"]
    assert requests.get(f"{BASE}/finance/statements/pnl", headers=h("finance"),
                        params={"company_id": "JBE-PH", "period": "2026-13"}).status_code == 400


def test_fin09_consolidated_statements_eliminate_intercompany():
    pnl = ok(requests.get(f"{BASE}/finance/statements/pnl", headers=h("ceo"),
                          params={"company_id": "consolidated", "period": str(TODAY.year)}))
    assert pnl["currency"] == "PHP" and set(pnl["rates"]) >= {"JBE-PH", "JBE-TH", "JBE-SG"}
    accounts = {r["account"] for r in pnl["current"]["income"] + pnl["current"]["expenses"]}
    assert "4900" not in accounts and "6900" not in accounts
    bs = ok(requests.get(f"{BASE}/finance/statements/balance-sheet", headers=h("ceo"), params={"company_id": "consolidated"}))
    assert bs["balanced"] and bs["eliminated_intercompany"]["receivable_minor"] > 0
    assert not any(r["account"] in ("1150", "2150") for r in bs["assets"] + bs["liabilities"])
    cf = ok(requests.get(f"{BASE}/finance/statements/cash-flow", headers=h("ceo"), params={"company_id": "consolidated"}))
    assert cf["cash_close_minor"] == cf["cash_open_minor"] + cf["net_change_minor"]


# --- FIN-07 budgets / FIN-08 segments ----------------------------------------------------------------------------

def test_fin07_budget_vs_actual_flags_and_spending_patterns():
    bva = ok(requests.get(f"{BASE}/finance/budget-vs-actual", headers=h("finance"), params={"company_id": "JBE-PH"}))
    assert bva["items"] and bva["flagged"] >= 1  # seeded travel spike this month
    travel = [r for r in bva["items"] if r["account"] == "6300"]  # one row per department; one is over budget
    assert any(r["flag"] and not r["favourable"] for r in travel)
    year = TODAY.year + 1
    sugg = ok(requests.get(f"{BASE}/finance/budget-suggestions", headers=h("finance"),
                           params={"company_id": "JBE-PH", "year": year}))
    assert sugg["items"] and len(sugg["items"][0]["suggested_months"]) == 12
    applied = ok(requests.post(f"{BASE}/finance/budget-suggestions/apply", headers=h("finance"),
                               json={"company_id": "JBE-PH", "year": year}))
    assert applied["saved"] + applied["skipped"] == len(sugg["items"])
    put = ok(requests.put(f"{BASE}/finance/budgets", headers=h("accountant"), json={
        "company_id": "JBE-PH", "year": year, "account": "6500", "department": "Sales", "months": [10_000_000] * 12}))
    assert put["months"][0] == 10_000_000
    assert requests.put(f"{BASE}/finance/budgets", headers=h("accountant"), json={
        "company_id": "JBE-PH", "year": year, "account": "1100", "months": [1] * 12}).status_code == 400
    csv = "account,department,jan,feb,mar,apr,may,jun,jul,aug,sep,oct,nov,dec\n6400,Logistics," + ",".join(["2000"] * 12)
    imp = ok(requests.post(f"{BASE}/finance/budgets/import", headers=h("accountant"), params={"company_id": "JBE-PH", "year": year},
                           files={"file": ("b.csv", csv.encode(), "text/csv")}))
    assert imp["saved"] == 1 and not imp["errors"]


def test_fin08_segments():
    for by in ("company", "department", "product_line", "supplier", "customer", "country"):
        s = ok(requests.get(f"{BASE}/finance/segments", headers=h("finance"), params={"by": by, "period": str(TODAY.year)}))
        assert s["currency"] == "PHP" and s["items"], by
    assert requests.get(f"{BASE}/finance/segments", headers=h("finance"), params={"by": "colour"}).status_code == 400


# --- PLT-04 / AI-05 / RBAC ---------------------------------------------------------------------------------------

def test_plt04_company_tax_and_currency_settings():
    cos = ok(requests.get(f"{BASE}/finance/companies", headers=h("finance")))["items"]
    by = {c["id"]: c for c in cos}
    assert by["JBE-TH"]["currency"] == "THB" and by["JBE-TH"]["tax_rate_pct"] == 7.0 and by["JBE-SG"]["tax_name"] == "GST"
    assert requests.patch(f"{BASE}/finance/companies/JBE-PH", headers=h("accountant"), json={"tax_rate_pct": 5}).status_code == 403
    ok(requests.patch(f"{BASE}/finance/companies/JBE-US", headers=h("finance"), json={"fiscal_year_start_month": 1}))
    assert [c["id"] for c in ok(requests.get(f"{BASE}/finance/companies", headers=h("accountant")))["items"]] == ["JBE-PH"]


def test_ai05_financial_analyst_flags():
    d = ok(requests.post(f"{BASE}/finance/insights/run", headers=h("finance")))
    assert d["summary"] and d["severity"] in ("ok", "watch", "urgent")
    f = d["flags"]
    assert {"overdue", "variances", "cash_risk"} <= set(f) and f["variances"]
    assert all(o["days"] >= 30 for o in f["overdue"])
    ov = ok(requests.get(f"{BASE}/finance/overview", headers=h("finance")))
    assert len(ov["projection"]) == 13 and ov["cash_php_minor"] == ov["projection"][0]["closing_minor"] - \
        ov["projection"][0]["in_minor"] + ov["projection"][0]["out_minor"]


def test_finance_rbac_and_company_scope():
    assert requests.get(f"{BASE}/finance/invoices", headers=h("rep.ph")).status_code == 403
    assert requests.get(f"{BASE}/finance/overview", headers=h("hr")).status_code == 403
    items = ok(requests.get(f"{BASE}/finance/invoices", headers=h("accountant")))["items"]
    assert items and {i["company_id"] for i in items} == {"JBE-PH"}
    assert requests.get(f"{BASE}/finance/trial-balance", headers=h("accountant"),
                        params={"company_id": "JBE-TH"}).status_code == 403
    th = ok(requests.get(f"{BASE}/finance/invoices", headers=h("finance"), params={"company_id": "JBE-TH"}))["items"]
    if th:
        assert requests.get(f"{BASE}/finance/invoices/{th[0]['id']}", headers=h("accountant")).status_code == 404
    # the CEO has full rights on business modules (PLT-02), so reads and posts; a role without finance still cannot
    assert requests.get(f"{BASE}/finance/overview", headers=h("ceo")).status_code == 200
    assert requests.post(f"{BASE}/finance/invoices", headers=h("rep.ph"), json={
        "company_id": "JBE-PH", "customer_code": "CUS-0003", "currency": "PHP",
        "lines": [{"description": "x", "unit_price_minor": 1}]}).status_code == 403


# --- QA regressions (P4 QA pass) ---------------------------------------------------------------------------------

def _matched_payable(qty=3, price=600_000) -> dict:
    sku = uniq("FINQA")
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"), json={
        "supplier_code": "SUP-0006", "company_id": "JBE-PH", "currency": "PHP",
        "lines": [{"sku": sku, "qty": qty, "unit_price_minor": price}]}))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    approve_all(po["id"], ["purchasing", "finance"] if qty * price > 5_000_000 else ["purchasing"])
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/receipts", headers=h("buyer"), json={"lines": [{"sku": sku, "qty": qty}]}))
    return ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/invoices", headers=h("buyer"), json={
        "invoice_no": uniq("SI"), "currency": "PHP", "lines": [{"sku": sku, "qty": qty, "unit_price_minor": price}]}))


def test_qa_fin02_concurrent_payment_scheduling_cannot_overpay():
    from concurrent.futures import ThreadPoolExecutor
    si = _matched_payable()  # balance 1,800,000
    url = f"{BASE}/finance/payables/{si['id']}/payments"
    with ThreadPoolExecutor(3) as ex:
        codes = list(ex.map(lambda _: requests.post(url, headers=h("accountant"), json={"amount_minor": 1_000_000}).status_code,
                            range(3)))
    assert codes.count(200) == 1 and codes.count(400) == 2
    p = ok(requests.get(f"{BASE}/finance/payables/{si['id']}", headers=h("accountant")))
    pmt = next(x for x in p["payments"] if x["status"] == "pending_approval")
    approve_all(pmt["id"], ["finance"])
    with ThreadPoolExecutor(2) as ex:
        codes = list(ex.map(lambda _: requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/paid", headers=h("accountant"),
                                                    json={}).status_code, range(2)))
    assert codes.count(200) == 1
    p = ok(requests.get(f"{BASE}/finance/payables/{si['id']}", headers=h("accountant")))
    assert p["ap"]["balance_minor"] == 800_000 and p["ap"]["paid_minor"] == 1_000_000
    assert p["ap"]["functional"]["relieved_minor"] <= p["ap"]["functional"]["total_minor"]


def test_qa_fin02_unapplied_wire_applies_once():
    from concurrent.futures import ThreadPoolExecutor
    a, b = issued_invoice(500_000), issued_invoice(500_000)
    sku = "SPR-SUCTION"
    add_stock(sku, 1)
    so = accepted_order(sku, 1)
    pay = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=h("finance"),
                           files={"file": ("wire.pdf", PDF, "application/pdf")},
                           data={"amount": "100.00", "currency": "PHP", "bank_reference": uniq("FT"), "invoice_no": "NOPE"}))
    un = ok(requests.get(f"{BASE}/finance/unapplied", headers=h("finance")))["items"]
    assert any(p["id"] == pay["id"] for p in un)
    with ThreadPoolExecutor(2) as ex:
        codes = list(ex.map(lambda iid: requests.post(f"{BASE}/finance/unapplied/{pay['id']}/apply", headers=h("finance"),
                                                      json={"invoice_id": iid}).status_code, [a["id"], b["id"]]))
    assert sorted(codes) == [200, 409]


def test_qa_fin04_bank_line_over_balance_future_and_absurd_amounts_refused():
    inv = issued_invoice(100_000)
    acct = php_bank()
    url = f"{BASE}/finance/bank/accounts/{acct['id']}/import"
    big = (f"date,description,reference,amount\n{TODAY.isoformat()},OVERPAY,{uniq('O')} {inv['number']},"
           f"{inv['total_minor'] / 100 + 500:.2f}\n")
    ok(requests.post(url, headers=h("accountant"), files={"file": ("a.csv", big.encode(), "text/csv")}))
    line = next(ln for ln in ok(requests.get(f"{BASE}/finance/bank/accounts/{acct['id']}/lines", headers=h("accountant"),
                                             params={"status": "unmatched"}))["items"] if ln["description"] == "OVERPAY")
    r = requests.post(f"{BASE}/finance/bank/lines/{line['id']}/match", headers=h("accountant"), json={"type": "invoice", "id": inv["id"]})
    assert r.status_code == 400
    assert ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))["paid_minor"] == 0
    future = (TODAY + timedelta(days=30)).isoformat()
    for body in (f"date,description,amount\n{future},X,10\n", f"date,description,amount\n{TODAY},X,Infinity\n",
                 f"date,description,amount\n{TODAY},X,100000000000000000000\n"):
        before = requests.get(f"{BASE}/finance/bank/accounts", headers=h("accountant")).json()
        assert requests.post(url, headers=h("accountant"), files={"file": ("b.csv", body.encode(), "text/csv")}).status_code == 400
    zero = f"date,description,reference,amount\n{TODAY},ZERO,{uniq('Z')},0.00\n{TODAY},REAL,{uniq('R')},1.00\n"
    st = ok(requests.post(url, headers=h("accountant"), files={"file": ("z.csv", zero.encode(), "text/csv")}))
    assert st["lines"] == 1


def test_qa_fin04_accountant_cannot_touch_other_company_lines():
    sg = next(a for a in ok(requests.get(f"{BASE}/finance/bank/accounts", headers=h("finance")))["items"] if a["company_id"] == "JBE-SG")
    csv = f"date,description,reference,amount\n{TODAY},SG LINE,{uniq('SG')},5.00\n"
    ok(requests.post(f"{BASE}/finance/bank/accounts/{sg['id']}/import", headers=h("finance"),
                     files={"file": ("s.csv", csv.encode(), "text/csv")}))
    line = next(ln for ln in ok(requests.get(f"{BASE}/finance/bank/accounts/{sg['id']}/lines", headers=h("finance"),
                                             params={"status": "unmatched"}))["items"] if ln["description"] == "SG LINE")
    assert requests.post(f"{BASE}/finance/bank/lines/{line['id']}/ignore", headers=h("accountant"),
                         json={"reason": "not mine"}).status_code == 404


def test_qa_fin03_paused_invoice_gets_no_manual_reminder_and_text_is_validated():
    inv = issued_invoice(150_000)
    ok(requests.post(f"{BASE}/finance/invoices/{inv['id']}/hold", headers=h("accountant"), json={"hold": True, "reason": "Dispute"}))
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/remind", headers=h("accountant")).status_code == 409
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/receipts", headers=h("accountant"),
                         json={"amount_minor": 100, "reference": "   "}).status_code == 422
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/void", headers=h("finance"),
                         json={"reason": "      "}).status_code == 422
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/notes", headers=h("accountant"),
                         json={"text": "Promised", "promise_date": "2020-01-01"}).status_code == 400
    assert requests.post(f"{BASE}/finance/invoices/{inv['id']}/notes", headers=h("accountant"),
                         json={"text": "Promised", "promise_date": TODAY.isoformat(),
                               "promise_amount_minor": inv["balance_minor"] + 1}).status_code == 400


def test_qa_ai05_analyst_run_is_never_shown_to_another_scope():
    acct = ok(requests.get(f"{BASE}/finance/insights", headers=h("accountant")))
    assert acct["scope_key"] == "JBE-PH"
    fin = ok(requests.get(f"{BASE}/finance/insights", headers=h("finance")))
    assert fin["scope_key"] == "*"


def test_qa_fin09_consolidated_cash_flow_eliminates_intercompany_and_ties_to_pnl():
    period = str(TODAY.year)
    # the two statements are separate reads; other tests posting in between move the year's figures, so retry
    for _ in range(3):
        pnl = ok(requests.get(f"{BASE}/finance/statements/pnl", headers=h("finance"),
                              params={"company_id": "consolidated", "period": period}))
        cf = ok(requests.get(f"{BASE}/finance/statements/cash-flow", headers=h("finance"),
                             params={"company_id": "consolidated", "period": period}))
        if cf["net_income_minor"] == pnl["current"]["net_income_minor"]:
            break
    assert cf["net_income_minor"] == pnl["current"]["net_income_minor"]
    assert not any(x["account"] in ("1150", "2150") for x in cf["operating"]) and cf["reconciles"]


def test_qa_fin05_accountant_cannot_run_ledger_controls():
    jr = ok(requests.get(f"{BASE}/finance/journals", headers=h("finance"), params={"company_id": "JBE-PH", "source": "opening"}))
    opening = jr["items"][0]
    assert requests.post(f"{BASE}/finance/journals/{opening['id']}/reverse", headers=h("finance"),
                         json={"reason": "Opening balance"}).status_code == 409  # opening balances aren't reversed here
    assert requests.post(f"{BASE}/finance/journals/{opening['id']}/reverse", headers=h("accountant"),
                         json={"reason": "Opening balance"}).status_code == 403
    assert requests.post(f"{BASE}/finance/periods/close", headers=h("accountant"),
                         json={"company_id": "JBE-US", "period": LAST_MONTH.isoformat()[:7]}).status_code == 403
    assert requests.post(f"{BASE}/finance/accounts", headers=h("accountant"), json={
        "company_id": "JBE-US", "code": "99991", "name": "CEO account", "type": "asset", "cf": "cash"}).status_code == 403


def test_qa_fin05_journal_dates_accounts_and_period_edges_validated():
    base = {"company_id": "JBE-PH", "memo": "Edge check", "reason": "Validation check",
            "lines": [{"account": "6200", "debit_minor": 100}, {"account": "2200", "credit_minor": 100}]}
    future = (TODAY + timedelta(days=10)).isoformat()
    assert requests.post(f"{BASE}/finance/journals", headers=h("accountant"), json={**base, "date": future}).status_code == 400
    same = {**base, "date": TODAY.isoformat(), "lines": [{"account": "6200", "debit_minor": 100},
                                                         {"account": "6200", "credit_minor": 100}]}
    assert requests.post(f"{BASE}/finance/journals", headers=h("accountant"), json=same).status_code == 400
    assert requests.post(f"{BASE}/finance/journals", headers=h("accountant"),
                         json={**base, "date": TODAY.isoformat(), "memo": "   x"}).status_code == 422
    for path, params in (("statements/pnl", {"company_id": "JBE-PH", "period": "0001"}),
                         ("statements/balance-sheet", {"company_id": "JBE-PH", "as_of": "9999-12-31"}),
                         ("trial-balance", {"company_id": "JBE-PH", "as_of": "9999-12-31"})):
        assert requests.get(f"{BASE}/finance/{path}", headers=h("finance"), params=params).status_code == 400


def test_qa_fin07_unbudgeted_spending_flagged_and_patterns_not_biased():
    ok(requests.post(f"{BASE}/finance/journals", headers=h("accountant"), json={
        "company_id": "JBE-PH", "date": TODAY.isoformat(), "memo": uniq("Unbudgeted"), "reason": "Unbudgeted spend test",
        "lines": [{"account": "6500", "debit_minor": 100_000, "department": "Logistics"},
                  {"account": "2200", "credit_minor": 100_000}]}))
    reqs = ok(requests.get(f"{BASE}/finance/journal-requests", headers=h("accountant")))["items"]
    approve_all(next(r for r in reqs if r["status"] == "pending_approval" and r["memo"].startswith("Unbudgeted"))["id"], ["finance"])
    bva = ok(requests.get(f"{BASE}/finance/budget-vs-actual", headers=h("finance"), params={"company_id": "JBE-PH"}))
    row = next(r for r in bva["items"] if r["account"] == "6500" and r["department"] == "Logistics")
    assert row["budget_minor"] == 0 and row["flag"]
    sugg = ok(requests.get(f"{BASE}/finance/budget-suggestions", headers=h("finance"), params={"company_id": "JBE-PH"}))
    # rent is steady in the seed (salaries now also carry P5 payroll postings, so they rise this month)
    rent = next(s for s in sugg["items"] if s["account"] == "6200" and s["department"] == "Finance")
    assert rent["trend"] == "steady" and 0 not in rent["history"]


def test_qa_fin07_budget_import_errors_are_readable():
    url = f"{BASE}/finance/budgets/import"
    r = requests.post(url, headers=h("accountant"), params={"company_id": "JBE-PH", "year": 2099},
                      files={"file": ("b.csv", b"acct,jan\n6100,1\n", "text/csv")})
    assert r.status_code == 400 and "Missing columns" in r.text
    csv = "account,department," + ",".join(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])
    csv += "\nabc,Sales," + ",".join(["1"] * 12) + "\n6100,Sales,x," + ",".join(["1"] * 11) + "\n"
    res = ok(requests.post(url, headers=h("accountant"), params={"company_id": "JBE-PH", "year": 2099},
                           files={"file": ("b.csv", csv.encode(), "text/csv")}))
    assert res["saved"] == 0 and "4 to 6 digit" in res["errors"][0] and "isn't a number" in res["errors"][1]


def test_qa_fin02_concurrent_settlements_clear_exactly_the_booked_payable():
    from concurrent.futures import ThreadPoolExecutor
    sku = uniq("FINUSD")
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"), json={
        "supplier_code": "SUP-0003", "company_id": "JBE-PH", "currency": "USD",
        "lines": [{"sku": sku, "qty": 2, "unit_price_minor": 10_000}]}))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    approve_all(po["id"], ["purchasing"])
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/receipts", headers=h("buyer"), json={"lines": [{"sku": sku, "qty": 2}]}))
    si = ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/invoices", headers=h("buyer"), json={
        "invoice_no": uniq("SI"), "currency": "USD", "lines": [{"sku": sku, "qty": 2, "unit_price_minor": 10_000}]}))
    ids = []
    for amt in (12_000, 8_000):
        p = ok(requests.post(f"{BASE}/finance/payables/{si['id']}/payments", headers=h("accountant"), json={"amount_minor": amt}))
        approve_all(p["id"], ["finance"])
        ids.append(p["id"])
    with ThreadPoolExecutor(2) as ex:
        codes = list(ex.map(lambda pid: requests.post(f"{BASE}/finance/ap-payments/{pid}/paid", headers=h("accountant"),
                                                      json={}).status_code, ids))
    assert codes == [200, 200]
    p = ok(requests.get(f"{BASE}/finance/payables/{si['id']}", headers=h("accountant")))
    cleared = sum(ln["debit_minor"] for x in p["payments"] for ln in entry(x["entry_id"])["lines"] if ln["account"] == "2000")
    assert p["ap"]["balance_minor"] == 0 and cleared == p["ap"]["functional"]["total_minor"]


def test_audit_fin02_parallel_receipts_that_settle_the_invoice_leave_it_paid():
    """Each receipt used to write its status from its own snapshot, so out-of-order finishes left a zero
    balance marked partially paid (and then nothing could close it)."""
    from concurrent.futures import ThreadPoolExecutor
    for _ in range(3):
        inv = issued_invoice(400_000)
        total = inv["total_minor"]
        parts = [total // 4] * 3 + [total - 3 * (total // 4)]
        url = f"{BASE}/finance/invoices/{inv['id']}/receipts"
        with ThreadPoolExecutor(4) as ex:
            list(ex.map(lambda a: ok(requests.post(url, headers=h("accountant"),
                                                   json={"amount_minor": a, "reference": uniq("PR")})), parts))
        d = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))
        assert d["balance_minor"] == 0 and d["status"] == "paid", d["status"]


def test_audit_fin02_payment_record_applies_once_when_hook_and_sync_race(run):
    import asyncio
    from app.core.db import db
    from app.core.ids import new_id, now
    from app.modules.finance import invoices as inv_mod
    inv = issued_invoice(250_000)
    pid = new_id("pay")
    pay = {"_id": pid, "company_id": "JBE-PH", "currency": "PHP", "amount_minor": inv["total_minor"],
           "invoice_no": inv["number"], "received_date": TODAY.isoformat(), "method": "wire",
           "bank_reference": uniq("FT"), "created_at": now()}
    async def go():
        await db.payments.insert_one(pay)
        return await asyncio.gather(inv_mod.apply_payment_record(dict(pay)), inv_mod.apply_payment_record(dict(pay)))
    res = run(go())
    assert sum(1 for r in res if r) == 1
    d = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("accountant")))
    assert d["status"] == "paid" and len(d["receipts"]) == 1


def test_audit_fin02_failed_void_leaves_the_invoice_open(monkeypatch, run):
    from fastapi import HTTPException
    from app.core.db import db
    from app.modules.finance import invoices as inv_mod, ledger
    inv = issued_invoice(120_000)

    async def boom(*a, **k):
        raise HTTPException(409, "No open period")
    monkeypatch.setattr(ledger, "reverse", boom)
    user = {"_id": "usr_finance", "name": "Finance", "company_ids": ["*"], "roles": ["finance_manager"]}
    try:
        run(inv_mod.void_invoice(inv["id"], inv_mod.ReasonIn(reason="Wrong customer"), user))
    except HTTPException:
        pass
    assert run(db.invoices.find_one({"_id": inv["id"]}))["status"] == "issued"
