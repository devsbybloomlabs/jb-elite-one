"""QA fixes for sales, purchasing and logistics: deal follows a lost quotation, customer/contact/deal edits,
supplier invoice states and payment methods per currency."""

import requests

from conftest import BASE
from p1_helpers import add_stock, approve_all, h, ok, uniq

PDF = b"%PDF-1.4\n%%EOF"


def _deal(customer="CUS-0004"):
    return ok(requests.post(f"{BASE}/opportunities", headers=h("rep.ph"), json={
        "customer_code": customer, "title": f"Deal {uniq()}", "rfq": {"items": [{"sku": "SPR-BELT-TH", "qty": 1}]}}))


def _quote(opp_id, customer="CUS-0004"):
    return ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": customer, "opportunity_id": opp_id, "lines": [{"sku": uniq("QL"), "qty": 1, "unit_price_minor": 1000}]}))


def _stage(opp_id):
    return ok(requests.get(f"{BASE}/opportunities/{opp_id}", headers=h("rep.ph")))["stage"]


def test_sal03_sal04_losing_the_last_open_quotation_loses_the_deal():
    opp = _deal()
    q1, q2 = _quote(opp["id"]), _quote(opp["id"])
    ok(requests.post(f"{BASE}/quotations/{q1['id']}/lost", headers=h("rep.ph"), json={"reason": "Too expensive"}))
    assert _stage(opp["id"]) == "rfq"  # q2 still open
    ok(requests.post(f"{BASE}/quotations/{q2['id']}/lost", headers=h("rep.ph"), json={"reason": "Went with a competitor"}))
    d = ok(requests.get(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph")))
    assert d["stage"] == "lost" and d["lost_reason"] == "Went with a competitor"
    audit = ok(requests.get(f"{BASE}/admin/audit", headers=h("admin"),
                            params={"entity_id": opp["id"], "action": "opportunity.stage"}))["items"]
    assert audit and audit[0]["after"]["stage"] == "lost"


def test_sal03_won_deal_stage_is_locked():
    sku = uniq("WON")
    add_stock(sku, 1)
    opp = _deal("CUS-0003")
    q = ok(requests.post(f"{BASE}/quotations", headers=h("rep.ph"), json={
        "customer_code": "CUS-0003", "opportunity_id": opp["id"], "lines": [{"sku": sku, "qty": 1, "unit_price_minor": 100000}]}))
    ok(requests.post(f"{BASE}/quotations/{q['id']}/request-approval", headers=h("rep.ph")))
    approve_all(q["id"], ["salesmgr", "ceo"])
    ok(requests.post(f"{BASE}/quotations/{q['id']}/send", headers=h("rep.ph")))
    ok(requests.post(f"{BASE}/quotations/{q['id']}/accept", headers=h("rep.ph"), json={"customer_po": uniq("PO")}))
    assert _stage(opp["id"]) == "won"
    r = requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"), json={"stage": "quoted"})
    assert r.status_code == 409
    # an open deal moves freely between lead/rfq/quoted
    other = _deal()
    assert ok(requests.patch(f"{BASE}/opportunities/{other['id']}", headers=h("rep.ph"), json={"stage": "quoted"}))["stage"] == "quoted"


def test_sal01_edit_customer_fields_with_validation_and_audit():
    code = uniq("CUS")
    ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                     json={"code": code, "name": "Edit Me Inc", "company_id": "JBE-PH", "country": "PH"}))
    c = ok(requests.patch(f"{BASE}/customers/{code}", headers=h("salesmgr"), json={
        "name": "Edited Inc", "industry": "Semiconductors", "address": "Cebu", "payment_terms_days": 45,
        "credit_limit": 5_000_000, "currency": "USD", "account_owner_email": "Rep.PH@jbelite.demo"}))
    assert c["name"] == "Edited Inc" and c["payment_terms_days"] == 45 and c["account_owner_email"] == "rep.ph@jbelite.demo"
    assert requests.patch(f"{BASE}/customers/{code}", headers=h("salesmgr"), json={"currency": "EUR"}).status_code == 400
    assert requests.patch(f"{BASE}/customers/{code}", headers=h("salesmgr"), json={"credit_limit": -1}).status_code == 422
    assert requests.patch(f"{BASE}/customers/{code}", headers=h("salesmgr"), json={"account_owner_email": "nope"}).status_code == 422
    assert requests.patch(f"{BASE}/customers/{code}", headers=h("shipping"), json={"name": "Nope"}).status_code == 403
    audit = ok(requests.get(f"{BASE}/admin/audit", headers=h("admin"),
                            params={"entity_id": code, "action": "customer.updated"}))["items"]
    assert audit


def test_sal01_deactivated_contact_is_skipped_on_quotes():
    code = uniq("CUS")
    ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                     json={"code": code, "name": "Contacts Co", "company_id": "JBE-PH", "country": "PH"}))
    a = ok(requests.post(f"{BASE}/customers/{code}/contacts", headers=h("salesmgr"),
                         json={"name": "Old Primary", "email": "old@example.com", "is_primary": True}))
    b = ok(requests.post(f"{BASE}/customers/{code}/contacts", headers=h("salesmgr"),
                         json={"name": "New Buyer", "email": "new@example.com"}))
    edited = ok(requests.patch(f"{BASE}/contacts/{b['id']}", headers=h("salesmgr"), json={"title": "Buyer", "phone": "+63 2 1234"}))
    assert edited["title"] == "Buyer"
    off = ok(requests.patch(f"{BASE}/contacts/{a['id']}", headers=h("salesmgr"), json={"active": False}))
    assert off["active"] is False and off["is_primary"] is False
    assert requests.patch(f"{BASE}/contacts/{a['id']}", headers=h("salesmgr"), json={"is_primary": True}).status_code == 409
    q = ok(requests.post(f"{BASE}/quotations", headers=h("salesmgr"), json={
        "customer_code": code, "lines": [{"sku": uniq("CQ"), "qty": 1, "unit_price_minor": 1000}]}))
    assert q["contact"]["id"] == b["id"]
    r = requests.post(f"{BASE}/quotations", headers=h("salesmgr"), json={
        "customer_code": code, "contact_id": a["id"], "lines": [{"sku": uniq("CQ"), "qty": 1, "unit_price_minor": 1000}]})
    assert r.status_code == 400
    ok(requests.post(f"{BASE}/quotations/{q['id']}/lost", headers=h("salesmgr"), json={"reason": "test cleanup"}))


def test_sal02_edit_installed_equipment():
    code = uniq("CUS")
    ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                     json={"code": code, "name": "Equip Edit Co", "company_id": "JBE-PH", "country": "PH"}))
    e = ok(requests.post(f"{BASE}/customers/{code}/equipment", headers=h("salesmgr"),
                         json={"serial_no": uniq("SN"), "model": "TH-3200"}))
    e2 = ok(requests.patch(f"{BASE}/equipment/{e['id']}", headers=h("salesmgr"),
                           json={"site": "Line 4", "replacement_date": "2027-06-30"}))
    assert e2["site"] == "Line 4" and e2["replacement_date"] == "2027-06-30"


