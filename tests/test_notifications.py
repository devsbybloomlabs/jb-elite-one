import requests

from conftest import BASE, headers_for


def test_broadcast_reaches_role_and_mark_read(admin):
    qa = headers_for("qa@jbelite.demo")
    requests.post(f"{BASE}/notifications/read-all", headers=qa)
    r = requests.post(f"{BASE}/notifications/broadcast", headers=admin,
                      json={"title": "System maintenance tonight", "tier": "urgent", "roles": ["staff"]})
    assert r.status_code == 200 and r.json()["sent"] >= 1
    count = requests.get(f"{BASE}/notifications/unread-count", headers=qa).json()
    assert count["urgent"] >= 1
    items = requests.get(f"{BASE}/notifications", headers=qa, params={"unread": True}).json()["items"]
    n = items[0]
    assert n["tier"] == "urgent" and "push" in n["channels"]
    assert requests.post(f"{BASE}/notifications/{n['id']}/read", headers=qa).status_code == 200


def test_staff_cannot_broadcast():
    qa = headers_for("qa@jbelite.demo")
    r = requests.post(f"{BASE}/notifications/broadcast", headers=qa, json={"title": "x"})
    assert r.status_code == 403


def test_cannot_read_others_notification(admin):
    qa = headers_for("qa@jbelite.demo")
    mine = requests.get(f"{BASE}/notifications", headers=qa).json()["items"]
    if mine:
        assert requests.post(f"{BASE}/notifications/{mine[0]['id']}/read", headers=admin).status_code == 404
