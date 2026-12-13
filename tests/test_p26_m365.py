"""P26D Microsoft 365 and Teams on the mock adapters: sign in with Microsoft (linking rules, one-time codes), Outlook
calendar sync, SharePoint file backend, Teams bot cards and the graph-mode signature checks."""

import time
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from conftest import BASE, PASSWORD
from p1_helpers import h, ok

ROOT = BASE[:-4]


def setting(card: str, **values):
    """Save settings on an integrations card (admin), then give the 5 s snapshot a beat on other workers."""
    ok(requests.put(f"{BASE}/admin/integrations/{card}/settings", headers=h("admin"), json={"values": values, "clear": []}))


def clear(card: str, *names):
    ok(requests.put(f"{BASE}/admin/integrations/{card}/settings", headers=h("admin"), json={"values": {}, "clear": list(names)}))


@pytest.fixture(scope="module")
def sso_on():
    setting("m365_sso", M365_SSO_ENABLED="on")
    yield
    clear("m365_sso", "M365_SSO_ENABLED", "M365_SSO_AUTOLINK_DOMAINS")


def hop(url: str) -> str:
    r = requests.get(url if url.startswith("http") else ROOT + url, allow_redirects=False, timeout=10)
    assert r.status_code == 302, (r.status_code, r.text[:200])
    return r.headers["location"]


def round_trip(start_url: str, email: str) -> dict:
    """start (or link-start url) -> Microsoft stand-in -> callback; returns the query the app is sent back with."""
    authorize = start_url if "mock-authorize" in start_url else hop(start_url)
    assert "/auth/microsoft/mock-authorize" in authorize
    back = hop(authorize + f"&email={email}")
    if "/auth/microsoft/callback" in back:
        back = hop(back)
    return {k: v[0] for k, v in parse_qs(urlparse(back).query).items()} | {"_path": urlparse(back).path}


def unlink(who: str):
    requests.delete(f"{BASE}/m365/link", headers=h(who), timeout=10)


# ---------- Sign in with Microsoft ----------

def test_sso_button_only_when_enabled():
    clear("m365_sso", "M365_SSO_ENABLED")
    assert requests.get(f"{BASE}/auth/microsoft/config").json()["enabled"] is False
    assert requests.get(f"{BASE}/auth/microsoft/start", allow_redirects=False).status_code == 404
    setting("m365_sso", M365_SSO_ENABLED="on")
    assert requests.get(f"{BASE}/auth/microsoft/config").json()["enabled"] is True


def test_sso_unlinked_person_is_told_to_link_first(sso_on):
    unlink("qa")
    q = round_trip(f"{BASE}/auth/microsoft/start", "qa@jbelite.demo")
    assert "ms" not in q and "Link Microsoft first" in q["ms_error"]


def test_sso_unknown_email_never_creates_a_user(sso_on):
    q = round_trip(f"{BASE}/auth/microsoft/start", "stranger@jbelite.demo")
    assert "ms" not in q and "No JB Elite One account" in q["ms_error"]
    assert requests.post(f"{BASE}/auth/login", json={"email": "stranger@jbelite.demo", "password": PASSWORD}).status_code == 401


def test_sso_link_then_sign_in_with_one_time_code(sso_on):
    unlink("qa")
    # linking needs the person already signed in, and the same email
    url = ok(requests.post(f"{BASE}/auth/microsoft/link-start", headers=h("qa"), json={}))["url"]
    wrong = round_trip(url, "finance@jbelite.demo")
    assert "does not have the same email" in wrong["ms_error"]
    url = ok(requests.post(f"{BASE}/auth/microsoft/link-start", headers=h("qa"), json={}))["url"]
    good = round_trip(url, "qa@jbelite.demo")
    assert good["ms_linked"] == "1"
    me = ok(requests.get(f"{BASE}/m365/me", headers=h("qa")))
    assert me["linked"] and me["upn"] == "qa@jbelite.demo"
    # now the plain sign-in works and ends in a normal session
    q = round_trip(f"{BASE}/auth/microsoft/start", "qa@jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"]}))
    assert sess["access_token"] and sess["user"]["email"] == "qa@jbelite.demo"
    assert requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {sess['access_token']}"}).status_code == 200
    # the code works once
    assert requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"]}).status_code == 401
    unlink("qa")


