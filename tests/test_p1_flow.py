"""P1 exit: RFQ -> quotation -> PO -> delivery end to end, plus LOG-02..08."""

import requests

from conftest import BASE
from p1_helpers import add_stock, approve_all, h, ok, run_job, uniq

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def test_rfq_to_delivery_end_to_end():
    sku_in, sku_out = uniq("FLOWA"), uniq("FLOWB")
    add_stock(sku_in, 2)
    # customer RFQ -> opportunity
    opp = ok(requests.post(f"{BASE}/opportunities", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "title": "Flow test", "rfq": {"reference": "RFQ-1", "items": [
            {"sku": sku_in, "qty": 2}, {"sku": sku_out, "qty": 3}]}}))
    # quotation: one line in stock, one not (manual price -> needs approval)
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "opportunity_id": opp["id"],
        "lines": [{"sku": sku_in, "qty": 2, "unit_price_minor": 200000}, {"sku": sku_out, "qty": 3, "unit_price_minor": 150000}]}))
    assert q["lines"][0]["reserved_qty"] == 2 and q["lines"][1]["shortfall"] == 3
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    approve_all(q["id"], ["salesmgr", "ceo"])
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    assert ok(requests.get(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph")))["stage"] == "quoted"
    # customer PO -> sales order + automatic purchase request for the shortfall
    res = ok(requests.post(f"{BASE}/quotations/{q['id']}/accept", headers=h("rep.ph"), json={"customer_po": "CUST-PO-1"}))
    so = res["sales_order"]
    assert so["status"] == "awaiting_stock" and so["purchase_request_ids"]
    assert ok(requests.get(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph")))["stage"] == "won"
    pr_id = so["purchase_request_ids"][0]
    ok(requests.post(f"{BASE}/purchasing/requests/{pr_id}/decide", headers=h("purchasing"), json={"approve": True}))
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"), json={
        "supplier_code": "SUP-0006", "company_id": "JBE-PH", "currency": "PHP", "purchase_request_id": pr_id,
        "lines": [{"sku": sku_out, "qty": 3, "unit_price_minor": 90000}]}))
    assert po["sales_order_ids"] == [so["id"]]
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    approve_all(po["id"], ["purchasing"])
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    # supplier update from email -> customer status hold released (LOG-04)
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/supplier-update", headers=h("buyer"),
                     json={"note": "Confirmed, shipping Friday"}))
    upd = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/customer-update", headers=h("logistics")))
    assert upd["held"] is False
    upd2 = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/customer-update", headers=h("logistics")))
    assert upd2["held"] is True  # no new supplier news since the last update
    # goods arrive -> reserved for the waiting order -> ready
    gr = ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/receipts", headers=h("buyer"), json={"lines": [{"sku": sku_out, "qty": 3}]}))
    assert gr["allocated_to_orders"] == 3
    detail = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    assert detail["status"] == "ready"
    # dispatch, shipping status, POD (LOG-06/08)
    ship = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/shipments", headers=h("logistics"),
                            json={"carrier": "2GO", "mode": "truck", "tracking_no": "2GO-1"}))
    assert ship["status"] == "in_transit"
    assert requests.post(f"{BASE}/logistics/shipments/{ship['id']}/status", headers=h("logistics"),
                         json={"status": "delivered"}).status_code == 400
    ok(requests.post(f"{BASE}/logistics/shipments/{ship['id']}/status", headers=h("logistics"),
                     json={"status": "out_for_delivery", "note": "On the truck"}))
    ship = ok(requests.post(f"{BASE}/logistics/shipments/{ship['id']}/pod", headers=h("logistics"),
                            files={"file": ("pod.pdf", PDF, "application/pdf")}, data={"received_by": "Guard on duty"}))
    assert ship["status"] == "delivered" and ship["pod"]["id"]
    # POD downloads with the token in the URL (new tab), and is blocked for sales
    tok = requests.post(f"{BASE}/auth/media-token", headers=h("logistics")).json()["token"]
    r = requests.get(f"{BASE}/files/{ship['pod']['id']}?token={tok}")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert requests.get(f"{BASE}/files/{ship['pod']['id']}", headers=h("hr")).status_code == 403
    # USD wire with proof (LOG-07)
    pay = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=h("finance"),
                           files={"file": ("wire.pdf", PDF, "application/pdf")},
                           data={"amount": "100.00", "currency": "USD", "bank_reference": "FT123", "invoice_no": "INV-1"}))
    assert pay["amount_minor"] == 10000 and pay["php_equivalent_minor"] > 0 and pay["proof"]["id"]
    detail = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    assert detail["status"] == "delivered"
    kinds = {e["type"] for e in detail["events"]}
    assert {"created", "procurement", "supplier_update", "customer_update", "receipt", "status", "shipping", "payment"} <= kinds
    stock = ok(requests.get(f"{BASE}/inventory/items/{sku_out}", headers=h("purchasing")))
    assert stock["locations"][0]["qty_on_hand"] == 0 and stock["locations"][0]["qty_reserved"] == 0


