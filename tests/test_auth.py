import requests

from conftest import BASE, PASSWORD, login, totp


def test_login_wrong_password():
    r = requests.post(f"{BASE}/auth/login", json={"email": "qa@jbelite.demo", "password": "nope"})
    assert r.status_code == 401


def test_me_requires_token():
    assert requests.get(f"{BASE}/auth/me").status_code == 401
    assert requests.get(f"{BASE}/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_login_and_me(admin):
    r = requests.get(f"{BASE}/auth/me", headers=admin)
    assert r.status_code == 200
    user = r.json()["user"]
    assert user["email"] == "admin@jbelite.demo"
    assert "password_hash" not in user


def test_mfa_enrol_login_and_disable():
    h = {"Authorization": f"Bearer {login('qa@jbelite.demo')['access_token']}"}
    setup = requests.post(f"{BASE}/auth/mfa/setup", headers=h).json()
    assert setup["otpauth_uri"].startswith("otpauth://") and "<svg" in setup["qr_svg"]
    assert requests.post(f"{BASE}/auth/mfa/enable", headers=h, json={"code": "000000"}).status_code == 400
    r = requests.post(f"{BASE}/auth/mfa/enable", headers=h, json={"code": totp(setup["secret"])})
    assert r.status_code == 200

    step1 = login("qa@jbelite.demo")
    assert step1["mfa_required"] and "access_token" not in step1
    bad = requests.post(f"{BASE}/auth/mfa/verify", json={"mfa_token": step1["mfa_token"], "code": "000000"})
    assert bad.status_code == 401
    ok = requests.post(f"{BASE}/auth/mfa/verify", json={"mfa_token": step1["mfa_token"], "code": totp(setup["secret"])})
    assert ok.status_code == 200
    h2 = {"Authorization": f"Bearer {ok.json()['access_token']}"}

    # restore: turn MFA back off so the suite is re-runnable
    r = requests.post(f"{BASE}/auth/mfa/disable", headers=h2, json={"code": totp(setup["secret"])})
    assert r.status_code == 200, r.text
    assert "access_token" in login("qa@jbelite.demo", PASSWORD)


def test_demo_login():
    items = requests.get(f"{BASE}/auth/demo-users").json()["items"]
    if not items:  # DEMO_LOGIN off in this environment
        assert requests.post(f"{BASE}/auth/demo-login", json={"user_id": "usr_ceo"}).status_code == 404
        return
    assert items[0]["id"] == "usr_admin" and "password" not in str(items).lower()
    r = requests.post(f"{BASE}/auth/demo-login", json={"user_id": "usr_ceo"})
    assert r.status_code == 200 and r.json()["user"]["email"] == "ceo@jbelite.demo"
    assert requests.post(f"{BASE}/auth/demo-login", json={"user_id": "usr_someone_else"}).status_code == 403


def test_mfa_setup_is_stable_across_repeat_calls():
    h = {"Authorization": f"Bearer {login('qa@jbelite.demo')['access_token']}"}
    a = requests.post(f"{BASE}/auth/mfa/setup", headers=h).json()["secret"]
    b = requests.post(f"{BASE}/auth/mfa/setup", headers=h).json()["secret"]
    assert a == b