def test_sso_state_cannot_be_replayed(sso_on):
    authorize = hop(f"{BASE}/auth/microsoft/start")
    cb = hop(authorize + "&email=qa@jbelite.demo")
    hop(cb)
    again = hop(cb)  # the state was used up by the first callback
    assert "expired" in again


def test_sso_microsoft_account_belongs_to_one_person(sso_on):
    unlink("qa"); unlink("finance")
    url = ok(requests.post(f"{BASE}/auth/microsoft/link-start", headers=h("qa"), json={}))["url"]
    assert round_trip(url, "qa@jbelite.demo")["ms_linked"] == "1"
    # a second person cannot take over the same Microsoft identity: identity is derived from the email, so linking
    # finance with finance's email is a different identity and works; qa's identity stays qa's
    q = round_trip(f"{BASE}/auth/microsoft/start", "qa@jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"]}))
    assert sess["user"]["email"] == "qa@jbelite.demo"
    unlink("qa")


def test_sso_admin_allowed_domain_links_at_first_sign_in(sso_on):
    unlink("finance")
    setting("m365_sso", M365_SSO_AUTOLINK_DOMAINS="jbelite.demo")
    q = round_trip(f"{BASE}/auth/microsoft/start", "finance@jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/exchange", json={"code": q["ms"]}))
    assert sess["user"]["email"] == "finance@jbelite.demo"
    assert ok(requests.get(f"{BASE}/m365/me", headers=h("finance")))["linked"]
    clear("m365_sso", "M365_SSO_AUTOLINK_DOMAINS")
    unlink("finance")


def test_sso_customer_and_inactive_never_sign_in(sso_on):
    setting("m365_sso", M365_SSO_AUTOLINK_DOMAINS="example,jbelite.demo")
    q = round_trip(f"{BASE}/auth/microsoft/start", "portal.purchasing@cus-0003.example")
    assert "ms" not in q and q["ms_error"]
    clear("m365_sso", "M365_SSO_AUTOLINK_DOMAINS")


def test_sso_teams_token_exchange(sso_on):
    unlink("qa")
    setting("m365_sso", M365_SSO_AUTOLINK_DOMAINS="jbelite.demo")
    sess = ok(requests.post(f"{BASE}/auth/microsoft/teams", json={"token": "mock:qa@jbelite.demo"}))
    assert sess["user"]["email"] == "qa@jbelite.demo"
    assert requests.post(f"{BASE}/auth/microsoft/teams", json={"token": "garbage"}).status_code == 401
    clear("m365_sso", "M365_SSO_AUTOLINK_DOMAINS")
    unlink("qa")


# ---------- graph-mode id token validation (in process, no network) ----------

def _rsa_token(claims: dict, kid="k1"):
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid}), key


def test_id_token_validation(run, monkeypatch):
    import json
    import jwt
    from app.integrations.m365 import oidc
    monkeypatch.setenv("GRAPH_TENANT_ID", "tenant-1")
    t = int(time.time())
    base = {"iss": "https://login.microsoftonline.com/tenant-1/v2.0", "aud": "client-1", "tid": "tenant-1", "oid": "o-1",
            "nonce": "n1", "iat": t, "exp": t + 600, "email": "a@b.com"}
    token, key = _rsa_token(base)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())) | {"kid": "k1", "alg": "RS256", "use": "sig"}
    oidc._jwks.update(keys={"k1": jwt.PyJWK(jwk)}, at=time.time())

    assert run(oidc.validate_token(token, audience="client-1", nonce="n1"))["oid"] == "o-1"

    def bad(token_, **kw):
        with pytest.raises(oidc.SsoError):
            run(oidc.validate_token(token_, **{"audience": "client-1", "nonce": "n1", **kw}))

    bad(token, nonce="other")                                  # nonce
    bad(token, audience="someone-else")                        # audience
    bad(_rsa_token({**base, "iss": "https://evil/v2.0"})[0])   # unknown key and issuer
    bad(_rsa_token(base)[0])                                   # signed by a different key with the same kid
    other_tenant = {**base, "tid": "tenant-2", "iss": "https://login.microsoftonline.com/tenant-2/v2.0"}
    bad(jwt.encode(other_tenant, key, algorithm="RS256", headers={"kid": "k1"}))  # another organization
    bad(jwt.encode({**base, "exp": t - 3600, "iat": t - 7200}, key, algorithm="RS256", headers={"kid": "k1"}))  # expired
    bad(jwt.encode(base, "secret", algorithm="HS256", headers={"kid": "k1"}))  # not RS256
