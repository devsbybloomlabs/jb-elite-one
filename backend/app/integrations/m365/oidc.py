"""Sign in with Microsoft: Entra ID OpenID Connect, authorization code with PKCE (P26D).

Mock mode (M365_MODE=mock) simulates the round trip: the authorize step is a small local page and the "code" is
`mock:<email>`. Graph mode talks to login.microsoftonline.com and validates the id token for real (signature through
the tenant's JWKS, issuer, audience, nonce, expiry, tenant). UNPROVEN until it runs on a real tenant.
Config (via get_setting only): GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_CLIENT_SECRET, M365_SSO_ENABLED,
M365_SSO_REDIRECT_URI, M365_SSO_AUTOLINK_DOMAINS.
"""

import base64
import hashlib
import secrets
import time
import uuid
from urllib.parse import urlencode

import httpx
import jwt

from app.core.settings_store import get_setting
from app.core.startup_checks import mock_allowed
from app.integrations import m365

AUTHORITY = "https://login.microsoftonline.com"
SCOPES = "openid profile email"
_jwks: dict = {"keys": {}, "at": 0.0}  # kid -> PyJWK, refreshed hourly or when a kid is unknown


class SsoError(Exception):
    """A refused sign-in; the message is safe to show the person. `code` is what a browser redirect carries instead of
    text (P27, SEC3-11b), so a crafted link can never make the login page show wording of the attacker's choice."""

    def __init__(self, message: str = "", code: str = "failed"):
        super().__init__(message)
        self.code = code


def enabled() -> bool:
    if get_setting("M365_SSO_ENABLED", "off") != "on":
        return False
    if m365.mode() == "mock":
        return mock_allowed()  # P27 (SEC3-1): never on a hosted server
    return all(get_setting(n) for n in ("GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"))


def autolink_domains() -> set[str]:
    return {d.strip().lower().lstrip("@") for d in (get_setting("M365_SSO_AUTOLINK_DOMAINS", "") or "").split(",") if d.strip()}


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorize_url(*, state: str, nonce: str, challenge: str, redirect_uri: str, login_hint: str | None = None,
                  mock_base: str | None = None) -> str:
    if m365.mode() == "mock":
        q = {"state": state, "nonce": nonce}
        if login_hint:
            q["hint"] = login_hint
        return f"{mock_base}/api/auth/microsoft/mock-authorize?{urlencode(q)}"
    tenant = get_setting("GRAPH_TENANT_ID", "")
    q = {"client_id": get_setting("GRAPH_CLIENT_ID", ""), "response_type": "code", "redirect_uri": redirect_uri,
         "response_mode": "query", "scope": SCOPES, "state": state, "nonce": nonce, "code_challenge": challenge,
         "code_challenge_method": "S256", "prompt": "select_account"}
    if login_hint:
        q["login_hint"] = login_hint
    return f"{AUTHORITY}/{tenant}/oauth2/v2.0/authorize?{urlencode(q)}"


async def exchange_code(code: str, verifier: str, redirect_uri: str) -> str:
    """The id token for an authorization code."""
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"{AUTHORITY}/{get_setting('GRAPH_TENANT_ID', '')}/oauth2/v2.0/token", data={
            "client_id": get_setting("GRAPH_CLIENT_ID", ""), "client_secret": get_setting("GRAPH_CLIENT_SECRET", ""),
            "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri, "code_verifier": verifier,
            "scope": SCOPES})
    if r.status_code != 200 or not r.json().get("id_token"):
        raise SsoError("Microsoft did not accept the sign-in. Try again.")
    return r.json()["id_token"]


async def _signing_key(kid: str):
    if kid in _jwks["keys"] and time.time() - _jwks["at"] < 3600:
        return _jwks["keys"][kid]
    if time.time() - _jwks["at"] < 60:  # P27 (SEC3-10): an unknown key id is not worth a fetch per request
        raise SsoError("The sign-in was signed with an unknown key.")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(f"{AUTHORITY}/{get_setting('GRAPH_TENANT_ID', '')}/discovery/v2.0/keys")
    if r.status_code != 200:
        raise SsoError("Could not read Microsoft's signing keys.")
    _jwks["keys"] = {k["kid"]: jwt.PyJWK(k) for k in r.json().get("keys", []) if "kid" in k}
    _jwks["at"] = time.time()
    if kid not in _jwks["keys"]:
        raise SsoError("The sign-in was signed with an unknown key.")
    return _jwks["keys"][kid]


async def validate_token(token: str, *, audience: str | list[str], nonce: str | None = None) -> dict:
    """Signature (RS256, tenant JWKS), expiry, issuer, audience, tenant and, when given, nonce. Raises SsoError."""
    tenant = get_setting("GRAPH_TENANT_ID", "")
    if not tenant:
        raise SsoError("Microsoft sign-in is not set up.")
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256":
            raise SsoError("Unsupported token signature.")
        key = await _signing_key(header.get("kid", ""))
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=audience,
                            options={"require": ["exp", "iat", "iss", "aud"]}, leeway=60)
    except SsoError:
        raise
    except jwt.PyJWTError:
        raise SsoError("That Microsoft sign-in could not be verified.")
    issuers = {f"{AUTHORITY}/{tenant}/v2.0", f"https://sts.windows.net/{tenant}/"}
    if claims.get("iss") not in issuers or claims.get("tid") != tenant:
        raise SsoError("That account belongs to a different Microsoft organization.")
    if nonce is not None and not secrets.compare_digest(str(claims.get("nonce") or ""), nonce):
        raise SsoError("The sign-in did not match this browser. Start again.")
    if not claims.get("oid"):
        raise SsoError("Microsoft did not say who this is.")
    return claims


def mock_claims(code: str, nonce: str | None) -> dict:
    """The claims a mock round trip yields: the code is `mock:<email>`."""
    if not mock_allowed():
        raise SsoError("That sign-in is not available.")
    email = code.split(":", 1)[1].strip().lower() if code.startswith("mock:") else ""
    if "@" not in email:
        raise SsoError("Type the work email to sign in with.")
    return {"oid": str(uuid.uuid5(uuid.NAMESPACE_DNS, email)), "tid": get_setting("GRAPH_TENANT_ID") or "mock-tenant",
            "email": email, "upn": email, "preferred_username": email, "name": email.split("@")[0], "nonce": nonce}


def identity(claims: dict) -> dict:
    """Who the token says this is. P27 (SEC3-11c): Entra does not verify the `email` claim and a guest account can carry
    any address, so the address used to match a person is the member's UPN, or `email` only when Entra says the domain
    is verified (`xms_edov`); guests (`#EXT#`, `idtyp`) never match by address."""
    upn = (claims.get("upn") or "").strip().lower()
    pref = (claims.get("preferred_username") or "").strip().lower()
    mail = (claims.get("email") or "").strip().lower()
    verified = claims.get("xms_edov") in (True, 1, "1", "true")
    guest = "#ext#" in (upn or pref) or str(claims.get("idtyp") or "").lower() == "guest"
    emails = [e for e in dict.fromkeys([mail if verified else "", upn, pref]) if "@" in e]
    return {"oid": claims["oid"], "tid": claims.get("tid"), "email": emails[0] if emails else (upn or pref or mail),
            "emails": emails, "name": claims.get("name"), "guest": guest}
