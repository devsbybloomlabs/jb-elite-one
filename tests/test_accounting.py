"""P12 Manager.io-style accounting area: tabs with counts, Customize, Summary, account drill-down."""

import requests

from conftest import BASE
from p1_helpers import h, ok

CO = "JBE-PH"


def company_id() -> str:
    cos = ok(requests.get(f"{BASE}/finance/companies", headers=h("finance")))["items"]
    ids = [c["id"] for c in cos]
    return CO if CO in ids else ids[0]


def test_tabs_list_counts_and_order():
    cid = company_id()
    items = ok(requests.get(f"{BASE}/accounting/tabs", params={"company_id": cid}, headers=h("finance")))["items"]
    keys = [t["key"] for t in items]
    assert keys[0] == "summary" and keys[-2:] == ["reports", "settings"]
    inv = next(t for t in items if t["key"] == "sales-invoices")
    assert isinstance(inv["count"], int) and inv["count"] >= 0
    assert next(t for t in items if t["key"] == "summary")["count"] is None


def test_customize_tabs_keeps_locked_tabs_and_rejects_unknown():
    cid = company_id()
    before = ok(requests.get(f"{BASE}/accounting/tabs", params={"company_id": cid}, headers=h("finance")))["items"]
    try:
        r = ok(requests.put(f"{BASE}/accounting/tabs", headers=h("finance"),
                            json={"company_id": cid, "tabs": ["sales-invoices", "receipts"]}))
        assert r["tabs"] == ["summary", "receipts", "sales-invoices", "reports", "settings"]
        items = ok(requests.get(f"{BASE}/accounting/tabs", params={"company_id": cid}, headers=h("finance")))["items"]
        shown = {t["key"] for t in items if t["enabled"]}
        assert shown == set(r["tabs"])
        bad = requests.put(f"{BASE}/accounting/tabs", headers=h("finance"), json={"company_id": cid, "tabs": ["nope"]})
        assert bad.status_code == 400
        # accountants (no approve) can't change what the company sees
        denied = requests.put(f"{BASE}/accounting/tabs", headers=h("accountant"), json={"company_id": cid, "tabs": []})
        assert denied.status_code == 403
    finally:
        ok(requests.put(f"{BASE}/accounting/tabs", headers=h("finance"),
                        json={"company_id": cid, "tabs": [t["key"] for t in before if t["enabled"]]}))


def test_summary_balances_and_matches_statements():
    cid = company_id()
    s = ok(requests.get(f"{BASE}/accounting/summary", params={"company_id": cid}, headers=h("finance")))
    bs, pl = s["balance_sheet"], s["profit_and_loss"]
    assert bs["balanced"]
    assert bs["assets"]["total_minor"] == sum(r["amount_minor"] for r in bs["assets"]["rows"])
    official = ok(requests.get(f"{BASE}/finance/statements/balance-sheet", params={"company_id": cid, "as_of": s["end"]},
                               headers=h("finance")))
    assert bs["assets"]["total_minor"] == official["total_assets_minor"]
    assert bs["liabilities"]["total_minor"] == official["total_liabilities_minor"]
    assert bs["equity"]["total_minor"] == official["total_equity_minor"]
    assert pl["net_profit_minor"] == pl["income"]["total_minor"] - pl["cost_of_sales"]["total_minor"] \
        - pl["expenses"]["total_minor"]
    assert s["start"] <= s["end"]


def test_summary_rejects_bad_dates():
    cid = company_id()
    r = requests.get(f"{BASE}/accounting/summary", params={"company_id": cid, "start": "2026-05-01", "end": "2026-04-01"},
                     headers=h("finance"))
    assert r.status_code == 400
    r = requests.get(f"{BASE}/accounting/summary", params={"company_id": cid, "end": "nope"}, headers=h("finance"))
    assert r.status_code == 400


