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
    return [f"api://{host()}/{cid}", cid] if cid else []