def test_log03_05_delay_jobs_and_updates():
    assert run_job("delay_check")["status"] == "ok"
    assert run_job("customer_updates")["status"] == "ok"
    orders = ok(requests.get(f"{BASE}/logistics/orders", headers=h("logistics")))["items"]
    assert orders


def test_log_rbac():
    assert requests.get(f"{BASE}/purchasing/orders", headers=h("shipping")).status_code == 403
    assert requests.get(f"{BASE}/logistics/orders", headers=h("hr")).status_code == 403
    r = requests.post(f"{BASE}/logistics/orders/x/payments", headers=h("rep.ph"),
                      files={"file": ("a.pdf", PDF, "application/pdf")}, data={"amount": "1", "bank_reference": "x", "invoice_no": "x"})
    assert r.status_code == 403


def test_qa_contact_must_belong_to_customer():
    other = ok(requests.get(f"{BASE}/customers/CUS-0004", headers=h("admin")))["contacts"]
    foreign = ok(requests.get(f"{BASE}/customers/CUS-0003", headers=h("admin")))["contacts"][0]["id"]
    assert other  # sanity
    r = requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0004", "contact_id": foreign, "lines": [{"sku": "SPR-BELT-TH", "qty": 1}]})
    assert r.status_code == 400


def _short_order(qty=3):
    sku = uniq("RISK")
    add_stock(sku, 1)
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "lines": [{"sku": sku, "qty": qty, "unit_price_minor": 100000}]}))
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    approve_all(q["id"], ["salesmgr", "ceo"])
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    so = ok(requests.post(f"{BASE}/quotations/{q['id']}/accept", headers=h("rep.ph"), json={"customer_po": uniq("PO")}))["sales_order"]
    pr = so["purchase_request_ids"][0]
    ok(requests.post(f"{BASE}/purchasing/requests/{pr}/decide", headers=h("purchasing"), json={"approve": True}))
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"), json={
        "supplier_code": "SUP-0006", "company_id": "JBE-PH", "currency": "PHP", "purchase_request_id": pr,
        "lines": [{"sku": sku, "qty": qty - 1, "unit_price_minor": 1000}]}))
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    approve_all(po["id"], ["purchasing"])
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    return sku, so, po


def test_qa_supplier_push_marks_partly_shipped_order_at_risk_and_keeps_original_commitment():
    sku, so, po = _short_order()
    ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/shipments", headers=h("logistics"), json={"carrier": "LBC"}))
    later = "2030-01-15"
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/supplier-update", headers=h("buyer"),
                     json={"committed_date": later, "note": "Factory delay"}))
    detail = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    assert detail["at_risk"] is True and detail["predicted_date"] == "2030-01-18"
    assert detail["status"] == "partially_shipped"
    upd = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/customer-update", headers=h("logistics")))
    assert "2030-01-18" in upd["body"]
    p = ok(requests.get(f"{BASE}/purchasing/orders/{po['id']}", headers=h("buyer")))
    assert p["committed_date"] == later and p["lines"][0]["committed_date"] != later
    assert p["lines"][0]["revised_date"] == later


def test_qa_foreign_currency_payment_counts_and_dates_validated():
    sku, so, po = _short_order(qty=2)
    pdf = {"file": ("w.pdf", PDF, "application/pdf")}
    bad = requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=h("finance"), files=pdf,
                        data={"amount": "1", "bank_reference": "x", "invoice_no": "x", "received_date": "31/12/2026"})
    assert bad.status_code == 400
    ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/payments", headers=h("finance"), files=pdf,
                     data={"amount": "100", "currency": "USD", "bank_reference": "FT9", "invoice_no": "I-9"}))
    detail = ok(requests.get(f"{BASE}/logistics/orders/{so['id']}", headers=h("logistics")))
    assert detail["paid_minor"] > 200000 and next(m for m in detail["milestones"] if m["key"] == "paid")["done"]


def test_qa_rejected_quote_must_be_edited_before_resubmitting():
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "lines": [{"sku": "SPR-BELT-TH", "qty": 1, "discount_pct": 4}]}))
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    items = ok(requests.get(f"{BASE}/approvals/inbox", headers=h("salesmgr")))["items"]
    apr = next(a for a in items if a["doc_id"] == q["id"])
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h("salesmgr"), json={"approve": False, "comment": "Too low"}))
    assert requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")).status_code == 409
    above = ok(requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"),
                            json={"lines": [{"sku": "SPR-BELT-TH", "qty": 1, "unit_price_minor": 99999999}]}))
    assert above["lines"][0]["discount_pct"] == 0 and above["discount_minor"] == 0 and not above["needs_approval"]
    ok(requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("rep.ph"), json={"reason": "cleanup"}))
