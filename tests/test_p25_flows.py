"""P25 second audit: user-flow fixes."""
import uuid

import requests

from conftest import BASE, headers_for


def _admin():
    return headers_for("admin@jbelite.demo")


def test_flow2_1_employee_links_to_login_by_email_and_by_hand():
    admin, hr = _admin(), headers_for("hr@jbelite.demo")
    # employee first, login second: the new login is linked to the record
    email = f"p25-link-{uuid.uuid4().hex[:6]}@jbelite.demo"
    emp = requests.post(f"{BASE}/hr/employees", headers=hr, json={"name": "P25 Link", "email": email, "company_id": "JBE-PH",
                                                                   "department": "Sales"})
    assert emp.status_code == 200, emp.text
    assert not emp.json().get("user")
    u = requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email, "name": "P25 Link", "role_ids": ["staff"]})
    assert u.status_code == 200, u.text
    got = requests.get(f"{BASE}/hr/employees/{emp.json()['id']}", headers=hr).json()
    assert (got.get("user") or {}).get("email") == email

    # login first, employee second: linked on create
    email2 = f"p25-link2-{uuid.uuid4().hex[:6]}@jbelite.demo"
    requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email2, "name": "P25 Link2", "role_ids": ["staff"]})
    emp2 = requests.post(f"{BASE}/hr/employees", headers=hr, json={"name": "P25 Link2", "email": email2, "company_id": "JBE-PH",
                                                                    "department": "Sales"}).json()
    got2 = requests.get(f"{BASE}/hr/employees/{emp2['id']}", headers=hr).json()
    assert (got2.get("user") or {}).get("email") == email2

    # by hand
    email3 = f"p25-link3-{uuid.uuid4().hex[:6]}@jbelite.demo"
    emp3 = requests.post(f"{BASE}/hr/employees", headers=hr, json={"name": "P25 Link3", "company_id": "JBE-PH",
                                                                    "department": "Sales"}).json()
    assert requests.post(f"{BASE}/hr/employees/{emp3['id']}/link-login", headers=hr, json={"email": email3}).status_code == 404
    requests.post(f"{BASE}/admin/users", headers=admin, json={"email": email3, "name": "P25 Link3", "role_ids": ["staff"]})
    r = requests.post(f"{BASE}/hr/employees/{emp3['id']}/link-login", headers=hr, json={"email": email3})
    assert r.status_code == 200, r.text
    assert requests.get(f"{BASE}/hr/employees/{emp3['id']}", headers=hr).json()["user"]["email"] == email3


def test_flow2_4_rejected_claim_reopens_as_a_draft():
    from test_expenses import new_claim, submit, tag
    c = new_claim("qa", f"P25 reopen {tag()}", 15_000)
    s = submit("qa", c["id"])
    qa = headers_for("qa@jbelite.demo")
    aid = s.get("approval_id") or requests.get(f"{BASE}/expenses/claims/{c['id']}", headers=qa).json().get("approval_id")
    r = requests.post(f"{BASE}/approvals/{aid}/decide", headers=_admin(), json={"approve": False, "comment": "Wrong receipt"})
    assert r.status_code == 200, r.text
    assert requests.get(f"{BASE}/expenses/claims/{c['id']}", headers=qa).json()["status"] == "rejected"
    re = requests.post(f"{BASE}/expenses/claims/{c['id']}/withdraw", headers=qa)
    assert re.status_code == 200 and re.json()["status"] == "draft", re.text


