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


# OPS-6: an email quoting the shipment's own tracking number is read as that shipment
def test_ops6_carrier_email_with_own_number_is_not_a_mismatch():
    from datetime import datetime, timezone
    import uuid
    from test_machine_ai import MONGO, new_shipment
    tn = f"LBC-77{uuid.uuid4().int % 10**7:07d}"
    s = new_shipment(tn, 0)
    try:
        _ops6_checks(s, tn)
    finally:  # the test's own throwaway order and shipment (later customer tests would pick the open order up)
        MONGO.ai_reviews.delete_many({"context.kind": "carrier_email", "context.shipment_id": s["id"]})
        MONGO.shipments.delete_one({"_id": s["id"], "test": True})
        MONGO.sales_orders.delete_one({"_id": s["so_id"], "test": True})


def _ops6_checks(s, tn):
    from datetime import datetime, timezone
    r = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/parse-email", headers=h("logistics"),
                         json={"from_email": "notify@lbcexpress.com", "subject": f"Tracking update for {tn}",
                               "body": f"Hello,\nYour parcel {tn} is in transit to the Laguna hub.\nLBC Express"}))
    assert r["outcome"] != "mismatch", r
    assert r["parsed"]["tracking_no"] == tn
    # OPS-16: a refresh never shows a scan later than now
    t = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/refresh", headers=h("logistics")))
    now = datetime.now(timezone.utc).isoformat()
    assert t["events"] and all(e["at"] <= now for e in t["events"])
    # the email about another shipment still is
    other = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/parse-email", headers=h("logistics"),
                             json={"from_email": "notify@lbcexpress.com", "subject": "Tracking update",
                                   "body": "Tracking number: ZZZ00000001 delivered"}))
    assert other["outcome"] == "mismatch"


def test_ops16_timeline_lines_use_day_words():
    from app.modules.logistics.orders import day_words
    assert day_words("carrier ETA 2026-12-14 is after the committed 2026-12-13") == \
        "carrier ETA Dec 14, 2026 is after the committed Dec 13, 2026"


# OPS-11: a row with no reorder point and no safety stock (capital equipment, one-off stock) raises no alert
def test_ops11_no_reorder_policy_means_no_alert():
    from app.modules.inventory.stock import tier
    assert tier({"qty_on_hand": 0, "qty_reserved": 0, "reorder_point": 0, "safety_stock": 0}) is None
    assert tier({"qty_on_hand": 0, "reorder_point": 3, "safety_stock": 1}) == "urgent"
    assert tier({"qty_on_hand": 3, "reorder_point": 3, "safety_stock": 1}) == "standard"
    assert tier({"qty_on_hand": 1, "reorder_point": 0, "safety_stock": 2}) == "urgent"
    sku = uniq("OPSNORP")
    add_stock(sku, 1)  # a new row has reorder point 0
    alerts = ok(requests.get(f"{BASE}/inventory/alerts", headers=h("purchasing")))["items"]
    assert sku not in {a["sku"] for a in alerts}


# OPS-12: a vacuum fault on a TH-5800 needs handler work, not thermal chuck repair
def test_ops12_vacuum_fault_skill():
    from app.modules.service.dispatch import required_skill
    assert required_skill("Test handler TH-5800", "Vacuum error on pick head") == "Test handler calibration"
    assert required_skill("Test handler TH-5800", "Chuck temperature drifts") == "Thermal chuck repair"
    assert required_skill("Test handler TH-5800", "") == "Thermal chuck repair"


# OPS-13: a full queue ranks an engineer lower and says Busy; only leave or absence makes them unavailable
def test_ops13_busy_engineer_is_still_available():
    from test_service import new_customer, new_ticket, status
    code, serial = new_customer()
    t = new_ticket(code, serial)
    d = ok(requests.get(f"{BASE}/service/tickets/{t['id']}/dispatch", headers=h("service")))
    for c in d["candidates"]:
        assert c["available"] == (not c["on_leave"] and c["status"] != "absent"), c
        if c["at_limit"]:
            assert any(r.startswith("Busy:") for r in c["reasons"])
    present = [c for c in d["candidates"] if c["available"]]
    if present:  # the best present engineer is assigned without an override reason
        top = present[0]
        assert not top["at_limit"] or all(c["at_limit"] for c in present)
        ok(requests.post(f"{BASE}/service/tickets/{t['id']}/assign", headers=h("service"), json={"engineer_id": top["user_id"]}))
    status(t["id"], "cancelled")


