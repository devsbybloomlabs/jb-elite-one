"""P27 third audit (UI/UX): server pieces the UI fixes lean on."""
import requests

from conftest import BASE, headers_for


def test_ui3_14_tag_bookmarks_are_a_pref_that_follows_the_account():
    hd = headers_for("qa@jbelite.demo")
    marks = [{"slug": "event-expo", "label": "Expo", "type": "event"}, {"slug": "acme", "label": "Acme", "type": "company"}]
    try:
        r = requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json={"tag_bookmarks": marks}, timeout=10)
        assert r.status_code == 200, r.text
        assert r.json()["prefs"]["tag_bookmarks"] == marks
        me = requests.get(f"{BASE}/auth/me", headers=hd, timeout=10).json()["user"]
        assert me["prefs"]["tag_bookmarks"] == marks
        # more than 20 is refused, an unknown field inside a mark too
        too_many = [{"slug": f"t{i}", "label": "x", "type": "activity"} for i in range(21)]
        assert requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json={"tag_bookmarks": too_many}, timeout=10).status_code == 422
        assert requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json={"tag_bookmarks": [{"slug": "a", "x": 1}]}, timeout=10).status_code == 422
    finally:
        requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json={"tag_bookmarks": []}, timeout=10)


def test_ui3_3_expense_claims_page_with_skip_and_total():
    hd = headers_for("admin@jbelite.demo")
    first = requests.get(f"{BASE}/expenses/claims", headers=hd, params={"limit": 2}, timeout=15).json()
    assert "total" in first
    if first["total"] > 2:
        second = requests.get(f"{BASE}/expenses/claims", headers=hd, params={"limit": 2, "skip": 2}, timeout=15).json()
        assert {c["id"] for c in first["items"]}.isdisjoint({c["id"] for c in second["items"]})
