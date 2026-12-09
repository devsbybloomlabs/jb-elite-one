"""QA 2026-12-10 operations and service findings (OPS-*): regressions."""

import requests

from conftest import BASE
from p1_helpers import add_stock, h, ok, uniq


# OPS-1 / OPS-2: buyers and engineers pick parts from the inventory part list, not the sales catalog
def test_ops1_ops2_part_picker_open_to_operations_without_sales_prices():
    sku = uniq("OPSPART")
    add_stock(sku, 3, "MNL-WH1")
    for who in ("buyer", "purchasing", "fse.ph", "service", "logistics", "shipping"):
        rows = ok(requests.get(f"{BASE}/inventory/parts", headers=h(who), params={"q": sku}))["items"]
        assert [r["sku"] for r in rows] == [sku], who
        assert "list_price_minor" not in rows[0]
    # the sales catalog (with list prices) stays sales only
    assert requests.get(f"{BASE}/catalog", headers=h("buyer")).status_code == 403
    assert requests.get(f"{BASE}/catalog", headers=h("fse.ph")).status_code == 403
    # an engineer scoped to Thailand cannot ask for another company's availability
    assert requests.get(f"{BASE}/inventory/parts", headers=h("fse.th"), params={"company_id": "JBE-PH"}).status_code == 403


def test_ops1_buyer_raises_a_purchase_request_with_a_picked_part():
    sku = uniq("OPSPR")
    add_stock(sku, 1, "MNL-WH1")
    part = ok(requests.get(f"{BASE}/inventory/parts", headers=h("buyer"), params={"q": sku, "company_id": "JBE-PH"}))["items"][0]
    pr = ok(requests.post(f"{BASE}/purchasing/requests", headers=h("buyer"),
                          json={"company_id": "JBE-PH", "lines": [{"sku": part["sku"], "qty": 2}]}))
    assert pr["lines"][0]["sku"] == sku
