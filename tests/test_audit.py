import requests

from conftest import BASE, login


def test_login_is_audited(admin):
    login("qa@jbelite.demo")
    r = requests.get(f"{BASE}/admin/audit", headers=admin, params={"action": "auth.login", "limit": 5})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items and items[0]["actor"]["name"]
    assert any(i["entity_id"] == "usr_qa" for i in items)


def test_mutating_requests_recorded(admin):
    requests.post(f"{BASE}/auth/login", json={"email": "nobody@x.com", "password": "x"})
    r = requests.get(f"{BASE}/admin/audit", headers=admin, params={"kind": "request", "limit": 5})
    assert any(i["action"] == "POST /api/auth/login" for i in r.json()["items"])


def test_diff():
    from app.core.audit import diff

    assert diff({"a": 1, "b": 2}, {"a": 1, "b": 3, "c": 4}) == {"b": {"from": 2, "to": 3}, "c": {"from": None, "to": 4}}
