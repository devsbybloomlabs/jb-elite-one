import pytest
import requests

from conftest import BASE, headers_for


@pytest.fixture(scope="module")
def qa():
    return headers_for("qa@jbelite.demo")


@pytest.fixture(scope="module")
def fin():
    return headers_for("finance@jbelite.demo")


@pytest.fixture(scope="module")
def salesmgr():
    return headers_for("salesmgr@jbelite.demo")


def roles(chain):
    return [s["role"] for s in chain["steps"]]


def test_expense_chain_grows_with_amount(qa):
    small = requests.post(f"{BASE}/approvals/preview", headers=qa, json={"doc_type": "expense", "amount_minor": 500_000}).json()
    assert roles(small) == ["sales_manager"]  # qa is in Sales; dept head approves up to 10k PHP
    mid = requests.post(f"{BASE}/approvals/preview", headers=qa, json={"doc_type": "expense", "amount_minor": 5_000_000}).json()
    assert roles(mid) == ["sales_manager", "finance_manager"]
    usd = requests.post(f"{BASE}/approvals/preview", headers=qa,
                        json={"doc_type": "expense", "amount_minor": 500_000, "currency": "USD"}).json()
    assert roles(usd) == ["sales_manager", "finance_manager", "ceo"]  # 5,000 USD is ~290k PHP
    assert usd["basis"]["rate_date"]


def test_discount_by_percent(qa):
    r = requests.post(f"{BASE}/approvals/preview", headers=qa, json={"doc_type": "discount", "pct": 12}).json()
    assert roles(r) == ["sales_manager", "ceo"]


def test_two_step_flow(qa, fin, salesmgr):
    a = requests.post(f"{BASE}/approvals", headers=qa,
                      json={"doc_type": "expense", "title": "Client dinner", "amount_minor": 2_500_000, "reason": "Q4 review"}).json()
    assert a["status"] == "pending" and a["current"] == 0
    # own request / wrong role are refused
    assert requests.post(f"{BASE}/approvals/{a['id']}/decide", headers=fin, json={"approve": True}).status_code == 403
    assert any(i["id"] == a["id"] for i in requests.get(f"{BASE}/approvals/inbox", headers=salesmgr).json()["items"])
    r = requests.post(f"{BASE}/approvals/{a['id']}/decide", headers=salesmgr, json={"approve": True})
    assert r.json()["current"] == 1
    assert requests.post(f"{BASE}/approvals/{a['id']}/decide", headers=fin, json={"approve": False}).status_code == 400
    r = requests.post(f"{BASE}/approvals/{a['id']}/decide", headers=fin, json={"approve": True, "comment": "ok"})
    assert r.json()["status"] == "approved"
    assert requests.post(f"{BASE}/approvals/{a['id']}/decide", headers=fin, json={"approve": True}).status_code == 409


def test_rule_validation_and_versioning(admin):
    rule = requests.get(f"{BASE}/admin/rules/authority_matrix", headers=admin).json()
    assert rule["placeholder"] is True
    bad = {**rule["value"], "payment": [{"up_to": 5, "approver_role": "ceo"}]}
    assert requests.put(f"{BASE}/admin/rules/authority_matrix", headers=admin, json={"value": bad}).status_code == 400
    r = requests.put(f"{BASE}/admin/rules/authority_matrix", headers=admin, json={"value": rule["value"], "reason": "test"})
    assert r.status_code == 200 and r.json()["version"] == rule["version"] + 1
    hist = requests.get(f"{BASE}/admin/rules/authority_matrix", headers=admin).json()["history"]
    assert hist[0]["version"] == rule["version"]
