"""Hub cards for the P26D Microsoft 365 pieces: Entra sign-in, Outlook calendar, SharePoint files, Teams app and bot.
Loaded from registrations.py. All of them share the Entra app of the mail card (GRAPH_TENANT_ID, GRAPH_CLIENT_ID,
GRAPH_CLIENT_SECRET) and read config through get_setting only."""

from app.core.integrations import field, register
from app.core.settings_store import get_setting
from app.integrations.registrations import ENTRA, GRAPH_PERMS, _graph_fields, _link, _m365_mode


def _consent_url() -> str:
    t, c = get_setting("GRAPH_TENANT_ID"), get_setting("GRAPH_CLIENT_ID")
    return f"https://login.microsoftonline.com/{t}/adminconsent?client_id={c}" if (t and c) else ""


CONSENT = {"label": "Grant admin consent (built from your IDs)", "url": _consent_url}


# ---- Sign in with Microsoft ----

async def _check_sso():
    from app.integrations import m365
    from app.integrations.m365 import oidc
    if not oidc.enabled():
        return {"ok": False, "detail": "Switch \"Sign in with Microsoft\" on and fill the IDs, then Save and Test again."}
    if m365.mode() == "mock":
        return {"ok": True, "detail": "Mock sign-in ready: the login page simulates the Microsoft round trip"}
    import httpx
    t = get_setting("GRAPH_TENANT_ID")
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.get(f"https://login.microsoftonline.com/{t}/v2.0/.well-known/openid-configuration")
    if r.status_code != 200:
        return {"ok": False, "detail": f"Microsoft does not know tenant {t} ({r.status_code})"}
    return {"ok": True, "detail": "Tenant found. Sign in once with a linked account to confirm the redirect URI."}


register("m365_sso", "Sign in with Microsoft", "Microsoft", mode_fn=_m365_mode, check=_check_sso, icon="key",
         optional=True,
         fields=_graph_fields([
             field("M365_SSO_ENABLED", "Show the button", choices=["off", "on"], default="off", optional=True,
                   help="The login page shows Sign in with Microsoft only when this is on and the IDs are saved."),
             field("M365_SSO_REDIRECT_URI", "Redirect URI (only if different)", optional=True,
                   placeholder="https://api.yourcompany.com/api/auth/microsoft/callback",
                   help="Leave empty to use this server's own address plus /api/auth/microsoft/callback."),
             field("M365_SSO_AUTOLINK_DOMAINS", "Auto-link email domains", optional=True, placeholder="jbelite.com",
                   help="Comma separated. People with these domains are linked on first Microsoft sign-in. Others link themselves in Account > Settings."),
         ]),
         blurb="Staff sign in with their Microsoft work account. Accounts are linked to existing people, never created.",
         docs="Uses the same Entra app as mail. Add a Web redirect URI, no extra API permission is needed for sign-in. "
              "MFA and lockout rules of JB Elite One still apply.",
         steps=[
             "Open the \"JB Elite One\" app registration in the Entra admin center (the one used for mail) or create it with Register.",
             "Open Authentication, Add a platform, Web, and add the redirect URI: https://YOUR-API-HOST/api/auth/microsoft/callback (and http://localhost:8001/api/auth/microsoft/callback for local tests).",
             "Under Supported account types keep \"this organizational directory only\": JB Elite One refuses accounts from other tenants.",
             "Open Certificates and secrets and make sure a client secret exists; paste the tenant ID, client ID and secret here.",
             "Optional: under Token configuration add the optional claim email (ID token) so the work email is sent.",
             "Set Show the button to on, press Save, then Test.",
             "Each person links once: sign in with the password, open Account > Settings > Linked Microsoft account and press Link. Or list your company email domain above to link at first Microsoft sign-in.",
         ],
         links=[ENTRA, CONSENT, _link("Redirect URIs", "https://learn.microsoft.com/en-us/entra/identity-platform/reply-url")])
