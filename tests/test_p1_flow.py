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
    tok = h("logistics")["Authorization"].split()[1]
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