# OPS-14: a critical ticket 40 minutes from its response deadline is at risk, not green
def test_ops14_sla_at_risk_within_the_minutes_before():
    from datetime import datetime, timedelta, timezone
    from app.modules.service.sla import clock, warn_of
    at = datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)
    t = {"created_at": at - timedelta(minutes=80), "status": "assigned"}
    sla = {"response_due_at": at + timedelta(minutes=40), "resolution_due_at": at + timedelta(hours=22)}
    assert clock(t, sla, at, 75, 0)["windows"]["response"]["state"] == "ok"  # 67% used, minutes check off
    assert clock(t, sla, at, *warn_of({"warn_at_pct": 75}))["windows"]["response"]["state"] == "at_risk"
    assert clock(t, sla, at, 75, 30)["windows"]["response"]["state"] == "ok"
    rule = ok(requests.get(f"{BASE}/admin/rules/service_sla", headers=h("admin")))
    assert rule["value"]["warn_minutes_before"] >= 0


# OPS-19: a submitted purchase request waits in the Sign-off Desk; deciding it in either place decides it once
def test_ops19_purchase_request_reaches_the_signoff_desk():
    sku = uniq("OPSSIGN")
    pr = ok(requests.post(f"{BASE}/purchasing/requests", headers=h("buyer"),
                          json={"company_id": "JBE-PH", "lines": [{"sku": sku, "qty": 3}]}))
    assert pr["status"] == "submitted" and pr["approval_id"]
    inbox = ok(requests.get(f"{BASE}/approvals/inbox", headers=h("purchasing")))["items"]
    apr = next(a for a in inbox if a["doc_id"] == pr["id"])
    assert apr["doc_type"] == "purchase_request" and sku in apr["title"]
    assert requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h("buyer"), json={"approve": True}).status_code == 403
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h("purchasing"), json={"approve": True}))
    got = ok(requests.get(f"{BASE}/purchasing/requests/{pr['id']}", headers=h("purchasing")))
    assert got["status"] == "approved" and got["approval"]["status"] == "approved"
    # the request page cannot approve it a second time
    assert requests.post(f"{BASE}/purchasing/requests/{pr['id']}/decide", headers=h("purchasing"),
                         json={"approve": True}).status_code == 409


def test_ops19_deciding_on_the_request_page_closes_the_signoff():
    pr = ok(requests.post(f"{BASE}/purchasing/requests", headers=h("buyer"),
                          json={"company_id": "JBE-PH", "lines": [{"sku": uniq("OPSREJ"), "qty": 1}]}))
    assert requests.post(f"{BASE}/purchasing/requests/{pr['id']}/decide", headers=h("purchasing"),
                         json={"approve": False}).status_code == 400  # a reason is needed
    d = ok(requests.post(f"{BASE}/purchasing/requests/{pr['id']}/decide", headers=h("purchasing"),
                         json={"approve": False, "comment": "Not needed this quarter"}))
    assert d["status"] == "rejected" and d["decision_comment"] == "Not needed this quarter"
    apr = ok(requests.get(f"{BASE}/approvals/{pr['approval_id']}", headers=h("purchasing")))
    assert apr["status"] == "rejected"
    inbox = ok(requests.get(f"{BASE}/approvals/inbox", headers=h("purchasing")))["items"]
    assert pr["id"] not in {a["doc_id"] for a in inbox}


def test_ops19_head_raising_a_request_needs_no_signoff():
    pr = ok(requests.post(f"{BASE}/purchasing/requests", headers=h("purchasing"),
                          json={"company_id": "JBE-PH", "lines": [{"sku": uniq("OPSHEAD"), "qty": 1}]}))
    assert pr["status"] == "approved" and not pr["approval_id"]
