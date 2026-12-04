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
    assert requests.put(f"{BASE}/admin/rules/authority_matrix", headers=admin, json={"value": bad, "reason": "test"}).status_code == 400
    r = requests.put(f"{BASE}/admin/rules/authority_matrix", headers=admin, json={"value": rule["value"], "reason": "test"})
    assert r.status_code == 200 and r.json()["version"] == rule["version"] + 1
    hist = requests.get(f"{BASE}/admin/rules/authority_matrix", headers=admin).json()["history"]
    assert hist[0]["version"] == rule["version"]


def _pending_for(doc_id: str, who: dict) -> dict:
    items = requests.get(f"{BASE}/approvals/inbox", headers=who).json()["items"]
    return next(a for a in items if a["doc_id"] == doc_id)


def test_concurrent_decisions_on_one_step_only_one_wins(qa, salesmgr):
    from concurrent.futures import ThreadPoolExecutor

    from test_expenses import new_claim, submit, tag
    c = new_claim("qa", f"Race {tag()}", 15_000)
    submit("qa", c["id"])
    apr = _pending_for(c["id"], salesmgr)
    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(lambda _: requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=salesmgr,
                                                        json={"approve": True}).status_code, range(4)))
    # losers either lose the race (409) or arrive after the step moved on to another role (403)
    assert codes.count(200) == 1 and all(c in (403, 409) for c in codes if c != 200)
    steps = requests.get(f"{BASE}/approvals/{apr['id']}", headers=salesmgr).json()["steps"]
    assert sum(1 for s in steps if s["status"] == "approved") == 1


def test_managers_own_request_skips_their_own_step(salesmgr):
    from test_expenses import new_claim, submit, tag
    c = new_claim("salesmgr", f"Own {tag()}", 15_000)
    submit("salesmgr", c["id"])
    ceo = headers_for("ceo@jbelite.demo")
    apr = _pending_for(c["id"], ceo)
    assert "sales_manager" not in roles(apr) and roles(apr)[-1] == "ceo"


def test_free_standing_request_cannot_bind_to_a_handled_document(qa):
    r = requests.post(f"{BASE}/approvals", headers=qa, json={"doc_type": "payroll", "doc_id": "pay_anything",
                                                             "amount_minor": 100, "title": "sneaky"})
    assert r.status_code == 400