def test_flow2_5_approved_leave_can_be_cancelled_before_it_starts_and_by_hr():
    from datetime import timedelta
    from test_hr import MONGO, TODAY, approve_all, new_person, next_weekday, ok
    emp, me = new_person()
    start = next_weekday(TODAY + timedelta(days=25))
    req = ok(requests.post(f"{BASE}/hr/me/leave", headers=me, json={"type": "vacation", "start": start.isoformat(),
                                                                    "end": start.isoformat(), "reason": "Trip"}))
    approve_all(req["id"], ["salesmgr", "hr"])
    assert MONGO.attendance.find_one({"employee_id": emp["id"], "date": start.isoformat()})["status"] == "leave"
    done = ok(requests.post(f"{BASE}/hr/me/leave/{req['id']}/cancel", headers=me))
    assert done["status"] == "cancelled"
    assert not MONGO.attendance.find_one({"employee_id": emp["id"], "date": start.isoformat(), "status": "leave"})
    # HR cancels another approved one
    start2 = next_weekday(start + timedelta(days=3))
    req2 = ok(requests.post(f"{BASE}/hr/me/leave", headers=me, json={"type": "vacation", "start": start2.isoformat(),
                                                                     "end": start2.isoformat(), "reason": "Trip 2"}))
    approve_all(req2["id"], ["salesmgr", "hr"])
    assert ok(requests.post(f"{BASE}/hr/leave/{req2['id']}/cancel", headers=headers_for("hr@jbelite.demo")))["status"] == "cancelled"


def test_flow2_8_itinerary_visit_and_field_visit_stay_in_step():
    from test_hr import MONGO, new_person
    from test_p23_itinerary import add, cust_code
    from p1_helpers import ok
    emp, hd = new_person(roles=("sales_rep",))
    d = ok(requests.get(f"{BASE}/itinerary", headers=hd))["today"]
    visit = ok(add(hd, date=d, kind="visit", customer_code=cust_code(), start="16:00"))
    vid = visit["visit_id"]
    # skipping the row cancels the visit (no more reminders); putting it back restores it
    ok(requests.post(f"{BASE}/itinerary/{visit['id']}/status", headers=hd, json={"status": "skipped"}))
    assert MONGO.visits.find_one({"_id": vid})["status"] == "cancelled"
    ok(requests.post(f"{BASE}/itinerary/{visit['id']}/status", headers=hd, json={"status": "planned"}))
    assert MONGO.visits.find_one({"_id": vid})["status"] == "planned"
    # moving it re-arms the reminder
    MONGO.visits.update_one({"_id": vid}, {"$set": {"reminded_at": MONGO.visits.find_one({"_id": vid})["planned_at"]}})
    ok(requests.patch(f"{BASE}/itinerary/{visit['id']}", headers=hd, json={"start": "17:00"}))
    assert MONGO.visits.find_one({"_id": vid}).get("reminded_at") is None
    # cancelling the visit in Fieldwork cancels the row
    r = requests.post(f"{BASE}/field/visits/{vid}/cancel", headers=hd, json={"reason": "Customer closed"})
    assert r.status_code == 200, r.text
    assert MONGO.itinerary.find_one({"_id": visit["id"]})["status"] == "cancelled"


def test_flow2_9_tasks_only_for_people_who_can_open_them():
    hr_id = requests.get(f"{BASE}/auth/me", headers=headers_for("hr@jbelite.demo")).json()["user"]["id"]
    r = requests.post(f"{BASE}/comms/tasks", headers=headers_for("rep.ph@jbelite.demo"),
                      json={"title": "P25 for HR", "assignee_id": hr_id})
    assert r.status_code == 422, r.text  # the seeded HR officer role has no The Desk access
    eod = requests.get(f"{BASE}/itinerary/eod", headers=headers_for("hr@jbelite.demo")).json()
    assert "tasks" not in {i["key"] for i in eod["items"]}


