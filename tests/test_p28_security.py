"""P28 fourth audit: security regressions (docs/qa/p28-security-audit.md)."""
import uuid

import requests

from conftest import BASE, headers_for


def _admin():
    return headers_for("admin@jbelite.demo")


def _delegated(perms=None, companies=None):
    """A fresh non-super user whose custom role holds `perms` (default Control Room view and edit)."""
    admin = _admin()
    rid = f"p28_{uuid.uuid4().hex[:6]}"
    r = requests.post(f"{BASE}/admin/roles", headers=admin, json={"id": rid, "name": "P28 role",
                                                                   "permissions": perms or {"admin": ["view", "edit"]}})
    assert r.status_code == 200, r.text
    email = f"p28-{uuid.uuid4().hex[:6]}@jbelite.demo"
    body = {"email": email, "name": "P28 Person", "role_ids": [rid]}
    if companies:
        body["company_ids"] = companies
    made = requests.post(f"{BASE}/admin/users", headers=admin, json=body)
    assert made.status_code == 200, made.text
    tok = requests.post(f"{BASE}/auth/login", json={"email": email, "password": made.json()["temporary_password"]}).json()
    return {"Authorization": f"Bearer {tok['access_token']}"}, made.json()["user"]["id"], rid


def test_sec4_1_delegated_admin_cannot_make_anyone_ceo():
    me, my_id, _ = _delegated()
    r = requests.patch(f"{BASE}/admin/users/{my_id}", headers=me, json={"role_ids": ["ceo"], "company_ids": ["*"]})
    assert r.status_code == 403, r.text
    other = _delegated({"sales": ["view"]})[1]
    r = requests.patch(f"{BASE}/admin/users/{other}", headers=me, json={"role_ids": ["ceo"]})
    assert r.status_code == 403, r.text
    r = requests.patch(f"{BASE}/admin/users/{other}", headers=me, json={"company_ids": ["*"]})
    assert r.status_code == 403, r.text


def test_sec4_1_cannot_reset_or_edit_the_ceo_or_a_delegated_admin():
    me, _, _ = _delegated()
    users = requests.get(f"{BASE}/admin/users", headers=_admin(), params={"role": "ceo"}).json()["items"]
    ceo = users[0]["id"]
    assert requests.post(f"{BASE}/admin/users/{ceo}/reset-password", headers=me).status_code == 403
    assert requests.post(f"{BASE}/admin/users/{ceo}/reset-mfa", headers=me).status_code == 403
    assert requests.patch(f"{BASE}/admin/users/{ceo}", headers=me, json={"name": "x"}).status_code == 403
    # another holder of Control Room edit is privileged too
    _, peer, _ = _delegated()
    assert requests.post(f"{BASE}/admin/users/{peer}/reset-password", headers=me).status_code == 403


def test_sec4_1_cannot_write_a_role_with_approve_or_every_action():
    me, _, _ = _delegated()
    every = {m: ["view", "create", "edit", "approve", "delete", "export"] for m in ("sales", "finance", "approvals")}
    r = requests.post(f"{BASE}/admin/roles", headers=me, json={"id": f"p28x_{uuid.uuid4().hex[:5]}", "name": "x", "permissions": every})
    assert r.status_code == 403, r.text
    r = requests.post(f"{BASE}/admin/roles", headers=me, json={"id": f"p28y_{uuid.uuid4().hex[:5]}", "name": "x",
                                                                "permissions": {"sales": ["approve"]}})
    assert r.status_code == 403, r.text
    # an existing privileged role can't be edited either
    assert requests.patch(f"{BASE}/admin/roles/ceo", headers=me, json={"mfa_required": False}).status_code == 403


