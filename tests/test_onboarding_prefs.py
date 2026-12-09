"""P21 G: first-login onboarding progress is a personal pref (PATCH /auth/me/prefs `onboarding`), so it resumes on any
device. Only the fields sent change (step, done_at, skipped); anything else is refused. /auth/me and the sign-in answer
carry the company timezone the welcome greets by.
"""

import requests

from conftest import BASE, PASSWORD, headers_for


def _patch(hd, body):
    return requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json=body, timeout=10)


def _ob(hd):
    r = requests.get(f"{BASE}/auth/me", headers=hd, timeout=10)
    assert r.status_code == 200, r.text
    return (r.json()["user"].get("prefs") or {}).get("onboarding")


def _new_user(admin):
    import uuid
    email = f"onboard-{uuid.uuid4().hex[:6]}@jbelite.demo"
    r = requests.post(f"{BASE}/admin/users", headers=admin, timeout=10, json={"email": email, "name": "Onboard Tester", "role_ids": ["staff"]})
    assert r.status_code == 200, r.text
    return r.json()


def test_onboarding_progress_merges_and_validates(admin):
    created = _new_user(admin)
    try:
        login = requests.post(f"{BASE}/auth/login", json={"email": created["user"]["email"], "password": created["temporary_password"]}, timeout=10)
        assert login.status_code == 200, login.text
        assert login.json()["timezone"]  # the welcome's clock
        hd = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert _ob(hd) is None  # a new person has not started it

        r = _patch(hd, {"onboarding": {"step": 2}})
        assert r.status_code == 200, r.text
        assert r.json()["prefs"]["onboarding"] == {"step": 2}
        assert _patch(hd, {"onboarding": {"step": 3}}).status_code == 200
        assert _ob(hd) == {"step": 3}

        # a finish keeps the step it ended on; done_at is stored as UTC ISO text
        r = _patch(hd, {"onboarding": {"step": 5, "done_at": "2026-12-10T09:30:00+08:00"}})
        assert r.status_code == 200, r.text
        ob = _ob(hd)
        assert ob["step"] == 5 and ob["done_at"].startswith("2026-12-10T01:30:00")
        # a later step change (a replay) does not lose the finish
        assert _patch(hd, {"onboarding": {"step": 1}}).status_code == 200
        assert _ob(hd)["done_at"].startswith("2026-12-10T01:30:00")
        # null clears it
        assert _patch(hd, {"onboarding": {"done_at": None, "skipped": True}}).status_code == 200
        ob = _ob(hd)
        assert ob["done_at"] is None and ob["skipped"] is True and ob["step"] == 1

        # validation: steps 1 to 5, booleans, dates, no other keys; nothing changes on a refusal
        for bad in ({"step": 0}, {"step": 6}, {"step": "two"}, {"skipped": "maybe"}, {"done_at": "yesterday"}, {"chapter": 2}):
            assert _patch(hd, {"onboarding": bad}).status_code == 422, bad
        assert _patch(hd, {"onboarding": "done"}).status_code == 422
        assert _ob(hd) == ob

        # other prefs are untouched by an onboarding update, and the other way round
        _patch(hd, {"theme": "light"})
        _patch(hd, {"onboarding": {"step": 4}})
        me = requests.get(f"{BASE}/auth/me", headers=hd, timeout=10).json()
        assert me["user"]["prefs"]["theme"] == "light" and me["user"]["prefs"]["onboarding"]["step"] == 4
        assert me["timezone"]
    finally:
        requests.patch(f"{BASE}/admin/users/{created['user']['id']}", headers=admin, timeout=10, json={"active": False, "reason": "test cleanup"})


def test_onboarding_needs_sign_in():
    assert requests.patch(f"{BASE}/auth/me/prefs", json={"onboarding": {"step": 2}}, timeout=10).status_code == 401


def test_onboarding_is_per_person():
    qa = headers_for("qa@jbelite.demo", PASSWORD)
    fin = headers_for("finance@jbelite.demo", PASSWORD)
    before = _ob(fin)
    assert _patch(qa, {"onboarding": {"step": 2}}).status_code == 200
    assert _ob(fin) == before
