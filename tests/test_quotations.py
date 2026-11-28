"""SAL-04..06: automatic quotation, approval of exceptions, follow-ups."""

import requests

from conftest import BASE
from p1_helpers import add_stock, approve_all, h, ok, run_job, uniq

SKU = "SPR-BELT-TH"  # seeded with a PHP and USD list price


def _quote(lines, customer="CUS-0003"):
    return ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={"customer_code": customer, "lines": lines}))


def test_sal04_priced_from_list_with_stock_and_lead_time():
    add_stock(SKU, 3)
    q = _quote([{"sku": SKU, "qty": 1}])
    ln = q["lines"][0]
    assert q["currency"] == "PHP" and ln["price_source"] == "price_list"
    assert ln["unit_price_minor"] == ln["list_price_minor"] and ln["discount_pct"] == 0
    assert ln["reserved_qty"] == 1 and ln["lead_time_days"] == 0
    assert not q["needs_approval"]
    # a quantity beyond stock gets a lead time from the supplier / rulebook
    big = _quote([{"sku": SKU, "qty": 10_000}])
    assert big["lines"][0]["shortfall"] > 0 and big["lines"][0]["lead_time_days"] > 0
    ok(requests.post(f"{BASE}/quotations/{big['id']}/lost", headers=h("rep.ph"), json={"reason": "cleanup"}))
    # USD customer gets the USD list
    usd = _quote([{"sku": SKU, "qty": 1}], customer="CUS-0001")
    assert usd["currency"] == "USD" and usd["lines"][0]["list_price_minor"] == 24000
    for x in (q, usd):
        ok(requests.post(f"{BASE}/quotations/{x['id']}/lost", headers=h("rep.ph"), json={"reason": "cleanup"}))


def test_sal05_discount_needs_approval_before_sending():
    q = _quote([{"sku": SKU, "qty": 1, "discount_pct": 4}])
    assert q["needs_approval"] and q["max_discount_pct"] == 4
    r = requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph"))
    assert r.status_code == 409
    q = ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    assert q["status"] == "pending_approval"
    assert requests.put(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph"),
                        json={"lines": [{"sku": SKU, "qty": 2}]}).status_code == 409
    approve_all(q["id"], ["salesmgr"])  # 4% is within the sales manager's limit
    q = ok(requests.get(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph")))
    assert q["status"] == "approved"
    sent = ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    assert sent["status"] == "sent" and sent["valid_until"]


def test_sal05_pricing_exception_goes_to_ceo():
    sku = uniq("NOPRICE")
    add_stock(sku, 1)
    assert requests.post(f"{BASE}/quotations", headers=h("rep.ph"),
                         json={"customer_code": "CUS-0003", "lines": [{"sku": sku, "qty": 1}]}).status_code == 400
    q = _quote([{"sku": sku, "qty": 1, "unit_price_minor": 50000}])
    assert q["needs_approval"] and q["lines"][0]["pricing_exception"]
    q = ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    apr = ok(requests.get(f"{BASE}/quotations/{q['id']}", headers=h("rep.ph")))["approval"]
    assert [s["role"] for s in apr["steps"]] == ["sales_manager", "ceo"]


def test_sal06_follow_up_job_runs():
    res = run_job("quote_follow_ups")
    assert res["status"] == "ok" and "sent" in res["result"]
