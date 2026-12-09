"""P21 H1: Motion and effects, the compact menu and the admin-only background are personal prefs (PATCH /auth/me/prefs).

The background is offered only to the roles in rule `appearance_backgrounds` (PLACEHOLDER, default super_admin): the API
refuses anyone else, and /auth/me says whether to show the choice at all.
"""

import requests

from conftest import BASE, headers_for


def _patch(hd, body):
    return requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json=body, timeout=10)


def _me(hd):
    r = requests.get(f"{BASE}/auth/me", headers=hd, timeout=10)
    assert r.status_code == 200, r.text
    return r.json()


def test_effects_and_nav_round_trip_and_validate():
    hd = headers_for("qa@jbelite.demo")
    for level in ("off", "light", "full", "auto"):
        r = _patch(hd, {"effects": level})
        assert r.status_code == 200, r.text
        assert r.json()["prefs"]["effects"] == level
    assert _me(hd)["user"]["prefs"]["effects"] == "auto"
    assert _patch(hd, {"effects": "turbo"}).status_code == 422
    assert _patch(hd, {"nav": "compact"}).status_code == 200
    assert _me(hd)["user"]["prefs"]["nav"] == "compact"
    assert _patch(hd, {"nav": "sideways"}).status_code == 422
    assert _patch(hd, {"nav": "normal"}).status_code == 200
    # other prefs are untouched by a partial update
    _patch(hd, {"theme": "dark"})
    _patch(hd, {"effects": "light"})
    prefs = _me(hd)["user"]["prefs"]
    assert prefs["theme"] == "dark" and prefs["effects"] == "light" and prefs["nav"] == "normal"
    _patch(hd, {"effects": "auto"})


def test_background_only_for_allowed_roles():
    admin = headers_for("admin@jbelite.demo")
    qa = headers_for("qa@jbelite.demo")
    assert _me(admin)["appearance"]["backgrounds"] is True
    assert _me(qa)["appearance"]["backgrounds"] is False

    r = _patch(admin, {"background": "dots"})
    assert r.status_code == 200, r.text
    assert _me(admin)["user"]["prefs"]["background"] == "dots"
    assert _patch(admin, {"background": "fibers"}).status_code == 200
    assert _patch(admin, {"background": "lava"}).status_code == 422

    # a role outside the rule is refused, and nothing is stored
    r = _patch(qa, {"background": "dots"})
    assert r.status_code == 403, r.text
    assert (_me(qa)["user"].get("prefs") or {}).get("background") in (None, "none")
    # "none" is always allowed
    assert _patch(qa, {"background": "none"}).status_code == 200
    assert _patch(admin, {"background": "none"}).status_code == 200


def test_rule_decides_who_gets_backgrounds():
    admin = headers_for("admin@jbelite.demo")
    ceo = headers_for("ceo@jbelite.demo")
    rule = requests.get(f"{BASE}/admin/rules/appearance_backgrounds", headers=admin, timeout=10)
    assert rule.status_code == 200, rule.text
    assert rule.json()["placeholder"] is True
    before = rule.json()["value"]
    assert "super_admin" in before["roles"]
    try:
        assert _patch(ceo, {"background": "dots"}).status_code == 403
        bad = requests.put(f"{BASE}/admin/rules/appearance_backgrounds", headers=admin, timeout=10,
                           json={"value": {"roles": "ceo"}, "reason": "test: wrong shape"})
        assert bad.status_code == 400
        put = requests.put(f"{BASE}/admin/rules/appearance_backgrounds", headers=admin, timeout=10,
                           json={"value": {"roles": [*before["roles"], "ceo"]}, "reason": "test: offer it to the CEO"})
        assert put.status_code == 200, put.text
        assert _me(ceo)["appearance"]["backgrounds"] is True
        assert _patch(ceo, {"background": "dots"}).status_code == 200
    finally:
        requests.put(f"{BASE}/admin/rules/appearance_backgrounds", headers=admin, timeout=10,
                     json={"value": before, "reason": "test restore"})
        _patch(ceo, {"background": "none"})
    assert _me(ceo)["appearance"]["backgrounds"] is False