def test_flow2_3_cancelled_rfq_and_po_put_the_request_back_to_approved():
    from p1_helpers import h, ok, uniq
    from test_purchasing import _approved_pr
    sku = uniq("P25")
    pr = _approved_pr(sku)
    rfq = ok(requests.post(f"{BASE}/purchasing/rfqs", headers=h("buyer"),
                           json={"purchase_request_id": pr["id"], "supplier_codes": ["SUP-0003"]}))
    assert requests.post(f"{BASE}/purchasing/rfqs/{rfq['id']}/cancel", headers=h("buyer"), json={"comment": ""}).status_code == 400
    ok(requests.post(f"{BASE}/purchasing/rfqs/{rfq['id']}/cancel", headers=h("buyer"), json={"comment": "All declined"}))
    assert ok(requests.get(f"{BASE}/purchasing/requests/{pr['id']}", headers=h("buyer")))["status"] == "approved"
    po = ok(requests.post(f"{BASE}/purchasing/orders", headers=h("buyer"),
                          json={"supplier_code": "SUP-0006", "company_id": "JBE-PH", "currency": "PHP",
                                "purchase_request_id": pr["id"], "lines": [{"sku": sku, "qty": 4, "unit_price_minor": 1000}]}))
    assert ok(requests.get(f"{BASE}/purchasing/requests/{pr['id']}", headers=h("buyer")))["status"] == "ordered"
    ok(requests.post(f"{BASE}/purchasing/orders/{po['id']}/cancel", headers=h("purchasing"), json={"approve": False, "comment": "Wrong supplier"}))
    assert ok(requests.get(f"{BASE}/purchasing/requests/{pr['id']}", headers=h("buyer")))["status"] == "approved"


def test_flow2_2_sales_order_cancel_releases_stock_and_cancels_its_request():
    from p1_helpers import add_stock, approve_all, h, ok, uniq
    sku = uniq("P25SO")
    add_stock(sku, 1)
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "lines": [{"sku": sku, "qty": 3, "unit_price_minor": 100000}]}))
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    approve_all(q["id"], ["salesmgr", "ceo"])
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    so = ok(requests.post(f"{BASE}/quotations/{q['id']}/accept", headers=h("rep.ph"), json={"customer_po": uniq("PO")}))["sales_order"]
    pr = so["purchase_request_ids"][0]
    assert requests.post(f"{BASE}/logistics/orders/{so['id']}/cancel", headers=h("rep.ph"), json={"reason": "Wrong PO"}).status_code == 403
    done = ok(requests.post(f"{BASE}/logistics/orders/{so['id']}/cancel", headers=h("logistics"), json={"reason": "Customer cancelled"}))
    assert done["status"] == "cancelled"
    assert ok(requests.get(f"{BASE}/purchasing/requests/{pr}", headers=h("buyer")))["status"] == "cancelled"
    inv = ok(requests.get(f"{BASE}/inventory/availability/{sku}", headers=h("purchasing")))
    assert sum(x["reserved"] for x in inv["locations"]) == 0, inv
    assert requests.post(f"{BASE}/logistics/orders/{so['id']}/cancel", headers=h("logistics"), json={"reason": "Again"}).status_code == 409


def test_flow2_11_portal_ticket_conversation():
    r = requests.post(f"{BASE}/portal/demo-login", json={"email": "portal.engineer@cus-0003.example"})
    if r.status_code != 200:
        import pytest
        pytest.skip("portal demo login off")
    ph = {"Authorization": f"Bearer {r.json()['access_token']}"}
    t = requests.post(f"{BASE}/portal/tickets", headers=ph, json={"subject": "P25 conveyor noise", "description": "Rattles"})
    if t.status_code == 403:
        import pytest
        pytest.skip("tickets section hidden for this portal role")
    assert t.status_code == 200, t.text
    tid = t.json()["id"]
    d = requests.post(f"{BASE}/portal/tickets/{tid}/replies", headers=ph, json={"text": "It started after the belt change"})
    assert d.status_code == 200, d.text
    assert d.json()["messages"][-1]["from_customer"] is True
    svc = headers_for("service@jbelite.demo")
    requests.post(f"{BASE}/service/tickets/{tid}/notes", headers=svc, json={"text": "Internal: check belt tension"})
    requests.post(f"{BASE}/service/tickets/{tid}/notes", headers=svc, json={"text": "We'll visit Thursday", "public": True})
    msgs = requests.get(f"{BASE}/portal/tickets/{tid}", headers=ph).json()["messages"]
    texts = [m["text"] for m in msgs]
    assert "We'll visit Thursday" in texts and "Internal: check belt tension" not in texts
