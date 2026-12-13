"""Teams bot transport (P26D): verifying what Bot Framework sends us, and sending cards out.

Inbound: Bot Framework posts activities to /api/m365/teams/bot/messages with `Authorization: Bearer <jwt>`. In graph
mode the JWT must verify: RS256 signature against the keys at the Bot Framework OpenID document, issuer
https://api.botframework.com, audience = the bot's application id, not expired, and the `serviceurl` claim (when present)
equal to the activity's serviceUrl. Anything else is refused. Mock mode accepts unsigned calls, but only on a
DEMO_LOGIN server (the dev tool that plays Teams).
Outbound: proactive messages go to {serviceUrl}/v3/conversations/{id}/activities with a bot token from client credentials
(TEAMS_BOT_ID / TEAMS_BOT_SECRET); mock mode writes them to `mock_teams_cards`. UNPROVEN until run on a tenant."""

import time

import httpx
import jwt

from app.core.db import db
from app.core.ids import new_id, now
from app.core.settings_store import get_setting
from app.core.startup_checks import mock_allowed
from app.integrations import m365
from app.integrations.m365 import teams_app

_keys: dict = {"keys": {}, "at": 0.0}
_token: dict = {"value": None, "exp": 0.0}


class BotAuthError(Exception):
    pass


SERVICE_HOSTS = ("botframework.com", "botframework.us", "smba.trafficmanager.net")


def valid_service_url(url: str | None) -> bool:
    """P27 (SEC3-10): the Bot Framework connector address a reply is posted to (with the bot's token) must be an https
    Microsoft host, never one the caller picked."""
    from urllib.parse import urlparse
    u = urlparse(url or "")
    host = (u.hostname or "").lower()
    return u.scheme == "https" and not u.username and any(host == h or host.endswith("." + h) for h in SERVICE_HOSTS)


async def _signing_key(kid: str):
    if kid in _keys["keys"] and time.time() - _keys["at"] < 3600:
        return _keys["keys"][kid]
    if time.time() - _keys["at"] < 60:  # an unknown key id is not worth a fetch per request: wait a minute between tries
        raise BotAuthError("unknown signing key")
    async with httpx.AsyncClient(timeout=20) as c:
        cfg = (await c.get(teams_app.BOT_OPENID)).json()
        jwks = (await c.get(cfg["jwks_uri"])).json()
    _keys["keys"] = {k["kid"]: jwt.PyJWK(k) for k in jwks.get("keys", []) if "kid" in k}
    _keys["at"] = time.time()
    if kid not in _keys["keys"]:
        raise BotAuthError("unknown signing key")
    return _keys["keys"][kid]


async def verify_inbound(auth_header: str | None, service_url: str | None) -> dict:
    """Raises BotAuthError unless the call is genuine (graph) or a local demo call (mock)."""
    if m365.mode() == "mock":
        if not mock_allowed():
            raise BotAuthError("the mock bot only runs on a demo server")
        return {"mock": True}
    if not (auth_header or "").lower().startswith("bearer "):
        raise BotAuthError("missing token")
    token = auth_header.split(" ", 1)[1].strip()
    bot = teams_app.bot_id()
    if not bot:
        raise BotAuthError("the bot is not set up")
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256":
            raise BotAuthError("unsupported signature")
        key = await _signing_key(header.get("kid", ""))
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=bot, issuer=teams_app.BOT_ISSUER,
                            options={"require": ["exp", "iss", "aud"]}, leeway=300)
    except BotAuthError:
        raise
    except Exception:
        raise BotAuthError("token not accepted")
    claimed = claims.get("serviceurl")
    # P27 (SEC3-10): the token must carry the service url, it must match the activity's, and it must be a Microsoft host
    if not claimed or not service_url or claimed.rstrip("/") != service_url.rstrip("/") or not valid_service_url(claimed):
        raise BotAuthError("service url not accepted")
    return claims


async def _bot_token() -> str:
    if _token["value"] and _token["exp"] > time.time() + 60:
        return _token["value"]
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post("https://login.microsoftonline.com/botframework.com/oauth2/v2.0/token", data={
            "grant_type": "client_credentials", "client_id": teams_app.bot_id(),
            "client_secret": get_setting("TEAMS_BOT_SECRET", ""), "scope": teams_app.BOT_TOKEN_SCOPE})
    if r.status_code != 200:
        raise RuntimeError(f"Bot Framework sign-in failed ({r.status_code})")
    _token.update(value=r.json()["access_token"], exp=time.time() + int(r.json().get("expires_in", 3600)))
    return _token["value"]


def card_activity(card: dict, text: str | None = None) -> dict:
    return {"type": "message", "text": text or "", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive",
                                                                     "content": card}]}


async def send(conversation: dict, activity: dict, *, user_id: str | None = None) -> str:
    """Send an activity into a stored personal conversation ({service_url, conversation_id}). Returns an id."""
    if m365.mode() == "mock":
        mid = new_id("tcard")
        await db.mock_teams_cards.insert_one({"_id": mid, "user_id": user_id, "conversation_id": conversation.get("conversation_id"),
                                              "activity": activity, "at": now()})
        return mid
    if not valid_service_url(conversation.get("service_url")):
        raise RuntimeError("The stored Teams connector address is not a Microsoft host")
    url = f"{conversation['service_url'].rstrip('/')}/v3/conversations/{conversation['conversation_id']}/activities"
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(url, json=activity, headers={"Authorization": f"Bearer {await _bot_token()}"})
    if r.status_code >= 400:
        raise RuntimeError(f"Teams did not accept the message ({r.status_code})")
    return (r.json() or {}).get("id", "")


async def post_channel(webhook_url: str, card: dict, *, key: str | None = None) -> str:
    """A channel notification through the channel's incoming webhook / Workflows URL (public https addresses only)."""
    if m365.mode() == "mock":
        mid = new_id("tchan")
        await db.mock_teams_cards.insert_one({"_id": mid, "channel": webhook_url, "activity": card_activity(card), "at": now(),
                                              "key": key})
        return mid
    from app.core.netguard import public_url
    if not webhook_url.startswith("https://") or not await public_url(webhook_url):
        raise RuntimeError("channel address must be a public https address")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(webhook_url, json={"type": "message", "attachments": card_activity(card)["attachments"]})
    if r.status_code >= 400:
        raise RuntimeError(f"Teams channel refused the message ({r.status_code})")
    return "sent"