def test_account_drilldown_running_balance_matches_summary():
    cid = company_id()
    s = ok(requests.get(f"{BASE}/accounting/summary", params={"company_id": cid}, headers=h("finance")))
    ar = next((r for r in s["balance_sheet"]["assets"]["rows"] if r["account"] == "1100"), None)
    t = ok(requests.get(f"{BASE}/accounting/accounts/1100/transactions", params={"company_id": cid, "end": s["end"]},
                        headers=h("finance")))
    assert t["opening_minor"] == 0
    assert t["closing_minor"] == (ar["amount_minor"] if ar else 0)
    if t["items"]:
        assert t["items"][-1]["balance_minor"] == t["closing_minor"]
    # a start date carries the earlier movement in as the opening balance
    t2 = ok(requests.get(f"{BASE}/accounting/accounts/1100/transactions",
                         params={"company_id": cid, "start": s["start"], "end": s["end"]}, headers=h("finance")))
    assert t2["closing_minor"] == t["closing_minor"]
    assert requests.get(f"{BASE}/accounting/accounts/9999/transactions", params={"company_id": cid},
                        headers=h("finance")).status_code == 404


def test_accounting_needs_finance_access():
    cid = company_id()
    r = requests.get(f"{BASE}/accounting/summary", params={"company_id": cid}, headers=h("rep.ph"))
    assert r.status_code == 403


def a_customer(cid: str) -> dict:
    items = ok(requests.get(f"{BASE}/accounting/customers", params={"company_id": cid, "q": "CUS-000"},
                            headers=h("finance")))["items"]
    cur = next(c["currency"] for c in ok(requests.get(f"{BASE}/finance/companies", headers=h("finance")))["items"]
               if c["id"] == cid)
    # a customer billed in the company's own currency, so ledger amounts equal invoice amounts
    return next(c for c in items if c["active"] and c["currency"] == cur)


def new_invoice(cid: str, cust: str, **extra) -> dict:
    body = {"company_id": cid, "customer_code": cust, "description": "P12 test invoice",
            "lines": [{"account": "4100", "description": "Calibration visit", "qty": 2, "unit_price_minor": 1_000_000,
                       "discount_pct": 10, "tax_code": "vat"},
                      {"account": "4020", "description": "Spare part", "qty": 1, "unit_price_minor": 333_333,
                       "tax_code": "exempt"}], **extra}
    return ok(requests.post(f"{BASE}/accounting/sales-invoices", headers=h("finance"), json=body))


def test_sales_invoice_posts_on_create_with_line_discount_and_tax_codes():
    cid = company_id()
    cust = a_customer(cid)
    before = cust["balance_due_minor"]
    inv = new_invoice(cid, cust["code"], due="net", due_days=15)
    assert inv["status"] == "issued" and inv["number"]
    # 2 x 10,000.00 less 10% = 18,000.00; 3,333.33 exempt
    assert [ln["amount_minor"] for ln in inv["lines"]] == [1_800_000, 333_333]
    co = next(c for c in ok(requests.get(f"{BASE}/finance/companies", headers=h("finance")))["items"] if c["id"] == cid)
    vat = round(1_800_000 * co["tax_rate_pct"] / 100) if inv["tax_rate_pct"] else 0
    assert inv["tax_minor"] == vat and inv["total_minor"] == 2_133_333 + vat
    from datetime import date, timedelta
    assert inv["due_date"] == (date.fromisoformat(inv["issue_date"]) + timedelta(days=15)).isoformat()
    je = ok(requests.get(f"{BASE}/finance/journals/{inv['entry_id']}", headers=h("finance")))
    credits = {ln["account"]: ln["credit_minor"] for ln in je["lines"] if ln["credit_minor"]}
    assert credits["4100"] == 1_800_000 and credits["4020"] == 333_333
    after = next(c for c in ok(requests.get(f"{BASE}/accounting/customers", params={"company_id": cid, "q": cust["code"]},
                                            headers=h("finance")))["items"] if c["code"] == cust["code"])
    assert after["balance_due_minor"] == before + inv["total_minor"]


def test_sales_invoice_due_immediate_and_by_date():
    cid = company_id()
    cust = a_customer(cid)["code"]
    inv = new_invoice(cid, cust, due="immediate")
    assert inv["due_date"] == inv["issue_date"]
    r = requests.post(f"{BASE}/accounting/sales-invoices", headers=h("finance"), json={
        "company_id": cid, "customer_code": cust, "due": "by", "due_date": "2001-01-01",
        "lines": [{"account": "4100", "description": "x", "unit_price_minor": 100}]})
    assert r.status_code == 400


