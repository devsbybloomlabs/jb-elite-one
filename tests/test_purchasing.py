"""PUR-01/02/03/05/06: requests, supplier RFQs, POs with approval, receipts and three-way matching."""

import requests

from conftest import BASE
from p1_helpers import approve_all, h, ok, uniq


def _approved_pr(sku, qty=4):
    pr = ok(requests.post(f"{BASE}/purchasing/requests", headers=h("buyer"),
                          json={"company_id": "JBE-PH", "lines": [{"sku": sku, "qty": qty}]}))
    assert pr["status"] == "submitted"
    assert requests.post(f"{BASE}/purchasing/requests/{pr['id']}/decide", headers=h("buyer"),
                         json={"approve": True}).status_code == 403  # officer can't approve
    return ok(requests.post(f"{BASE}/purchasing/requests/{pr['id']}/decide", headers=h("purchasing"), json={"approve": True}))


def test_pur02_rfq_side_by_side_and_award():
    sku = uniq("PUR")
    pr = _approved_pr(sku)
    rfq = ok(requests.post(f"{BASE}/purchasing/rfqs", headers=h("buyer"),
                           json={"purchase_request_id": pr["id"], "supplier_codes": ["SUP-0003", "SUP-0006"]}))
    ok(requests.post(f"{BASE}/purchasing/rfqs/{rfq['id']}/quotes/SUP-0003", headers=h("buyer"),
                     json={"currency": "USD", "lines": [{"sku": sku, "unit_price_minor": 1000, "lead_time_days": 20}]}))
    ok(requests.post(f"{BASE}/purchasing/rfqs/{rfq['id']}/quotes/SUP-0006", headers=h("buyer"),
                     json={"currency": "PHP", "lines": [{"sku": sku, "unit_price_minor": 50000, "lead_time_days": 5}]}))
    cmp_ = ok(requests.get(f"{BASE}/purchasing/rfqs/{rfq['id']}", headers=h("buyer")))
    row = cmp_["comparison"][0]
    assert row["best_price"] == "SUP-0006" and row["fastest"] == "SUP-0006"  # PHP 500 < USD 10 (~PHP 585)
    assert cmp_["recommended"] == "SUP-0006"
    po = ok(requests.post(f"{BASE}/purchasing/rfqs/{rfq['id']}/award", headers=h("buyer"), json={"supplier_code": "SUP-0006"}))
    assert po["status"] == "draft" and po["currency"] == "PHP" and po["lines"][0]["lead_time_days"] == 5


def test_pur01_05_06_po_approval_receipt_and_three_way_match():
    sku = uniq("PUR")
    pr = _approved_pr(sku, qty=10)
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"),
                          json={"supplier_code": "SUP-0006", "company_id": "JBE-PH", "currency": "PHP",
                                "purchase_request_id": pr["id"], "lines": [{"sku": sku, "qty": 10, "unit_price_minor": 100000}]}))
    po = ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/submit", headers=h("buyer")))
    assert po["status"] == "pending_approval"  # PHP 10,000 -> purchasing manager
    approve_all(po["id"], ["purchasing"])
    po = ok(requests.get(f"{BASE}/purchasing/orders/{po['id']}", headers=h("buyer")))
    assert po["status"] == "approved"
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/send", headers=h("buyer")))
    # invoice arrives before goods: flagged
    inv = ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/invoices", headers=h("buyer"),
                           json={"invoice_no": uniq("SI"), "currency": "PHP",
                                 "lines": [{"sku": sku, "qty": 10, "unit_price_minor": 100000}]}))
    assert inv["status"] == "discrepancy"
    gr = ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/receipts", headers=h("buyer"),
                          json={"lines": [{"sku": sku, "qty": 10}]}))
    assert gr["po_status"] == "received"
    po = ok(requests.get(f"{BASE}/purchasing/orders/{po['id']}", headers=h("buyer")))
    assert po["invoices"][0]["status"] == "matched"  # cleared by the receipt
    assert po["lines"][0]["days_late"] is not None and po["days_late"] <= 0
    # an overpriced second invoice is flagged
    bad = ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/invoices", headers=h("buyer"),
                           json={"invoice_no": uniq("SI"), "currency": "PHP",
                                 "lines": [{"sku": sku, "qty": 1, "unit_price_minor": 120000}]}))
    assert bad["status"] == "discrepancy" and len(bad["match"]["issues"]) >= 2
    stock = ok(requests.get(f"{BASE}/inventory/items/{sku}", headers=h("buyer")))
    assert stock["locations"][0]["qty_on_hand"] == 10


def test_pur03_lead_time_tracking():
    perf = ok(requests.get(f"{BASE}/purchasing/suppliers/SUP-0002/performance", headers=h("purchasing")))
    assert perf["count"] > 0 and perf["on_time_pct"] is not None
    lt = ok(requests.get(f"{BASE}/purchasing/lead-times", headers=h("purchasing")))
    assert len(lt["items"]) >= 6


def test_pur_rfq_required_above_limit():
    r = requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"),
                      json={"supplier_code": "SUP-0001", "company_id": "JBE-PH", "currency": "USD",
                            "lines": [{"sku": "TH-5800", "qty": 1, "unit_price_minor": 20_000_000}]})
    assert r.status_code == 409
