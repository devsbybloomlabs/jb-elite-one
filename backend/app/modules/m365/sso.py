"""Sign in with Microsoft (P26D): /api/auth/microsoft/*. Entra ID OIDC, authorization code with PKCE.

The browser leaves for Microsoft and comes back to /callback, which never puts a session in a URL: it redirects the
app to /login?ms=<one-time code> and the app trades that code at /exchange for the normal sign-in response (MFA, lockout
and device sessions follow the password route). A Microsoft account is linked to an existing person only: by the
same email in the signed-in person's own Account settings, or at first sign-in when an admin allowed that email's domain
(M365_SSO_AUTOLINK_DOMAINS). Staff accounts are never created here."""

import hashlib
import secrets
from html import escape
from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from app.core import audit, config
from app.core.auth import check_login_lock, client_ip, current_user_allow_setup, record_login_attempt
from app.core.db import db
from app.core.ids import new_id, now
from app.core.links import base_url
from app.core.security import make_token
from app.core.startup_checks import mock_allowed
from app.integrations import m365
from app.integrations.m365 import oidc
from app.modules.m365 import links

router = APIRouter(prefix="/auth/microsoft", tags=["auth"])


def _h(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


def _api_base(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _redirect_uri(request: Request) -> str:
    from app.core.settings_store import get_setting
    return get_setting("M365_SSO_REDIRECT_URI") or f"{_api_base(request)}/api/auth/microsoft/callback"


def _app_origin(request: Request, asked: str | None) -> str:
    """Where the app lives: the caller's own origin only when it is a listed or local one, else the configured base."""
    if asked:
        host = urlparse(asked).hostname or ""
        listed = [o.strip().rstrip("/") for o in config.CORS_ORIGINS if o.strip() not in ("", "*")]
        if asked.rstrip("/") in listed or host in ("localhost", "127.0.0.1"):
            return asked.rstrip("/")
    return base_url(None, "APP_BASE_URL", "PORTAL_BASE_URL")


def _need_enabled():
    if not oidc.enabled():
        raise HTTPException(404, "Sign in with Microsoft is not switched on")


@router.get("/config")
async def sso_config():
    """Public: the login page shows the button only when this says enabled."""
    return {"enabled": oidc.enabled(), "mock": m365.mode() == "mock"}


async def _begin(request: Request, *, mode: str, app: str | None, user_id: str | None = None, hint: str | None = None) -> str:
    _need_enabled()
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    verifier, challenge = oidc.pkce_pair()
    await db.m365_auth_states.insert_one({"_id": _h(state), "nonce": nonce, "verifier": verifier, "mode": mode,
                                          "user_id": user_id, "app": _app_origin(request, app), "created_at": now()})
    return oidc.authorize_url(state=state, nonce=nonce, challenge=challenge, redirect_uri=_redirect_uri(request),
                              login_hint=hint, mock_base=_api_base(request))


@router.get("/start")
async def start(request: Request, app: str | None = None):
    return RedirectResponse(await _begin(request, mode="login", app=app), status_code=302)


class LinkStartIn(BaseModel):
    app: str | None = None


@router.post("/link-start")
async def link_start(body: LinkStartIn, request: Request, user: dict = Depends(current_user_allow_setup)):
    """Account > Settings > Link Microsoft account: the same round trip, bound to the signed-in person."""
    return {"url": await _begin(request, mode="link", app=body.app, user_id=user["_id"], hint=user.get("email"))}


@router.get("/mock-authorize", response_class=HTMLResponse)
async def mock_authorize(state: str, nonce: str = "", email: str | None = None, hint: str = ""):
    """Stands in for Microsoft's sign-in page in mock mode (demos and tests). Never exists against a real tenant."""
    if m365.mode() != "mock" or not oidc.enabled() or not mock_allowed():
        raise HTTPException(404, "Not found")
    if email:
        return RedirectResponse(f"/api/auth/microsoft/callback?{urlencode({'state': state, 'code': 'mock:' + email.strip().lower()})}",
                                status_code=302)
    return HTMLResponse(
        "<!doctype html><title>Microsoft (demo)</title><body style='font-family:sans-serif;max-width:360px;margin:80px auto'>"
        "<h3>Sign in with Microsoft (demo)</h3><p>This stands in for Microsoft's page while the app runs in mock mode.</p>"
        f"<form method='get'><input type='hidden' name='state' value='{escape(state)}'>"
        f"<input name='email' type='email' value='{escape(hint)}' placeholder='name@company.com' required style='width:100%;padding:8px'>"
        "<button style='margin-top:12px;padding:8px 16px'>Continue</button></form></body>")


def _back(app: str, path: str, **q) -> RedirectResponse:
    return RedirectResponse(f"{app}{path}?{urlencode(q)}", status_code=302)


@router.get("/callback")
async def callback(request: Request, state: str = "", code: str = "", error: str | None = None):
    _need_enabled()
    st = await db.m365_auth_states.find_one_and_delete({"_id": _h(state)}) if state else None  # a state works once
    if not st:
        return _back(_app_origin(request, None), "/login", ms_error="That sign-in link expired. Start again.")
    app = st["app"]
    dest, ok_dest = ("/login", "/login") if st["mode"] == "login" else ("/account/settings", "/account/settings")
    if error or not code:
        return _back(app, dest, ms_error="Microsoft sign-in was cancelled.")
    try:
        claims = (oidc.mock_claims(code, st["nonce"]) if m365.mode() == "mock" else
                  await oidc.validate_token(await oidc.exchange_code(code, st["verifier"], _redirect_uri(request)),
                                            audience=_client_id(), nonce=st["nonce"]))
        ident = oidc.identity(claims)
        if "@" not in ident["email"]:
            raise oidc.SsoError("Microsoft did not share an email for this account.")
        user = await (_link_flow(st, ident) if st["mode"] == "link" else _login_flow(request, ident))
    except oidc.SsoError as e:
        return _back(app, dest, ms_error=str(e))
    if st["mode"] == "link":
        return _back(app, ok_dest, ms_linked="1")
    one = secrets.token_urlsafe(32)
    await db.m365_login_codes.insert_one({"_id": _h(one), "user_id": user["_id"], "created_at": now()})
    return _back(app, "/login", ms=one)


def _client_id() -> str:
    from app.core.settings_store import get_setting
    return get_setting("GRAPH_CLIENT_ID", "")


async def _link_flow(st: dict, ident: dict) -> dict:
    user = await db.users.find_one({"_id": st["user_id"]})
    if not user or not user.get("active", True):
        raise oidc.SsoError("Sign in to JB Elite One first, then link Microsoft.")
    if ident["email"] != (user.get("email") or "").lower():
        raise oidc.SsoError(f"That Microsoft account ({ident['email']}) does not have the same email as your JB Elite One account.")
    try:
        await links.link(user, ident)
    except ValueError as e:
        raise oidc.SsoError(str(e))
    await audit.log(user, "auth.microsoft_linked", "user", user["_id"], meta={"upn": ident["email"]})
    return user


async def _login_flow(request: Request, ident: dict) -> dict:
    ip = client_ip(request)
    try:
        await check_login_lock(ident["email"], ip)
    except HTTPException as e:  # a browser navigation: say it on the login page, not as a raw error
        raise oidc.SsoError(str(e.detail))
    existing = await links.for_identity(ident["tid"], ident["oid"])
    user = await db.users.find_one({"_id": existing["_id"]}) if existing else None
    if not user:
        user = await db.users.find_one({"email": ident["email"], "kind": {"$ne": "customer"}})
        if not user:
            raise oidc.SsoError("No JB Elite One account matches that Microsoft email. Ask an admin to add you.")
        domain = ident["email"].rsplit("@", 1)[-1]
        if domain not in oidc.autolink_domains():
            raise oidc.SsoError("Link Microsoft first: sign in with your password, then open Account > Settings > Linked Microsoft account.")
        try:
            await links.link(user, ident)
        except ValueError as e:
            raise oidc.SsoError(str(e))
        await audit.log(user, "auth.microsoft_autolinked", "user", user["_id"], meta={"upn": ident["email"]})
    if not user.get("active", True) or user.get("kind") == "customer":
        await record_login_attempt(ident["email"], False, ip)
        raise oidc.SsoError("This account is turned off. Ask an admin.")
    return user


class ExchangeIn(BaseModel):
    code: str


async def _finish(user: dict, request: Request, how: str) -> dict:
    """The password route's tail: MFA step if the person has it on, else the session."""
    from app.modules.auth.router import _session
    ip = client_ip(request)
    if user.get("mfa_enabled"):
        return {"mfa_required": True, "mfa_token": make_token(user["_id"], "mfa_pending", 5)}
    await record_login_attempt(user["email"], True, ip)
    await audit.log(user, "auth.login", "user", user["_id"], meta={"via": how})
    return await _session(user, mfa=False, request=request)


@router.post("/exchange")
async def exchange(body: ExchangeIn, request: Request):
    _need_enabled()
    row = await db.m365_login_codes.find_one_and_delete({"_id": _h(body.code)})
    if not row:
        raise HTTPException(401, "Sign-in expired. Start again.")
    user = await db.users.find_one({"_id": row["user_id"]})
    if not user or not user.get("active", True) or user.get("kind") == "customer":
        raise HTTPException(401, "Sign-in expired. Start again.")
    return await _finish(user, request, "microsoft")


class TeamsTokenIn(BaseModel):
    token: str


@router.post("/teams")
async def teams_sso(body: TeamsTokenIn, request: Request):
    """The Teams tab trades the token Teams hands it (Teams JS getAuthToken) for a normal sign-in. The person must
    already be linked (or their domain allowed for auto-link), exactly as for the browser flow."""
    _need_enabled()
    ip = client_ip(request)
    try:
        if m365.mode() == "mock":
            claims = oidc.mock_claims(body.token, None)
        else:
            from app.integrations.m365 import teams_app
            claims = await oidc.validate_token(body.token, audience=teams_app.sso_audiences())
        user = await _login_flow(request, oidc.identity(claims))
    except oidc.SsoError as e:
        raise HTTPException(401, str(e))
    return await _finish(user, request, "teams")
