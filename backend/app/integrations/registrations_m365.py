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
        return {"ok": False, "skipped": True, "detail": "Off. Switch \"Sign in with Microsoft\" on and fill the IDs, then Save and Test again."}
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
         fields=_graph_fields(shared=True, extra=[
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


# ---- Outlook calendar ----

async def _check_calendar():
    from app.integrations import m365
    from app.modules.m365 import calendar_sync
    if not calendar_sync.enabled():
        return {"ok": False, "skipped": True, "detail": "Off. Switch \"Outlook calendar sync\" on, then Save and Test again."}
    if m365.mode() == "mock":
        return {"ok": True, "detail": "Mock calendar ready: events land in the app's pretend Outlook"}
    from app.integrations.m365.graph import _access_token
    await _access_token()
    return {"ok": True, "detail": "Graph sign-in ok. Calendars.ReadWrite is checked on the first sync."}


register("m365_calendar", "Outlook calendar", "Microsoft", mode_fn=_m365_mode, check=_check_calendar, icon="calendar",
         optional=True,
         fields=_graph_fields(shared=True, extra=[field("OUTLOOK_SYNC_ENABLED", "Calendar sync", choices=["off", "on"], default="off", optional=True,
                                     help="People then choose for themselves in Account > Settings whether their plan goes to Outlook.")]),
         blurb="Itinerary entries and planned Fieldwork visits appear in each person's Outlook calendar, and follow changes.",
         docs="Application permission Calendars.ReadWrite (admin consent). Each person opts in. A delegated permission "
              "route (each person grants it at their own sign-in) is not built yet.",
         steps=[
             "Use the same \"JB Elite One\" app registration as the other Microsoft cards and paste its IDs here.",
             "Open API permissions, Add a permission, Microsoft Graph, Application permissions, and add Calendars.ReadWrite.",
             "Press Grant admin consent (or use the consent link below) and check the green tick.",
             "Recommended: in Exchange Online run New-ApplicationAccessPolicy with a security group of your staff, so the app can reach only their calendars.",
             "Set Calendar sync to on, Mode to graph, press Save, then Test.",
             "Each person then turns on \"Outlook calendar\" under Account > Settings > Linked Microsoft account (their Microsoft email is used).",
         ],
         links=[ENTRA, CONSENT, GRAPH_PERMS])


# ---- SharePoint files ----

async def _check_sharepoint():
    from app.integrations.m365.sharepoint import sharepoint
    return {"ok": True, "detail": (await sharepoint().ping())}


def _sp_mode() -> str:
    from app.core import files
    from app.integrations import m365
    on = get_setting("SHAREPOINT_ENABLED", "off") == "on" or files.backend() == "sharepoint"
    return "off" if not on else ("live" if m365.mode() == "graph" else "mock")


register("m365_sharepoint", "SharePoint files", "Microsoft", mode_fn=_sp_mode, check=_check_sharepoint, icon="folder",
         optional=True,
         fields=_graph_fields(shared=True, extra=[
             field("SHAREPOINT_ENABLED", "Save to SharePoint action", choices=["off", "on"], default="off", optional=True,
                   help="Shows Save to SharePoint on quotations and files. Uses the site below."),
             field("FILES_BACKEND", "Store uploaded files in", choices=["gridfs", "sharepoint"], default="gridfs", optional=True,
                   help="gridfs keeps files inside the app database (default). sharepoint keeps the bytes in your site; access rules stay in JB Elite One. Files already stored stay where they are."),
             field("SHAREPOINT_SITE_ID", "Site ID", optional=True, placeholder="contoso.sharepoint.com,guid,guid",
                   help="Graph site id of the SharePoint site. Used to find its document library."),
             field("SHAREPOINT_DRIVE_ID", "Document library (drive) ID", optional=True,
                   help="Optional. Skips the site lookup and picks one library."),
             field("SHAREPOINT_FOLDER", "Root folder", optional=True, placeholder="JB Elite One",
                   help="Files go in Root folder / module / record type / record."),
         ]),
         blurb="Documents live in your SharePoint site: save quotations and files there, or store every upload there.",
         docs="Application permission Sites.Selected (recommended) with a grant on the one site, or Files.ReadWrite.All. "
              "Needs admin consent. Mock mode keeps the documents in the app database.",
         steps=[
             "Use the same \"JB Elite One\" app registration as the other Microsoft cards and paste its IDs here.",
             "Open API permissions, Add a permission, Microsoft Graph, Application permissions, and add Sites.Selected, then Grant admin consent (or use the consent link below).",
             "Sites.Selected reaches nothing until a site is granted: with Graph Explorer or PowerShell call POST /sites/{site-id}/permissions with roles [\"write\"] for this app.",
             "Find the site id with GET /sites/yourcompany.sharepoint.com:/sites/YourSite and paste it as the Site ID.",
             "Type a root folder name, set the action to on, Mode to graph, press Save, then Test. It should name the document library.",
             "Optional: set \"Store uploaded files in\" to sharepoint to move new uploads there. Existing files stay in the app database.",
         ],
         links=[ENTRA, CONSENT, _link("Sites.Selected", "https://learn.microsoft.com/en-us/graph/permissions-selected-overview")])


# ---- Teams app and bot ----

async def _check_teams_app():
    from app.integrations import m365
    from app.integrations.m365 import teams_app
    if not teams_app.bot_id():
        return {"ok": False, "skipped": True, "detail": "Off. Add the bot's application ID (TEAMS_BOT_ID) to switch it on."}
    if m365.mode() == "mock":
        return {"ok": True, "detail": "Mock bot ready: cards land in the app's pretend Teams"}
    from app.integrations.m365 import bot
    await bot._bot_token()
    return {"ok": True, "detail": f"Bot Framework sign-in ok. Messaging endpoint: https://{teams_app.host()}/api/m365/teams/bot/messages"}


async def _teams_inbound():
    from app.core.db import db
    from app.core.ids import now
    from datetime import timedelta
    last = await db.m365_teams_sent.find_one({}, {"at": 1}, sort=[("at", -1)])
    n = await db.m365_teams_sent.count_documents({"at": {"$gte": now() - timedelta(days=1)}})
    return {"label": "Cards sent to Teams", "last_received": (last or {}).get("at"), "count_24h": n}


register("m365_teams_app", "Teams app and bot", "Microsoft", mode_fn=_m365_mode, check=_check_teams_app, icon="message",
         optional=True, inbound=_teams_inbound,
         fields=_graph_fields(shared=True, extra=[
             field("TEAMS_APP_HOST", "App host (no https://)", optional=True, placeholder="one.yourcompany.com",
                   help="The public address of JB Elite One. Used in the Teams package and for tab sign-in. Empty uses the saved base URL."),
             field("TEAMS_BOT_ID", "Bot application (client) ID", optional=True,
                   help="From the bot's Azure Bot / Entra registration. Empty reuses the Application ID above."),
             field("TEAMS_BOT_SECRET", "Bot client secret", secret=True, optional=True,
                   help="The bot registration's secret Value. Needed to send cards to people."),
         ]),
         blurb="A Teams app: JB Elite One as a personal tab with single sign-on, and a bot that sends approvals and alerts as cards.",
         docs="Build the package with teams-app/build_package.py, upload it in Teams admin, and message the bot once so it "
              "knows your chat. Approve and Reject on a card follow the Sign-off Desk rules. Which alerts go to which "
              "channel is the rule \"Teams notifications\" (Control Room > Rules).",
         steps=[
             "In the Azure portal create an Azure Bot (single tenant) or reuse the \"JB Elite One\" app registration as the bot's identity, and copy its application ID and a client secret into the fields on the right.",
             "On the bot's Configuration page set the messaging endpoint to https://YOUR-HOST/api/m365/teams/bot/messages and add the Microsoft Teams channel.",
             "On the app registration open Expose an API: set the Application ID URI to api://YOUR-HOST/APPLICATION-ID, add the scope access_as_user, and pre-authorize the Teams client ids 1fec8e78-bce4-4aaf-ab1b-5451cc387264 (desktop and mobile) and 5e3ce6c0-2b1f-4285-8d4b-75ee78787346 (web).",
             "Type the app host, save, then run: python teams-app/build_package.py --host YOUR-HOST --bot-id APPLICATION-ID --client-id APPLICATION-ID. It writes teams-app/dist/jb-elite-one-teams.zip.",
             "In Teams admin center, Teams apps, Manage apps, Upload new app, upload the zip, and allow it for the people who should use it.",
             "Each person opens the app, signs in once through the tab (single sign-on), then types \"hi\" to the bot so it learns their chat. Approval cards then arrive by themselves.",
             "Optional: for channel notifications create a Workflows webhook in the channel (\"Post to a channel when a webhook request is received\") and paste its URL into the rule \"Teams notifications\".",
         ],
         links=[ENTRA, CONSENT, _link("Teams app manifest", "https://learn.microsoft.com/en-us/microsoftteams/platform/resources/schema/manifest-schema"),
                _link("Teams tab single sign-on", "https://learn.microsoft.com/en-us/microsoftteams/platform/tabs/how-to/authentication/tab-sso-overview")])
