"""INV-01..07: stock, movements, transfers, live reservation and reorder."""

import threading

import requests

from conftest import BASE
from p1_helpers import add_stock, h, ok, run_job, uniq


def test_inv01_04_adjust_transfer_and_movements():
    sku = uniq("SKU")
    add_stock(sku, 10, "MNL-WH1")
    t = ok(requests.post(f"{BASE}/inventory/transfer", headers=h("purchasing"),
                         json={"sku": sku, "from_location": "MNL-WH1", "to_location": "CEB-WH1", "qty": 4}))
    assert t["from"]["qty_on_hand"] == 6 and t["to"]["qty_on_hand"] == 4
    item = ok(requests.get(f"{BASE}/inventory/items/{sku}", headers=h("purchasing")))
    kinds = [m["kind"] for m in item["movements"]]
    assert {"adjustment", "transfer_out", "transfer_in"} <= set(kinds)
    # can't remove more than is free
    r = requests.post(f"{BASE}/inventory/adjust", headers=h("purchasing"),
                      json={"sku": sku, "location": "CEB-WH1", "qty": -9, "reason": "count"})
    assert r.status_code == 409
    # sales can view, not adjust
    assert requests.post(f"{BASE}/inventory/adjust", headers=h("rep.ph"),
                         json={"sku": sku, "location": "MNL-WH1", "qty": 1, "reason": "x"}).status_code == 403


def test_inv07_multi_location_filters():
    items = ok(requests.get(f"{BASE}/inventory/items?country=TH", headers=h("admin")))["items"]
    assert items and all(i["country"] == "TH" for i in items)
    locs = ok(requests.get(f"{BASE}/inventory/locations", headers=h("admin")))["items"]
    assert {"MNL-WH1", "BKK-WH1", "SIN-WH1"} <= {l["id"] for l in locs}


def test_inv02_03_two_quotes_cannot_promise_same_units():
    sku = uniq("SKU")
    add_stock(sku, 5)
    results = []

    def quote():
        r = requests.post(f"{BASE}/quotations", headers=h("rep.ph"),
                          json={"customer_code": "CUS-0003", "lines": [{"sku": sku, "qty": 5, "unit_price_minor": 10000}]})
        results.append(ok(r))

    threads = [threading.Thread(target=quote) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    reserved = sorted(q["lines"][0]["reserved_qty"] for q in results)
    assert sum(reserved) == 5, reserved
    short = [q for q in results if q["lines"][0]["shortfall"]]
    assert short and short[0]["lines"][0]["lead_time_days"] > 0
    av = ok(requests.get(f"{BASE}/inventory/availability/{sku}?company_id=JBE-PH", headers=h("rep.ph")))
    assert av["available"] == 0
    # losing a quote frees its units
    winner = next(q for q in results if q["lines"][0]["reserved_qty"] == 5)
    ok(requests.post(f"{BASE}/quotations/{winner['id']}/lost", headers=h("rep.ph"), json={"reason": "test cleanup"}))
    av = ok(requests.get(f"{BASE}/inventory/availability/{sku}?company_id=JBE-PH", headers=h("rep.ph")))
    assert av["available"] == 5


def test_inv05_06_alerts_and_auto_purchase_request():
    sku = uniq("LOW")
    add_stock(sku, 1)
    alerts = ok(requests.get(f"{BASE}/inventory/alerts", headers=h("purchasing")))
    assert "urgent" in alerts
    res = run_job("reorder_sweep")
    assert res["status"] == "ok"
    # the sweep adds lines to an open reorder request, which can be older than the newest page on a busy dev DB
    reqs = ok(requests.get(f"{BASE}/purchasing/requests?status=submitted,approved&limit=1000", headers=h("purchasing")))["items"]
    assert any(r["source"] == "reorder" for r in reqs)
