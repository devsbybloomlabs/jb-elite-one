"""P25 second audit: security regressions."""
import requests

from conftest import BASE, headers_for, login


def _forge(sub: str, typ: str, **claims) -> str:
    from app.core.security import make_token
    return make_token(sub, typ, 30, **claims)


def test_sec_b2_1_token_without_a_live_session_is_refused():
    """A token signed with the (default or leaked) JWT secret but naming no live device session gets nobody in."""
    me = requests.get(f"{BASE}/auth/me", headers=headers_for("admin@jbelite.demo")).json()
    uid = me.get("id") or me["user"]["id"]
    for claims in ({"tv": 0}, {"tv": 0, "sid": "ses_0000000000000000"}):
        r = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {_forge(uid, 'access', mfa=True, **claims)}"})
        assert r.status_code == 401, (claims, r.text)
    # the same secret with a live session id is accepted, so the refusals above are about the session
    import jwt
    real = login("admin@jbelite.demo")["access_token"]
    sid = jwt.decode(real, options={"verify_signature": False})["sid"]
    ok = _forge(uid, "access", mfa=True, tv=jwt.decode(real, options={"verify_signature": False})["tv"], sid=sid)
    assert requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {ok}"}).status_code == 200


def test_sec_b2_1_portal_token_needs_a_session():
    r = requests.post(f"{BASE}/portal/demo-login", json={"email": "portal.purchasing@cus-0003.example"})
    if r.status_code != 200:
        import pytest
        pytest.skip("portal demo login off")
    tok = r.json()["access_token"]
    assert requests.get(f"{BASE}/portal/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 200
    uid = r.json()["user"]["id"]
    forged = _forge(uid, "portal", tv=0)
    assert requests.get(f"{BASE}/portal/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