def test_sales_invoice_rejects_non_income_account_and_bad_tax_code():
    cid = company_id()
    cust = a_customer(cid)["code"]
    for line in ({"account": "1010", "description": "x", "unit_price_minor": 100},
                 {"account": "4100", "description": "x", "unit_price_minor": 100, "tax_code": "nope"}):
        r = requests.post(f"{BASE}/accounting/sales-invoices", headers=h("finance"),
                          json={"company_id": cid, "customer_code": cust, "lines": [line]})
        assert r.status_code == 400, r.text


def test_suppliers_list_with_balances():
    cid = company_id()
    items = ok(requests.get(f"{BASE}/accounting/suppliers", params={"company_id": cid}, headers=h("finance")))["items"]
    assert all("balance_due_minor" in s for s in items)


# ---------- receipts, payments, transfers, reconciliations (step 3) ----------

from concurrent.futures import ThreadPoolExecutor  # noqa: E402

from p1_helpers import approve_all  # noqa: E402


def a_bank(cid: str) -> dict:
    accts = ok(requests.get(f"{BASE}/accounting/bank-accounts", params={"company_id": cid}, headers=h("finance")))
    cur = accts["currency"]
    return next(a for a in accts["items"] if a["kind"] == "bank" and a["currency"] == cur)


def two_invoices(cid: str) -> tuple[str, list[dict]]:
    """A fresh customer state is hard in a shared dev DB, so the tests pay specific invoices they just made."""
    cust = a_customer(cid)["code"]
    return cust, [new_invoice(cid, cust, due="immediate"), new_invoice(cid, cust, due="net", due_days=30)]


def test_receipt_allocates_to_several_invoices_with_partial_payment():
    cid = company_id()
    cust, (a, b) = two_invoices(cid)
    bank = a_bank(cid)
    r = ok(requests.post(f"{BASE}/accounting/receipts", headers=h("finance"), json={
        "company_id": cid, "received_in": bank["id"], "customer_code": cust, "reference": "P12-RC",
        "lines": [{"invoice_id": a["id"], "amount_minor": a["total_minor"]},
                  {"invoice_id": b["id"], "amount_minor": 50_000}]}))
    assert r["amount_minor"] == a["total_minor"] + 50_000 and len(r["lines"]) == 2
    ia = ok(requests.get(f"{BASE}/finance/invoices/{a['id']}", headers=h("finance")))
    ib = ok(requests.get(f"{BASE}/finance/invoices/{b['id']}", headers=h("finance")))
    assert ia["status"] == "paid" and ia["balance_minor"] == 0
    assert ib["status"] == "partially_paid" and ib["balance_minor"] == b["total_minor"] - 50_000
    listed = ok(requests.get(f"{BASE}/accounting/receipts", params={"company_id": cid, "q": r["number"]},
                             headers=h("finance")))["items"]
    assert [x["id"] for x in listed] == [r["id"]] and listed[0]["amount_minor"] == r["amount_minor"]


def test_receipt_unallocated_amount_pays_oldest_invoices_first_and_cannot_overpay():
    cid = company_id()
    cust = a_customer(cid)["code"]
    bank = a_bank(cid)
    open_before = ok(requests.get(f"{BASE}/accounting/customers/{cust}/open-invoices", params={"company_id": cid},
                                  headers=h("finance")))["items"]
    oldest = open_before[0]
    r = ok(requests.post(f"{BASE}/accounting/receipts", headers=h("finance"), json={
        "company_id": cid, "received_in": bank["id"], "customer_code": cust, "unallocated_minor": 1_000}))
    assert r["lines"][0]["invoice_id"] == oldest["id"]
    owed = sum(i["balance_minor"] for i in open_before) - 1_000
    too_much = requests.post(f"{BASE}/accounting/receipts", headers=h("finance"), json={
        "company_id": cid, "received_in": bank["id"], "customer_code": cust, "unallocated_minor": owed + 1})
    assert too_much.status_code == 400


def test_concurrent_receipts_never_overpay_an_invoice():
    cid = company_id()
    cust, (inv, _) = two_invoices(cid)
    bank = a_bank(cid)
    body = {"company_id": cid, "received_in": bank["id"], "customer_code": cust,
            "lines": [{"invoice_id": inv["id"], "amount_minor": inv["total_minor"]}]}
    with ThreadPoolExecutor(4) as ex:
        codes = list(ex.map(lambda _: requests.post(f"{BASE}/accounting/receipts", headers=h("finance"), json=body).status_code,
                            range(4)))
    assert codes.count(200) == 1, codes
    after = ok(requests.get(f"{BASE}/finance/invoices/{inv['id']}", headers=h("finance")))
    assert after["paid_minor"] == inv["total_minor"] and after["balance_minor"] == 0


