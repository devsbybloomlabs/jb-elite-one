"""Settings for the Teams app (tab, bot) in one place (P26D). Config: TEAMS_APP_HOST (public host of JB Elite One,
no scheme), TEAMS_BOT_ID (the bot's Entra application id), TEAMS_BOT_SECRET, GRAPH_TENANT_ID, GRAPH_CLIENT_ID."""

from app.core.links import base_url
from app.core.settings_store import get_setting

BOT_ISSUER = "https://api.botframework.com"
BOT_OPENID = "https://login.botframework.com/v1/.well-known/openidconfiguration"
BOT_TOKEN_SCOPE = "https://api.botframework.com/.default"


def host() -> str:
    h = (get_setting("TEAMS_APP_HOST", "") or "").strip().lower().replace("https://", "").rstrip("/")
    if h:
        return h
    return base_url(None, "APP_BASE_URL", "PORTAL_BASE_URL").replace("https://", "").replace("http://", "")


def bot_id() -> str:
    return get_setting("TEAMS_BOT_ID", "") or get_setting("GRAPH_CLIENT_ID", "") or ""


def sso_audiences() -> list[str]:
    """Teams JS getAuthToken returns a token for the app's Application ID URI: api://<host>/<client id>."""
    cid = get_setting("GRAPH_CLIENT_ID", "") or ""
    return [f"api://{host()}/{cid}"] if cid else []  # P27 (SEC3-11e): not the bare client id, so an ID token for this app is no use


# The Microsoft clients Teams SSO tokens are issued to (the `azp` claim): Teams desktop and mobile, Teams web, Microsoft 365
# web, desktop and mobile apps, Outlook web and mobile. A token from any other client is refused.
TEAMS_CLIENT_IDS = {
    "1fec8e78-bce4-4aaf-ab1b-5451cc387264", "5e3ce6c0-2b1f-4285-8d4b-75ee78787346", "4765445b-32c6-49b0-83e6-1d93765276ca",
    "0ec893e0-5785-4de6-99da-4ed124e5296c", "d3590ed6-52b3-4102-aeff-aad2292ab01c", "bc59ab01-8403-45c6-8796-ac3ef710b3e3",
    "27922004-5251-4030-b22d-91ecd9a37ea4",
}


def check_sso_claims(claims: dict) -> str | None:
    """None when a Teams SSO token was issued for this app's `access_as_user` scope to a known Teams client."""
    if "access_as_user" not in str(claims.get("scp") or "").split():
        return "That Teams sign-in was not issued for this app."
    if claims.get("azp") not in TEAMS_CLIENT_IDS:
        return "That Teams sign-in came from an unknown app."
    return None