def test_sec4_1_grants_stay_inside_the_granters_own_access():
    # holder of Control Room edit plus sales view: still privileged (admin), so cannot grant at all beyond subset
    me, _, _ = _delegated({"admin": ["view", "edit"], "sales": ["view"]})
    low = requests.post(f"{BASE}/admin/roles", headers=_admin(), json={"id": f"p28f_{uuid.uuid4().hex[:5]}", "name": "fin",
                                                                        "permissions": {"finance": ["view"]}}).json()["id"]
    email = f"p28-{uuid.uuid4().hex[:6]}@jbelite.demo"
    r = requests.post(f"{BASE}/admin/users", headers=me, json={"email": email, "name": "n", "role_ids": [low]})
    assert r.status_code == 403, r.text  # finance view is not something the granter holds
    r = requests.post(f"{BASE}/admin/users", headers=me, json={"email": email, "name": "n", "role_ids": ["staff"],
                                                              "company_ids": ["*"]})
    assert r.status_code == 403, r.text  # the granter is scoped to one company, not all


def test_sec4_1_super_admin_still_works():
    admin = _admin()
    _, uid, _ = _delegated({"sales": ["view"]})
    assert requests.patch(f"{BASE}/admin/users/{uid}", headers=admin, json={"role_ids": ["ceo"]}).status_code == 200
    assert requests.patch(f"{BASE}/admin/users/{uid}", headers=admin, json={"role_ids": ["staff"], "active": False}).status_code == 200


def test_sec4_2_rules_are_super_only_unless_listed():
    from app.modules.admin.router import DELEGATED_RULES
    me, _, _ = _delegated()
    admin = _admin()
    keys = {r["id"] if "id" in r else r["key"] for r in requests.get(f"{BASE}/admin/rules", headers=admin).json().get("items", [])}
    assert DELEGATED_RULES <= keys, DELEGATED_RULES - keys  # a typo or a removed rule shows up here
    for key in ("quote_discount_free_pct", "purchasing_steps", "expense_routing", "payroll_config", "offline_sync"):
        r = requests.put(f"{BASE}/admin/rules/{key}", headers=me, json={"value": 100, "reason": "x"})
        assert r.status_code == 403, (key, r.text)
    cur = requests.get(f"{BASE}/admin/rules/branding", headers=admin).json()
    r = requests.put(f"{BASE}/admin/rules/branding", headers=me, json={"value": cur.get("value"), "reason": "same value"})
    assert r.status_code == 200, r.text


def test_sec4_3_demo_and_mock_mail_routes_are_dead_on_hosted(monkeypatch, run):
    import pytest
    from fastapi import HTTPException
    from app.core import config
    from app.modules.auth import router as auth_router
    from app.modules.portal import access as portal_access
    monkeypatch.setattr(config, "DEMO_LOGIN", True)
    monkeypatch.setenv("APP_ENV", "staging")
    assert run(auth_router.demo_users()) == {"items": []}
    assert run(portal_access.demo_users()) == {"items": []}
    with pytest.raises(HTTPException) as e:
        auth_router._demo_enabled()
    assert e.value.status_code == 404
    with pytest.raises(HTTPException) as e:
        run(portal_access.demo_login(portal_access.DemoIn(email="portal.purchasing@cus-0003.example")))
    assert e.value.status_code == 404
    for fn, args in ((portal_access.mock_invite_mail, {"email": "x@y.z", "user": {"role_ids": ["super_admin"], "company_ids": ["*"]}}),
                     (auth_router.mock_reset_mail, {"email": "x@y.z", "user": {"role_ids": ["super_admin"]}})):
        with pytest.raises(HTTPException) as e:
            run(fn(**args))
        assert e.value.status_code == 404
    monkeypatch.setenv("APP_ENV", "local")
    assert run(auth_router.demo_users())["items"]


def test_sec4_3_invite_mail_is_scoped_to_the_reps_companies():
    rep = headers_for("rep.ph@jbelite.demo")
    r = requests.get(f"{BASE}/portal/admin/mock/invite-mail", headers=rep, params={"email": "nobody@nowhere.example"})
    assert r.status_code == 404
