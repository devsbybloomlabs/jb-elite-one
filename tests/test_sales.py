"""SAL-01..03: customers, contacts, installed equipment and the pipeline."""

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq


def test_sal01_customer_contacts_and_scope():
    code = uniq("CUS")
    c = ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                         json={"code": code, "name": "Test Customer Inc", "company_id": "JBE-PH", "country": "PH", "currency": "USD"}))
    assert c["code"] == code
    ok(requests.post(f"{BASE}/customers/{code}/contacts", headers=h("salesmgr"),
                     json={"name": "Dana Decider", "email": "dana@example.com", "decision_maker": True, "is_primary": True}))
    detail = ok(requests.get(f"{BASE}/customers/{code}", headers=h("salesmgr")))
    assert detail["contacts"][0]["decision_maker"] is True
    # a Thailand rep can't see a Philippines customer
    assert requests.get(f"{BASE}/customers/{code}", headers=h("rep.th")).status_code == 404
    # logistics can't create customers
    r = requests.post(f"{BASE}/customers", headers=h("shipping"),
                      json={"name": "Nope", "company_id": "JBE-PH", "country": "PH"})
    assert r.status_code == 403
    # duplicate code rejected
    r = requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                      json={"code": code, "name": "Dup", "company_id": "JBE-PH", "country": "PH"})
    assert r.status_code == 409


def test_sal02_installed_equipment_and_due_list():
    code = uniq("CUS")
    ok(requests.post(f"{BASE}/customers", headers=h("salesmgr"),
                     json={"code": code, "name": "Equipment Co", "company_id": "JBE-PH", "country": "PH"}))
    serial = uniq("SN")
    e = ok(requests.post(f"{BASE}/customers/{code}/equipment", headers=h("salesmgr"),
                         json={"serial_no": serial, "model": "Test handler TH-3200", "install_date": "2021-01-10",
                               "installer": "JB Elite field team", "replacement_date": "2026-12-31"}))
    assert e["installer"] == "JB Elite field team"
    due = ok(requests.get(f"{BASE}/equipment/due?within_days=400", headers=h("salesmgr")))
    assert any(x["serial_no"] == serial for x in due["items"])


def test_sal03_pipeline_board_and_stage_rules():
    opp = ok(requests.post(f"{BASE}/opportunities", headers=h("rep.ph"),
                           json={"customer_code": "CUS-0004", "title": "Pipeline test", "rfq": {"items": [{"sku": "SPR-BELT-TH", "qty": 2}]}}))
    assert opp["stage"] == "rfq" and opp["number"].startswith("OPP-PH-")
    board = ok(requests.get(f"{BASE}/opportunities/board", headers=h("rep.ph")))
    assert [c["key"] for c in board["columns"]] == ["lead", "rfq", "quoted", "won", "lost"]
    # won only through a customer PO; lost needs a reason
    assert requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"), json={"stage": "won"}).status_code == 400
    assert requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"), json={"stage": "lost"}).status_code == 400
    lost = ok(requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"),
                             json={"stage": "lost", "lost_reason": "Budget frozen"}))
    assert lost["stage"] == "lost"
