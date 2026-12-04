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

