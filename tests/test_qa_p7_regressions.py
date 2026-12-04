"""Post-P7 QA regressions owned by the lead: carrier emails (INT-07), the engineer job list (SVC-05) and service
metrics validation (SVC-07)."""

import os
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
TODAY = date.today()
MADE = {"so": [], "ship": []}


@pytest.fixture(scope="module", autouse=True)
def _cleanup():
    yield
    MONGO.ai_reviews.delete_many({"context.shipment_id": {"$in": MADE["ship"]}})
    MONGO.shipments.delete_many({"_id": {"$in": MADE["ship"]}})
    MONGO.sales_orders.delete_many({"_id": {"$in": MADE["so"]}})


def shipment(tracking: str) -> dict:
    cust = MONGO.customers.find_one({"company_id": "JBE-PH", "code": {"$regex": "^CUS-"}})
    so_id, sh_id = f"so_tst_{uuid.uuid4().hex[:12]}", f"shp_tst_{uuid.uuid4().hex[:12]}"
    MADE["so"].append(so_id)
    MADE["ship"].append(sh_id)
    MONGO.sales_orders.insert_one({"_id": so_id, "number": f"SO-TST-{so_id[-6:]}", "company_id": "JBE-PH",
                                   "customer_code": cust["code"], "customer_name": cust["name"], "customer_po": "PO-T",
                                   "status": "partially_shipped", "lines": [{"sku": "SPR-VAC-PAD", "qty": 1, "shipped_qty": 1}],
                                   "events": [], "currency": "PHP", "total_minor": 100,
                                   "committed_date": (TODAY + timedelta(days=2)).isoformat(),
                                   "created_at": datetime.now(timezone.utc), "test": True})
    MONGO.shipments.insert_one({"_id": sh_id, "number": f"SHP-TST-{sh_id[-6:]}", "so_id": so_id,
                                "so_number": f"SO-TST-{so_id[-6:]}", "company_id": "JBE-PH", "customer_name": cust["name"],
                                "carrier": "LBC Express", "mode": "courier", "tracking_no": tracking,
                                "lines": [{"sku": "SPR-VAC-PAD", "qty": 1}],
                                "committed_date": (TODAY + timedelta(days=2)).isoformat(),
                                "dispatched_date": TODAY.isoformat(), "delivered_date": None, "status": "in_transit",
                                "status_history": [], "documents": [], "pod": None, "delayed": False,
                                "created_at": datetime.now(timezone.utc), "test": True})
    return {"id": sh_id, "so_id": so_id}


def parse(ship_id: str, body: str, sender: str = "notify@lbcexpress.com", subject: str = "Shipment update") -> dict:
    return ok(requests.post(f"{BASE}/logistics/shipments/{ship_id}/tracking/parse-email", headers=h("logistics"),
                            json={"from_email": sender, "subject": subject, "body": body}))


def test_qa_int07_carrier_delivered_email_always_goes_to_a_person_with_context():
    tn = f"LBCQ{uuid.uuid4().hex[:6].upper()}"
    s = shipment(tn)
    r = parse(s["id"], f"Tracking number: {tn}\n{TODAY.isoformat()} 14:05 | Calamba | Delivered\n"
                       f"Delivered, signed by M. Reyes\nLBC Express", subject=f"Delivered {tn}")
    assert r["outcome"] == "review"  # known carrier, confident, but a delivery invoices the customer
    assert MONGO.shipments.find_one({"_id": s["id"]})["status"] == "in_transit"
    rv = MONGO.ai_reviews.find_one({"_id": r["review_id"]})
    assert rv["action"] == "carrier_tracking"
    assert "notify@lbcexpress.com" in rv["summary"] and "M. Reyes" in rv["summary"]
    assert rv["context"]["body_preview"] and rv["context"]["link"] == f"/logistics/orders/{s['so_id']}"
    res = ok(requests.post(f"{BASE}/ai/reviews/{r['review_id']}/resolve", headers=h("logistics"), json={"approve": True}))
    assert res["status"] == "approved"
    sh = MONGO.shipments.find_one({"_id": s["id"]})
    assert sh["status"] == "delivered" and sh["pod"]["received_by"] == "M. Reyes"


def test_qa_int07_late_carrier_eta_flags_the_order():
    tn = f"LBCL{uuid.uuid4().hex[:6].upper()}"
    s = shipment(tn)
    late = (TODAY + timedelta(days=6)).isoformat()
    r = parse(s["id"], f"Tracking number: {tn}\n{TODAY.isoformat()} 09:00 | Pasay hub | Departed origin hub\n"
                       f"Estimated delivery: {late}")
    assert r["outcome"] == "applied"
    so = MONGO.sales_orders.find_one({"_id": s["so_id"]})
    assert so["at_risk"] and so["predicted_date"] == late


def test_qa_int07_parse_email_message_must_be_in_scope():
    s = shipment(f"LBCX{uuid.uuid4().hex[:6].upper()}")
    mid = f"msg_tst_{uuid.uuid4().hex[:10]}"
    MONGO.messages.insert_one({"_id": mid, "company_id": "JBE-SG", "from_email": "notify@lbcexpress.com",
                               "subject": "x", "body": "y", "test": True})
    try:  # the PH logistics officer cannot read an SG company's message into a PH shipment
        r = requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/parse-email", headers=h("shipping"),
                          json={"message_id": mid})
        assert r.status_code == 404 and "Message" in r.json()["detail"]
    finally:
        MONGO.messages.delete_one({"_id": mid})


def test_qa_svc05_my_jobs_keeps_urgent_tickets_and_todays_work_first():
    j = ok(requests.get(f"{BASE}/service/me/jobs", headers=h("fse.ph")))
    open_urgent = MONGO.tickets.count_documents({"assigned_to.id": "usr_fse_ph", "priority": {"$in": ["critical", "high"]},
                                                 "status": {"$in": ["open", "triaged", "assigned", "in_progress", "on_hold"]}})
    shown = sum(1 for t in j["tickets"] if t.get("priority") in ("critical", "high"))
    assert shown == min(open_urgent, 200)
    wos = j["work_orders"]
    if wos:
        starts = [w["scheduled_start"][:10] for w in wos]
        past = [d for d in starts if d < (TODAY - timedelta(days=1)).isoformat()]
        if past:  # every upcoming job is listed before any past-due one
            first_past = next(i for i, d in enumerate(starts) if d in past)
            assert all(d in past for d in starts[first_past:])


def test_qa_svc07_reversed_range_says_so():
    r = requests.get(f"{BASE}/service/metrics", headers=h("service"), params={"from": "2026-12-31", "to": "2026-01-01"})
    assert r.status_code == 400 and "start date" in r.json()["detail"]