def test_receipt_to_an_income_account_posts_cash_and_income():
    cid = company_id()
    r = ok(requests.post(f"{BASE}/accounting/receipts", headers=h("finance"), json={
        "company_id": cid, "received_in": "gl:1020", "payer": "Walk-in buyer",
        "lines": [{"account": "4100", "description": "Scrap sale", "amount_minor": 77_700}]}))
    je = ok(requests.get(f"{BASE}/finance/journals/{r['entry_ids'][0]}", headers=h("finance")))
    assert {(ln["account"], ln["debit_minor"], ln["credit_minor"]) for ln in je["lines"]} == {("1020", 77_700, 0), ("4100", 0, 77_700)}
    bad = requests.post(f"{BASE}/accounting/receipts", headers=h("finance"), json={
        "company_id": cid, "received_in": "gl:1020", "lines": [{"account": "1100", "amount_minor": 1}]})
    assert bad.status_code == 400  # control accounts only move through invoices


def test_direct_payment_waits_for_approval_then_posts():
    cid = company_id()
    bank = a_bank(cid)
    r = ok(requests.post(f"{BASE}/accounting/payments", headers=h("accountant"), json={
        "company_id": cid, "paid_from": bank["id"], "payee": "Meralco", "description": "December power",
        "lines": [{"account": "6200", "description": "Electricity", "amount_minor": 123_400}]}))
    pmt = r["payments"][0]
    assert pmt["kind"] == "direct" and pmt["status"] == "pending_approval"
    assert requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/paid", headers=h("accountant"), json={}).status_code == 409
    approve_all(pmt["id"], ["finance"])
    paid = ok(requests.post(f"{BASE}/finance/ap-payments/{pmt['id']}/paid", headers=h("accountant"), json={}))
    assert paid["status"] == "paid"
    je = ok(requests.get(f"{BASE}/finance/journals/{paid['entry_id']}", headers=h("finance")))
    assert {(ln["account"], ln["debit_minor"], ln["credit_minor"]) for ln in je["lines"]} == {("6200", 123_400, 0), ("1010", 0, 123_400)}
    listed = ok(requests.get(f"{BASE}/accounting/payments", params={"company_id": cid, "q": pmt["number"]},
                             headers=h("finance")))["items"]
    assert listed[0]["status"] == "paid"


def test_transfer_posts_one_balanced_entry():
    cid = company_id()
    bank = a_bank(cid)
    t = ok(requests.post(f"{BASE}/accounting/transfers", headers=h("finance"), json={
        "company_id": cid, "from_account": bank["id"], "to_account": "gl:1030", "amount_minor": 500_000,
        "description": "Top up petty cash"}))
    je = ok(requests.get(f"{BASE}/finance/journals/{t['entry_id']}", headers=h("finance")))
    assert {(ln["account"], ln["debit_minor"], ln["credit_minor"]) for ln in je["lines"]} == {("1030", 500_000, 0), ("1010", 0, 500_000)}
    same = requests.post(f"{BASE}/accounting/transfers", headers=h("finance"), json={
        "company_id": cid, "from_account": bank["id"], "to_account": bank["id"], "amount_minor": 1})
    assert same.status_code == 400


def test_bank_reconciliation_records_statement_and_status():
    cid = company_id()
    bank = a_bank(cid)
    r = ok(requests.post(f"{BASE}/accounting/bank-reconciliations", headers=h("finance"), json={
        "company_id": cid, "bank_account_id": bank["id"], "date": "2026-11-30", "statement_balance_minor": 1_000_000}))
    assert r["status"] in ("reconciled", "not_reconciled")
    if r["book_balance_minor"] is not None:
        assert r["discrepancy_minor"] == 1_000_000 - r["book_balance_minor"]
    listed = ok(requests.get(f"{BASE}/accounting/bank-reconciliations", params={"company_id": cid}, headers=h("finance")))
    assert any(x["id"] == r["id"] for x in listed["items"])
