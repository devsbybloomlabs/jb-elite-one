"""Registers every adapter with the integrations hub (P14D, P16B). Importing this module is enough.

Checks are read-only: they call the adapter the app really uses. In mock mode they exercise the mock adapter and the
hub labels the card "mock". Each card lists its editable `fields` (saved in the app, see `core/settings_store.py`;
secrets are stored encrypted and shown masked) and the numbered setup `steps`. The hub reports set or unset and a
masked preview, never a full secret."""

from datetime import timedelta
from pathlib import Path

import httpx

from app.core.db import db
from app.core.ids import now
from app.core.integrations import field, register
from app.core.settings_store import define, get_setting

TILE_FALLBACK = "https://tile.openstreetmap.org/0/0/0.png"
BACKEND_DIR = Path(__file__).resolve().parents[2]


def _link(label: str, url: str) -> dict:
    return {"label": label, "url": url}


async def _inbound(coll: str, field_name: str, label: str) -> dict:
    last = await db[coll].find_one({}, {field_name: 1}, sort=[(field_name, -1)])
    day = await db[coll].count_documents({field_name: {"$gte": now() - timedelta(days=1)}})
    return {"label": label, "last_received": (last or {}).get(field_name), "count_24h": day}


def tiles_url() -> str | None:
    return get_setting("MAP_TILES_URL") or get_setting("REACT_APP_MAP_TILES_URL")


def public_config() -> dict:
    """Non-secret values the web app needs at run time (map tiles, Bloom embed addresses). Empty = use the built-in."""
    return {"map_tiles_url": tiles_url() or "", "vapid_public_key": get_setting("VAPID_PUBLIC_KEY") or "",
            "connect_embed_url": get_setting("CONNECT_EMBED_URL") or get_setting("REACT_APP_CONNECT_EMBED_URL") or "",
            "engage_embed_url": get_setting("ENGAGE_EMBED_URL") or get_setting("REACT_APP_ENGAGE_EMBED_URL") or ""}


# ---- Microsoft ----

async def _check_mail():
    from app.integrations import m365
    rows = await m365.mail().list_new(limit=1)
    return {"ok": True, "detail": f"Mailbox read ok ({'Graph' if m365.mode() == 'graph' else 'mock mailbox'}), {len(rows)} waiting"}


async def _check_teams():
    from app.integrations import m365
    if m365.mode() == "graph":
        from app.integrations.m365.graph import _access_token
        await _access_token()
        return {"ok": True, "detail": "Graph sign-in ok (app-only token issued)"}
    m365.teams()
    return {"ok": True, "detail": "Mock Teams adapter ready"}


def _m365_mode() -> str:
    from app.integrations import m365
    return "live" if m365.mode() == "graph" else "mock"


ENTRA = _link("Entra app registrations", "https://entra.microsoft.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade")
GRAPH_PERMS = _link("Graph permissions reference", "https://learn.microsoft.com/en-us/graph/permissions-reference")


def _graph_fields(extra: list[dict], shared: bool = False) -> list[dict]:
    """The Microsoft 365 settings. `shared=True` (every Microsoft card after the mail card, P27 FLOW3-R3) leaves out the tenant,
    client and secret (and the mode): they are entered once on the Microsoft 365 mail card and every card reads the same
    saved names, so no setting is renamed."""
    if shared:
        return list(extra)
    return [
        field("M365_MODE", "Mode", choices=["mock", "graph"], default="mock", optional=True,
              help="Mock keeps mail and Teams inside the app for demos. Graph talks to your Microsoft 365 tenant."),
        field("GRAPH_TENANT_ID", "Directory (tenant) ID", placeholder="00000000-0000-0000-0000-000000000000",
              help="From the app registration's Overview page."),
        field("GRAPH_CLIENT_ID", "Application (client) ID", placeholder="00000000-0000-0000-0000-000000000000",
              help="From the same Overview page."),
        field("GRAPH_CLIENT_SECRET", "Client secret value", secret=True, help="The secret's Value column, not its Secret ID."),
        *extra,
    ]


register("m365_mail", "Microsoft 365 mail", "Microsoft", mode_fn=_m365_mode, check=_check_mail, icon="mail",
         fields=_graph_fields([field("GRAPH_MAILBOX", "Shared mailbox address", placeholder="sales@yourcompany.com",
                                     help="The mailbox the AI reads RFQs from and replies out of.")]),
         blurb="Reads the shared mailbox for the inbox and RFQ pipeline, and sends replies.",
         docs="Mock mode keeps mail in MongoDB and needs nothing. Live needs an Entra app registration with Mail.ReadWrite "
              "and Mail.Send application permissions and admin consent.",
         steps=[
             "Sign in to the Microsoft Entra admin center as an administrator of your Microsoft 365 tenant and open Identity, Applications, App registrations, New registration.",
             "Name it \"JB Elite One\", choose \"Accounts in this organizational directory only\", leave Redirect URI empty and press Register.",
             "On the Overview page copy the Directory (tenant) ID and the Application (client) ID into the fields on the right.",
             "Open Certificates and secrets, New client secret, pick the longest expiry and copy the Value straight away (it is shown once). Paste it as the client secret.",
             "Open API permissions, Add a permission, Microsoft Graph, Application permissions, and add Mail.ReadWrite and Mail.Send.",
             "Press \"Grant admin consent\" and check that both permissions show a green tick.",
             "Recommended: in Exchange Online PowerShell run New-ApplicationAccessPolicy so the app can only reach the one shared mailbox.",
             "Type the shared mailbox address, set Mode to graph, press Save, then Test. It should say \"Mailbox read ok (Graph)\".",
         ],
         links=[ENTRA, GRAPH_PERMS,
                _link("Limit app access to one mailbox", "https://learn.microsoft.com/en-us/graph/auth-limit-mailbox-access")])

register("m365_teams", "Microsoft Teams", "Microsoft", mode_fn=_m365_mode, check=_check_teams, icon="message",
         fields=_graph_fields(shared=True, extra=[
             field("GRAPH_SUPPORT_USER", "Support account", placeholder="support@yourcompany.com",
                   help="The Teams account clients message. Replies post as this account once the reply route is chosen."),
             field("TEAMS_CLIENT_STATE", "Webhook secret (clientState)", secret=True, generate=True,
                   help="A long random string, 32 characters or more. Microsoft sends it back with every notification so we know it is genuine."),
             *[field(f"TEAMS_CHANNEL_{m.upper()}_WEBHOOK", f"{m.capitalize()} channel address", secret=True, kind="url", optional=True,
                     help="The Teams channel's incoming webhook (Workflows) address. Anyone who holds it can post to the channel, so it is kept "
                          "secret here. Alerts for this area post to it when the Teams notifications rule turns it on.")
               for m in ("sales", "finance", "service", "logistics", "hr", "approvals")],
         ]),
         inbound=lambda: _inbound("support_events", "received_at", "Teams webhook"),
         blurb="Client Support agent: Teams chat notifications in, replies out.",
         docs="Uses the same Entra app as mail plus chat read permissions. Notifications arrive at /api/support/teams/webhook.",
         steps=[
             "Use the same \"JB Elite One\" app registration as Microsoft 365 mail (or create it with steps 1 to 4 on that card) and paste the tenant ID, client ID and secret here.",
             "Open API permissions, Add a permission, Microsoft Graph, Application permissions, and add ChatMessage.Read.All and Chat.Read.All.",
             "Press \"Grant admin consent\" again and check every permission shows a green tick.",
             "Type the support account's sign-in address. This is the Teams user whose chats the agent reads.",
             "Press Generate to create the webhook secret, or paste your own random string of 32 or more characters. Never use the development default on a live system.",
             "Microsoft must reach your API over HTTPS at /api/support/teams/webhook, so the app has to be on its public address first.",
             "Set Mode to graph, press Save, then Test. It should say \"Graph sign-in ok\".",
             "Note: posting replies back into Teams is not switched on yet (the reply route is still being chosen), so the agent drafts and a person sends.",
         ],
         links=[ENTRA, GRAPH_PERMS,
                _link("Teams change notifications", "https://learn.microsoft.com/en-us/graph/teams-change-notification-in-microsoft-teams-overview")])


# ---- Bloom ----

async def _check_bloom():
    from app.integrations import bloom
    rows = await bloom.client().list_campaigns()
    return {"ok": True, "detail": f"{len(rows)} campaigns listed ({'Bloom API' if bloom.mode() == 'live' else 'mock'})"}


def _bloom_mode() -> str:
    return "live" if get_setting("BLOOM_MODE", "mock") == "live" else "mock"


def _bloom_fields(embed_name: str, embed_label: str, embed_default: str) -> list[dict]:
    return [
        field("BLOOM_MODE", "Mode", choices=["mock", "live"], default="mock", optional=True,
              help="Mock serves demo campaigns. Live uses the Bloom API once the key is saved."),
        field("BLOOM_API_KEY", "Bloom API key", secret=True, help="Issued by Bloom DevLabs for JB Elite's workspace."),
        field("BLOOM_WEBHOOK_SECRET", "Webhook signing secret", secret=True, generate=True,
              help="Bloom signs every event it sends to us with this secret. Use the same value on both sides. 32 characters or more."),
        field(embed_name, embed_label, kind="url", optional=True, placeholder=embed_default,
              help="Optional. Leave empty to open the product at its normal address."),
    ]


# P27 (FLOW3-R3): Bloom Connect has one card (messaging API below), which also holds the Connect page's embed address;
# the separate "Bloom Connect (page)" card went because it was fed by the same Bloom settings as Engage.
for _k, _n, _blurb, _embed in (
        ("bloom_engage", "Bloom Engage", "Outbound campaigns and LinkedIn messaging, embedded in the app.",
         ("ENGAGE_EMBED_URL", "Engage embed address", "https://app.engage.bybloomlabs.com")),):
    register(_k, _n, "Messaging", mode_fn=_bloom_mode, check=_check_bloom, icon="megaphone", blurb=_blurb,
             fields=_bloom_fields(*_embed),
             inbound=lambda: _inbound("bloom_events", "received_at", "Bloom webhook"),
             docs="Mock mode serves demo campaigns. Live needs the Bloom API key and the shared webhook secret.",
             steps=[
                 "Ask Bloom DevLabs for JB Elite's workspace API key. It is issued per workspace and shown once.",
                 "Paste the API key here and press Save. It is stored encrypted and only a masked preview is shown afterwards.",
                 "Press Generate to create a webhook secret (or paste the one Bloom gives you) and save it. In Bloom, set the same secret on the webhook that points to https://your-api-address/api/marketing/bloom/webhook.",
                 "Optional: if the product refuses to open inside the app, put a framing-friendly address in the embed field. Leave it empty otherwise.",
                 "Set Mode to live, press Save, then Test. It should list the campaigns of your workspace.",
                 "Until Bloom confirms the live API, keep Mode on mock: the live connection reports \"needs Bloom API key\" and will show as failing.",
             ],
             links=[_link("Bloom Connect", "https://app.connect.bybloomlabs.com"),
                    _link("Bloom Engage", "https://app.engage.bybloomlabs.com")])


# ---- Bloom Connect messaging API (P26B) ----

async def _check_connect_api():
    from app.integrations import bloom_connect
    cl = bloom_connect.client()
    res = await cl.ping()
    hooks = await cl.list_webhooks()
    mine = [w for w in hooks if w.get("name") == "JB Elite One"]
    hook = "webhook registered" if mine and get_setting("BLOOM_CONNECT_WEBHOOK_SECRET") else "webhook NOT registered (press Register webhook)"
    return {"ok": True, "detail": f"Connected ({'Connect API' if bloom_connect.mode() == 'live' else 'mock'}), balance {res.get('balance')} credits, {hook}"}


def _connect_mode() -> str:
    return "live" if get_setting("BLOOM_CONNECT_MODE", "mock") == "live" else "mock"


define("BLOOM_CONNECT_WEBHOOK_ID")  # kept by Register webhook, not edited by hand
define("BLOOM_CONNECT_WEBHOOK_URL", kind="url")

register("bloom_connect_api", "Bloom Connect", "Messaging", mode_fn=_connect_mode, check=_check_connect_api,
         icon="message",
         blurb="Bloom Connect in one place: JB Elite reads and replies to customer threads, logs visit notes, and shows Connect's chats and contacts in the Deal Room.",
         fields=[
             field("BLOOM_CONNECT_MODE", "Mode", choices=["mock", "live"], default="mock", optional=True,
                   help="Mock keeps realistic demo chats inside the app. Live calls the Connect API."),
             field("BLOOM_CONNECT_API_KEY", "Connect API key", secret=True,
                   help="From Connect, Settings, Integrations, API Access. API access must be on for your plan."),
             field("BLOOM_CONNECT_BASE_URL", "API address", kind="url", optional=True,
                   placeholder="https://api.connect.bybloomlabs.com/v1", help="Leave empty to use the standard address."),
             field("BLOOM_CONNECT_WEBHOOK_SECRET", "Webhook signing secret", secret=True, optional=True,
                   help="Filled in by Register webhook. Paste it only if you made the webhook in Connect yourself."),
             field("CONNECT_EMBED_URL", "Connect page address", kind="url", optional=True, placeholder="https://app.connect.bybloomlabs.com",
                   help="Where the Deal Room's Connect tab loads from. Optional: leave empty to use Connect's normal address; set a framing-friendly one if the page refuses to load."),
         ],
         inbound=lambda: _inbound("connect_events", "received_at", "Connect webhook"),
         docs="Mock mode never touches the network. Live needs the API key, then Register webhook so Connect can send events "
              "(new messages, human alerts, tasks, bookings, credits) to https://your-api-address/api/connect/webhook.",
         steps=[
             "In Bloom Connect open Settings, Integrations, API Access and create an API key. API access is a paid feature; a 403 means the plan does not include it.",
             "Paste the key here and press Save. It is stored encrypted and only a masked preview is shown afterwards.",
             "Set Mode to live, press Save, then Test. It should report the credit balance.",
             "Press Register webhook. JB Elite creates the subscription in Connect (its URL must be a public https address) and keeps the signing secret for you.",
             "Press Test again: it should say the webhook is registered. Send yourself a WhatsApp message to see it arrive in Sales, Marketing and the customer's Chats tab.",
         ],
         links=[_link("Connect API docs", "https://docs.connect.bybloomlabs.com/api/getting-started"),
                _link("Connect webhooks", "https://docs.connect.bybloomlabs.com/integrations/webhooks")])


# ---- AI providers ----

AI_PROVIDERS = [
    ("anthropic", "Anthropic Claude"),
    ("openai", "OpenAI"),
    ("opencode", "OpenCode"),
    ("openrouter", "OpenRouter"),
    ("mock", "Mock AI"),
]


def _router():
    try:
        from app.ai import router as ai_router
        if hasattr(ai_router, "provider_status") and hasattr(ai_router, "test_provider"):
            return ai_router
    except ImportError:
        pass
    return None


async def _provider_row(key: str) -> dict | None:
    r = _router()
    if r:
        for p in await r.provider_status():
            if p.get("key") == key:
                return p
        return None
    from app.ai import provider
    if key == "mock":
        return {"key": key, "configured": True, "mode": "mock"}
    if key == "anthropic":
        live = provider.ai_provider() == "claude" and provider.has_credentials()
        return {"key": key, "configured": provider.has_credentials(), "mode": "live" if live else "off"}
    return None


def _ai_mode(key: str):
    async def mode():
        row = await _provider_row(key)
        if not row or not row.get("configured"):
            return "off"
        return "mock" if row.get("mode") == "mock" or key == "mock" else "live"
    return mode


def _ai_check(key: str):
    async def check():
        r = _router()
        if r:
            res = await r.test_provider(key)
            return {"ok": bool(res.get("ok")), "detail": res.get("detail") or ""}
        from app.ai.provider import MockProvider, get_provider
        p = MockProvider() if key == "mock" else get_provider()
        out = await p.complete("You answer in one word.", "Reply with the word ok.", fast=True)
        return {"ok": bool(out.get("text")), "detail": f"{getattr(p, 'name', key)} replied"}
    return check


AI_SWITCH = field("AI_PROVIDER", "AI mode", choices=["mock", "claude", "auto"], default="mock", optional=True,
                  help="Shared by every provider. Mock keeps all AI on the built-in stand-in. Auto uses every provider "
                       "you have set up, in the order set in Rules and approvals. Claude uses Anthropic first.")
ROUTING_STEP = ("Set AI mode to Auto, press Save, then Test. One tiny prompt is sent. Which provider answers which task is set in "
                "Rules and approvals, rule \"AI provider routing\".")

register("ai_anthropic", "Anthropic Claude", "AI", mode_fn=_ai_mode("anthropic"), check=_ai_check("anthropic"), icon="sparkles",
         blurb="Claude models for the assistant, drafting, sorting and reading receipts and PDFs.",
         docs="Needs an Anthropic API key. Usage is billed to that account.",
         fields=[AI_SWITCH,
                 field("ANTHROPIC_API_KEY", "API key", secret=True, placeholder="sk-ant-...", help="Starts with sk-ant-."),
                 field("AI_MODEL", "Main model", default="claude-opus-5-5", optional=True, help="Used for drafting and agent turns."),
                 field("AI_MODEL_FAST", "Fast model", default="claude-haiku-5-5", optional=True, help="Used for sorting and short answers.")],
         steps=["Sign in to the Anthropic Console with the account in JB Elite's name and open Settings, API keys.",
                "Press Create Key, name it \"JB Elite One\" and pick the workspace you want billed.",
                "Copy the key now. It starts with sk-ant- and is shown only once.",
                "Paste it into the API key field. Leave the models on their defaults unless Anthropic retires one.",
                ROUTING_STEP,
                "Watch spend in Control Room, AI usage. Set a monthly spend limit in the Console as a safety net."],
         links=[_link("Anthropic Console, API keys", "https://console.anthropic.com/settings/keys"),
                _link("API getting started", "https://docs.anthropic.com/en/api/getting-started"),
                _link("Model list", "https://docs.anthropic.com/en/docs/about-claude/models")])

register("ai_openai", "OpenAI", "AI", mode_fn=_ai_mode("openai"), check=_ai_check("openai"), icon="sparkles", optional=True,
         blurb="GPT models as a second opinion or a fallback when Claude is unavailable.",
         docs="Needs an OpenAI API key with billing credit.",
         fields=[AI_SWITCH,
                 field("OPENAI_API_KEY", "API key", secret=True, placeholder="sk-...", help="Starts with sk-."),
                 field("OPENAI_MODEL", "Main model", default="gpt-5", optional=True),
                 field("OPENAI_MODEL_FAST", "Fast model", default="gpt-5-mini", optional=True),
                 field("OPENAI_BASE_URL", "Base address", kind="url", optional=True, placeholder="https://api.openai.com/v1",
                       help="Only for Azure OpenAI or a proxy. Leave empty for OpenAI itself.")],
         steps=["Sign in to the OpenAI platform and make sure the organization has billing credit (Settings, Billing).",
                "Open API keys and press Create new secret key. Name it \"JB Elite One\" and give it access to the Chat completions endpoint only.",
                "Copy the key now. It is shown once.",
                "Paste it into the API key field. Change the models only if you want a different tier.",
                ROUTING_STEP],
         links=[_link("OpenAI API keys", "https://platform.openai.com/api-keys"),
                _link("Quickstart", "https://platform.openai.com/docs/quickstart"),
                _link("Models", "https://platform.openai.com/docs/models")])

register("ai_opencode", "OpenCode", "AI", mode_fn=_ai_mode("opencode"), check=_ai_check("opencode"), icon="sparkles", optional=True,
         blurb="Open models (GLM, DeepSeek, Kimi, Qwen, MiniMax) through an OpenCode Go plan or OpenCode credits.",
         docs="Uses your OpenCode API key. Go plan: https://opencode.ai/inference/go, billed to the Go allowance (5-hour and weekly "
              "limits apply). Credits: https://opencode.ai/inference/openai/v1, billed to the pay-as-you-go balance.",
         fields=[AI_SWITCH,
                 field("OPENCODE_API_KEY", "API key", secret=True, help="Your personal OpenCode API key (a Go subscriber's key works)."),
                 field("OPENCODE_PLAN", "Billing", choices=["go", "credits"], default="go", optional=True,
                       help="go uses your Go subscription allowance; credits uses the pay-as-you-go balance."),
                 field("OPENCODE_BASE_URL", "Base address", kind="url", optional=True,
                       help="Leave empty. It follows the billing choice; only set it for a custom endpoint."),
                 field("OPENCODE_MODEL", "Main model", default="glm-5.3", optional=True,
                       help="A Go model id from https://opencode.ai/inference/go/v1/models, like glm-5.3 or kimi-k3."),
                 field("OPENCODE_MODEL_FAST", "Fast model", default="deepseek-v4.1-flash", optional=True,
                       help="Used for sorting and short answers.")],
         steps=["Sign in at opencode.ai and open the console. Go, API: create an API key (or reuse the one you have).",
                "Paste it into the API key field and keep Billing on go (choose credits only if you pay as you go).",
                "Keep the default models unless you want others from the Go model list.",
                ROUTING_STEP],
         links=[_link("OpenCode console", "https://opencode.ai/console"), _link("Go API docs", "https://opencode.ai/docs/go/"),
                _link("Go models", "https://opencode.ai/inference/go/v1/models")])

register("ai_openrouter", "OpenRouter", "AI", mode_fn=_ai_mode("openrouter"), check=_ai_check("openrouter"), icon="sparkles", optional=True,
         blurb="One key for hundreds of models from many labs, with automatic routing and one invoice.",
         docs="Needs an OpenRouter API key with credit. OpenAI-compatible at https://openrouter.ai/api/v1.",
         fields=[AI_SWITCH,
                 field("OPENROUTER_API_KEY", "API key", secret=True, placeholder="sk-or-...", help="Starts with sk-or-."),
                 field("OPENROUTER_MODEL", "Main model", default="anthropic/claude-sonnet-4.5", optional=True,
                       help="A model slug from the OpenRouter Models page, like openai/gpt-5."),
                 field("OPENROUTER_MODEL_FAST", "Fast model", default="anthropic/claude-haiku-4.5", optional=True),
                 field("OPENROUTER_SITE_URL", "Your site address", kind="url", optional=True, placeholder="https://app.jbelite.com",
                       help="Optional. Sent as HTTP-Referer so your usage is attributed to the site on OpenRouter."),
                 field("OPENROUTER_APP_NAME", "App name", default="JB Elite One", optional=True,
                       help="Optional. Sent as X-Title next to the site address.")],
         steps=["Sign in to OpenRouter and add credit under Credits.",
                "Open Settings, Keys, press Create key, name it \"JB Elite One\" and set a credit limit if you want a hard cap.",
                "Copy the key now. It starts with sk-or- and is shown once.",
                "Paste it into the API key field.",
                "Open the Models page, pick the models you want and copy their slugs into the main and fast model fields.",
                "Optional: fill the site address and app name so OpenRouter shows your usage under your own name.",
                ROUTING_STEP],
         links=[_link("OpenRouter keys", "https://openrouter.ai/settings/keys"), _link("Models", "https://openrouter.ai/models"),
                _link("Quickstart", "https://openrouter.ai/docs/quickstart")])

register("ai_mock", "Mock AI", "AI", mode_fn=_ai_mode("mock"), check=_ai_check("mock"), icon="sparkles", config_names=[],
         blurb="Built-in stand-in used for tests, demos and as the last fallback.",
         docs="Needs no setup.", fields=[],
         steps=["Nothing to set up. It answers from fixed rules so demos and tests never call a paid service.",
                "It is always the last fallback, so the app keeps working if every real provider fails."])


# ---- Money ----

async def _check_bank():
    from app.integrations.banks import get_bank
    rows = await get_bank("mock").fetch({"company_id": "_probe", "currency": "PHP"}, "2000-01-01")
    return {"ok": isinstance(rows, list), "detail": f"Mock bank feed answered ({len(rows)} lines)"}


register("banks", "Bank feeds", "Money", mode_fn=lambda: "mock", check=_check_bank, icon="bank", optional=True,
         blurb="Statement import is the default; an API feed is used only where the bank offers one.",
         docs="Only the mock adapter exists. Upload statements in Finance, Bank reconciliations until a bank adapter is built.",
         fields=[field("BANK_API_URL", "Bank API address", kind="url", optional=True, help="Saved now, used once a bank adapter exists."),
                 field("BANK_API_KEY", "Bank API key", secret=True, optional=True, help="Saved now, used once a bank adapter exists.")],
         steps=["You do not need anything here to reconcile. Upload the bank's CSV statement in Finance, Bank reconciliations.",
                "If a bank offers an API (BDO, BPI, UnionBank and others do for business accounts), ask for the API documentation and credentials.",
                "Save the address and key here now so they are ready. A bank adapter still has to be built against that bank's documentation.",
                "Test runs the built-in demo feed, so a green result proves our code, not the bank."],
         links=[_link("UnionBank developer portal", "https://developer.unionbankph.com")])


async def _check_fx():
    from app.core.dates import local_today
    from app.integrations.fx import get_source
    src = get_source()
    rates = await src.fetch(local_today())
    return {"ok": True, "detail": f"{src.name}: {len(rates)} rates" + ("" if rates else " (none published today)")}


register("fx", "Exchange rates", "Money", mode_fn=lambda: "live" if get_setting("FX_SOURCE", "mock") == "bsp" else "mock",
         check=_check_fx, icon="coins", optional=True,
         fields=[field("FX_SOURCE", "Rate source", choices=["mock", "bsp"], default="mock", optional=True,
                       help="Mock serves fixed demo rates. BSP fetches the Bangko Sentral reference rates daily; its endpoint is not confirmed yet, so keep mock until it is.")],
         blurb="Daily BSP reference rates for multi-currency documents.",
         docs="Rates can also be entered by hand in Control Room, Exchange rates.",
         steps=["No key is needed. The BSP publishes its reference rates openly.",
                "Leave the source on mock for demos. Rates can always be typed in by hand in Control Room, Exchange rates.",
                "Switch to BSP only after Bloom has confirmed the BSP endpoint and format. The server needs outbound internet.",
                "Press Test. It should report how many rates were fetched."],
         links=[_link("BSP exchange rates", "https://www.bsp.gov.ph")])


async def _check_payroll():
    from app.integrations.payroll_tools import get_tool
    rows = await get_tool("mock").fetch_register("_probe", "2000-01")
    return {"ok": isinstance(rows, list), "detail": "Mock payroll register answered"}


register("payroll_tools", "Payroll tool", "Money", mode_fn=lambda: "mock", check=_check_payroll, icon="wallet", optional=True,
         blurb="Pulls the current payroll tool's register to compare with our payslips in the parallel run.",
         docs="Only the mock exists. CSV upload works meanwhile.",
         fields=[field("PAYROLL_TOOL_URL", "Payroll tool address", kind="url", optional=True, help="Saved now, used once an adapter exists."),
                 field("PAYROLL_TOOL_KEY", "Payroll tool API key", secret=True, optional=True, help="Saved now, used once an adapter exists.")],
         steps=["Parallel run works today by uploading the old payroll tool's register as CSV in Payroll, Parallel run.",
                "If that tool has an API, ask its vendor for read-only access and save the address and key here.",
                "An adapter still has to be built against that tool's documentation. Test runs the built-in demo register."])


# ---- Logistics ----

async def _check_courier():
    from app.integrations.couriers import get_courier
    res = await get_courier().track("lbc", "PROBE0001")
    return {"ok": bool(res), "detail": "Mock courier tracking answered"}


register("couriers", "Courier tracking", "Logistics", mode_fn=lambda: "mock" if get_setting("COURIER_MODE", "mock") == "mock" else "live",
         check=_check_courier, icon="truck", optional=True,
         blurb="Shipment tracking by carrier. Carrier emails are also read by the AI.",
         docs="Only the mock adapter exists until JB Elite names its carriers and shares API credentials.",
         fields=[field("COURIER_API_KEY", "Carrier API key", secret=True, optional=True, help="Saved now, used once a carrier adapter exists."),
                 field("COURIER_API_URL", "Carrier API address", kind="url", optional=True)],
         steps=["Carrier emails already work: forward or copy tracking notices into the shared mailbox and the AI reads them.",
                "For live tracking, open a developer account with each carrier you use (DHL, FedEx, LBC, J&T and others) and create an API key.",
                "Save the key here so it is ready. A carrier adapter still has to be built for each carrier.",
                "Test runs the built-in demo tracker."],
         links=[_link("DHL developer portal", "https://developer.dhl.com"), _link("FedEx developer portal", "https://developer.fedex.com")])


# ---- Maps ----

async def _check_tiles():
    url = tiles_url() or TILE_FALLBACK
    url = url.replace("{z}", "0").replace("{x}", "0").replace("{y}", "0").replace("{s}", "a").replace("{r}", "")
    from app.core.netguard import public_url
    if not await public_url(url):
        return {"ok": False, "detail": "The tile address must be a public http(s) address"}
    async with httpx.AsyncClient(timeout=10, follow_redirects=False, headers={"User-Agent": "jb-elite-one-healthcheck"}) as c:
        r = await c.get(url)
    return {"ok": r.status_code == 200 and r.headers.get("content-type", "").startswith("image"),
            "detail": f"Tile request answered {r.status_code}"}


register("maps", "Map tiles", "Maps", mode_fn=lambda: "live", check=_check_tiles, icon="map",
         blurb="Background map for the heat map, visits and clock-in.",
         docs="Default is OpenStreetMap, fine for demos only. For go-live use a licensed provider such as Mapbox.",
         fields=[field("MAP_TILES_URL", "Tile address", kind="url", optional=True,
                       placeholder="https://api.mapbox.com/styles/v1/mapbox/dark-v11/tiles/256/{z}/{x}/{y}@2x?access_token=pk.xxxx",
                       help="Must contain {z}, {x} and {y}. Empty uses OpenStreetMap (demo use only). Takes effect on the next page load.")],
         steps=["OpenStreetMap tiles work out of the box but are only meant for demos. For go-live use a licensed provider.",
                "Mapbox is the simplest: create an account, open Access tokens and create a public token (the default public scopes are enough).",
                "Restrict the token to your app's address under URL restrictions so nobody can reuse it.",
                "Build the address: https://api.mapbox.com/styles/v1/mapbox/dark-v11/tiles/256/{z}/{x}/{y}@2x?access_token=YOUR_TOKEN, keeping {z}, {x} and {y} exactly as written.",
                "Paste it into the tile address field, Save, then Test. It fetches the world tile.",
                "Google Maps tiles need a session token per user, so use Mapbox or any other provider that serves plain {z}/{x}/{y} tiles."],
         links=[_link("Mapbox access tokens", "https://account.mapbox.com/access-tokens/"),
                _link("Mapbox Static Tiles API", "https://docs.mapbox.com/api/maps/static-tiles/"),
                _link("OpenStreetMap tile policy", "https://operations.osmfoundation.org/policies/tiles/")])


async def _check_geocode():
    from app.integrations import geocode
    if geocode.provider() == "off":
        return {"ok": True, "detail": "Switched off: places show as rounded coordinates unless inside an office or at a customer pin"}
    label = await geocode.lookup(14.5547, 121.0244, timeout=8)  # Ayala Avenue, Makati
    if not label:
        raise RuntimeError("The provider answered but found no address for the test point")
    return {"ok": True, "detail": f"{geocode.provider()} answered: {label}"}


def _geocode_mode() -> str:
    from app.integrations import geocode
    return "off" if geocode.provider() == "off" else "live"


register("geocode", "Reverse geocoding", "Maps", mode_fn=_geocode_mode, check=_check_geocode, icon="map", optional=True,
         blurb="Turns a clock-in, story or visit location into a street address such as \"Ayala Ave, Bel-Air, Makati City\".",
         docs="Order of the place label: inside an office fence, then at a customer's map pin, then this address lookup, then "
              "coordinates. The coordinates of each clock-in or post are sent to the provider you choose here; results are "
              "cached by place (about 25 m) for 90 days so a spot is never looked up twice. Nominatim (OpenStreetMap) is free "
              "and fine for demos, but its policy allows one request a second and no bulk use. Use Google or Mapbox at go-live.",
         fields=[field("GEOCODE_PROVIDER", "Provider", choices=list(("nominatim", "google", "mapbox", "off")), default="nominatim",
                       optional=True, help="Nominatim is for dev and demo. Off keeps coordinates only."),
                 field("GEOCODE_GOOGLE_KEY", "Google Geocoding API key", secret=True, optional=True,
                       help="Only for provider google."),
                 field("GEOCODE_MAPBOX_TOKEN", "Mapbox access token", secret=True, optional=True,
                       help="Only for provider mapbox. A token with the geocoding scope.")],
         steps=["Nominatim needs nothing: leave the provider on nominatim for demos. It is rate limited to one request a second.",
                "For go-live pick Google or Mapbox. Google: in Google Cloud Console enable the Geocoding API, create an API key and restrict it to that API and to your server address.",
                "Mapbox: create an account, open Access tokens and create a secret or public token that allows geocoding, then paste it as the Mapbox token.",
                "Choose the provider, paste its key, press Save, then Test. It looks up a point on Ayala Avenue, Makati and shows the address it found.",
                "Privacy: the coordinates of clock-ins, stories and visits are sent to the provider you choose. Tell staff in the privacy notice."],
         links=[_link("Nominatim usage policy", "https://operations.osmfoundation.org/policies/nominatim/"),
                _link("Google Geocoding API", "https://developers.google.com/maps/documentation/geocoding/get-started"),
                _link("Mapbox Geocoding API", "https://docs.mapbox.com/api/search/geocoding/")])


# ---- Data ----

async def _check_market():
    from app.integrations.market import get_source
    rows = await get_source("mock_public").fetch()
    return {"ok": True, "detail": f"Mock market feed returned {len(rows)} items"}


register("market", "Market feed", "Data", mode_fn=lambda: "mock", check=_check_market, icon="trending", optional=True,
         blurb="Public and licensed market news for the Intelligence briefs.",
         docs="Only the mock exists until JB Elite approves a feed.",
         fields=[field("MARKET_FEED_URL", "Feed address", kind="url", optional=True, help="Saved now, used once a feed is approved."),
                 field("MARKET_FEED_KEY", "Feed API key", secret=True, optional=True, help="Saved now, used once a feed is approved.")],
         steps=["Intelligence works on the built-in public sample until a feed is approved.",
                "When JB Elite approves a licensed news or company-signal feed, ask the vendor for an API key and the feed address.",
                "Save them here. The adapter contract is in app/integrations/market/base.py.",
                "Test runs the built-in sample."])


async def _check_machines():
    from app.integrations import machines
    path = Path(machines.__file__).parent / "samples" / "th-5800-sample.csv"
    rows = machines.parse("TH-5800", path.name, path.read_bytes())
    return {"ok": bool(rows), "detail": f"Parsed the TH-5800 sample into {len(rows)} rows; models: {', '.join(machines.supported())}"}


register("machine_exports", "Machine exports", "Data", mode_fn=lambda: "mock", check=_check_machines, icon="cpu", optional=True,
         blurb="CSV exports from handlers into the machine AI.", docs="Layouts are placeholders until JB Elite sends real exports.",
         fields=[],
         steps=["Nothing to paste here. Machine exports are uploaded as files on each machine's page in Service, Machines.",
                "The parsers currently understand the sample layouts. When JB Elite sends real exports from the handlers, the layouts are adjusted.",
                "Test parses a bundled sample file and reports how many rows it read."])


async def _check_transcribe():
    from app.ai import transcribe
    res = await transcribe.transcribe(b"probe", "audio/webm", customer_name="Probe")
    return {"ok": bool(res.get("text")), "detail": f"Provider {res.get('provider')} returned a transcript"}


register("transcription", "Speech to text", "Data",
         mode_fn=lambda: "mock" if get_setting("TRANSCRIBE_PROVIDER", "mock") == "mock" else "live",
         check=_check_transcribe, icon="mic", optional=True, blurb="Turns visit recordings into text.",
         docs="Only the mock exists; the real provider is not chosen yet.",
         fields=[field("TRANSCRIBE_API_KEY", "Provider API key", secret=True, optional=True, help="Saved now, used once a provider is wired in.")],
         steps=["Visit minutes work today on a built-in sample transcript so the whole flow can be tried.",
                "Choose a speech-to-text provider (OpenAI Whisper, Deepgram or Google Speech are common) and create an API key.",
                "Save the key here so it is ready. The provider itself still has to be wired in.",
                "Test runs the built-in sample."],
         links=[_link("OpenAI speech to text", "https://platform.openai.com/docs/guides/speech-to-text")])


# ---- Messaging ----

async def _check_push():
    from app.integrations import push
    if push.mode() == "expo":
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get("https://exp.host/--/api/v2/push/send")
        return {"ok": r.status_code < 500, "detail": f"Expo push service answered {r.status_code}"}
    n = await db.devices.count_documents({})
    return {"ok": True, "detail": f"Mock push records only; {n} registered devices"}


register("push", "Expo push", "Messaging", mode_fn=lambda: "live" if get_setting("PUSH_MODE", "mock") == "expo" else "mock",
         check=_check_push, icon="bell", blurb="Push notifications to the field app through Expo.",
         docs="Mock records pushes only. Expo mode sends through Expo's push service.",
         fields=[field("PUSH_MODE", "Mode", choices=["mock", "expo"], default="mock", optional=True,
                       help="Mock only records pushes in the outbox. Expo sends them to phones."),
                 field("EXPO_ACCESS_TOKEN", "Expo access token", secret=True, optional=True,
                       help="Only needed when the Expo project has enhanced push security switched on.")],
         steps=["Sign in to expo.dev with the account that owns the JB Elite mobile project.",
                "Optional but recommended: open the project's settings and turn on enhanced push notification security so only your server can send.",
                "Open Account settings, Access tokens, press Create token, name it \"JB Elite One server\" and copy it. It is shown once.",
                "Paste it as the access token (leave it empty if you did not turn on enhanced security).",
                "Set Mode to expo, press Save, then Test. It should say the Expo push service answered.",
                "Phones register themselves when staff sign in to the app. Apple and Google push keys live in the EAS project, not here."],
         links=[_link("Expo access tokens", "https://expo.dev/settings/access-tokens"),
                _link("Sending notifications", "https://docs.expo.dev/push-notifications/sending-notifications/"),
                _link("Push security", "https://docs.expo.dev/push-notifications/sending-notifications/#additional-security")])


async def _check_web_push():
    from app.integrations import webpush
    n = await db.web_push_subscriptions.count_documents({})
    if webpush.configured():
        return {"ok": True, "detail": f"Keys saved; {n} browsers and installed apps subscribed"}
    return {"ok": True, "detail": f"No keys yet: web pushes are only recorded in the outbox; {n} subscribed"}


def _web_push_mode() -> str:
    from app.integrations import webpush
    return webpush.mode()


register("web_push", "Web push", "Messaging", mode_fn=_web_push_mode,
         check=_check_web_push, icon="bell",
         blurb="Notifications to browsers and the installed web app, even when the app is closed.",
         docs="Without keys, web pushes are only recorded in the outbox. Generate the keys once and people can allow notifications.",
         fields=[field("VAPID_PUBLIC_KEY", "Public key", kind="text", optional=True,
                       help="Shared with browsers so they can subscribe. Press Generate keys below to create the pair."),
                 field("VAPID_PRIVATE_KEY", "Private key", secret=True, optional=True,
                       help="Stays on the server. Generating new keys replaces both and people must allow notifications again."),
                 field("VAPID_SUBJECT", "Contact address", optional=True, placeholder="mailto:it@yourcompany.com",
                       help="Optional. A mailto: or https: address the push services can reach if there is a problem.")],
         steps=["Press Generate keys. It creates the key pair and saves both.",
                "Press Test. It should say the keys are saved.",
                "People are asked to allow notifications after they install the app or after their first approval or assignment.",
                "On iPhone and iPad, notifications only work once the app is added to the Home Screen (Share, then Add to Home Screen)."])


async def _check_email():
    from app.integrations import smtp
    if smtp.enabled():
        where = await smtp.probe()
        return {"ok": True, "detail": f"Signed in to {where}; nothing was sent"}
    return {"ok": True, "detail": "Mock outbox: messages are recorded, not sent"}


def _email_mode() -> str:
    from app.integrations import smtp
    return "live" if (smtp.enabled() or _m365_mode() == "live") else "mock"


register("email_sending", "Email sending", "Messaging", mode_fn=_email_mode, check=_check_email, icon="send",
         blurb="Outgoing email: portal invites, reminders and replies. Uses Microsoft 365 when it is live, otherwise SMTP.",
         docs="If Microsoft 365 mail is live it sends everything. Otherwise set Mode to smtp and fill in the server.",
         fields=[field("EMAIL_MODE", "Mode", choices=["mock", "smtp"], default="mock", optional=True,
                       help="Mock records emails in the outbox without sending. Ignored while Microsoft 365 mail is live."),
                 field("SMTP_HOST", "SMTP server", placeholder="smtp.resend.com"),
                 field("SMTP_PORT", "Port", kind="number", default="587", optional=True, help="587 for STARTTLS, 465 for SSL."),
                 field("SMTP_SECURITY", "Security", choices=["starttls", "ssl", "none"], default="starttls", optional=True),
                 field("SMTP_USER", "Username", placeholder="resend", optional=True),
                 field("SMTP_PASSWORD", "Password or API key", secret=True, optional=True),
                 field("SMTP_FROM", "From address", placeholder="JB Elite <no-reply@yourcompany.com>", optional=True),
                 field("PORTAL_BASE_URL", "App address for links", kind="url", optional=True, placeholder="https://app.yourcompany.com",
                       help="Where invite links in emails point. Empty uses the address the admin is on.")],
         steps=["If you use Microsoft 365 mail, you do not need this card: set up Microsoft 365 mail and everything sends through it.",
                "Otherwise pick an email provider (Resend, Postmark, SendGrid, Amazon SES, or your own mail server) and verify your sending domain there.",
                "In the provider, create SMTP credentials or an API key and note the SMTP server, port, username and password.",
                "Paste them here: server, port (587 with STARTTLS is the usual), username and the password or key.",
                "Type the From address on your verified domain, for example JB Elite <no-reply@yourcompany.com>.",
                "Set Mode to smtp, press Save, then Test. It signs in to the server and sends nothing.",
                "Fill the app address so invite links point to your real site."],
         links=[_link("Resend SMTP", "https://resend.com/docs/send-with-smtp"),
                _link("Postmark SMTP", "https://postmarkapp.com/developer/user-guide/send-email-with-smtp"),
                _link("Amazon SES SMTP", "https://docs.aws.amazon.com/ses/latest/dg/send-email-smtp.html")])


async def _check_outbox():
    n = await db.outbox.count_documents({}, limit=1)
    return {"ok": True, "detail": "Outbox collection readable" + (" (has messages)" if n else "")}


register("email_outbox", "Outbox log", "Messaging", mode_fn=lambda: "live", config_names=[], check=_check_outbox, icon="inbox",
         inbound=lambda: _inbound("outbox", "at", "Messages queued"), fields=[],
         blurb="Every outbound email and push is recorded here, whether it was sent or only recorded.",
         docs="Nothing to set up.",
         steps=["Nothing to set up. Every email and push is written here first, so you can always see what the system tried to send.",
                "Messages marked mock_sent were recorded only. Messages marked sent went out through Microsoft 365, SMTP or Expo."])


# ---- Monitoring ----

def _bugsmash_mode() -> str:
    return "off"  # the build-time switch lives in the web app; the page reads it in the browser


async def _check_bugsmash():
    return {"ok": True, "detail": "Frontend-only: the widget is switched on in frontend/.env at build time", "skipped": True}


register("bugsmash", "BugSmash review widget", "Monitoring", mode_fn=_bugsmash_mode, check=_check_bugsmash, icon="bug", optional=True,
         frontend_env=["REACT_APP_BUGSMASH_ENABLED", "REACT_APP_BUGSMASH_PROJECT_ID", "REACT_APP_BUGSMASH_VERSION"],
         blurb="Lets reviewers pin comments on pages during a review window. Staff app only, off by default.",
         docs="Configured in frontend/.env at build time, so it is shown here read-only.",
         fields=[],
         steps=["BugSmash is built into the web app, so it is configured when the app is built, not from this page. The values on the right show what this build has.",
                "To turn it on for a review window, set REACT_APP_BUGSMASH_ENABLED=true and REACT_APP_BUGSMASH_PROJECT_ID to your BugSmash project id in frontend/.env, then rebuild and deploy.",
                "Optional: REACT_APP_BUGSMASH_VERSION pins the project version reviewers see.",
                "Privacy: while on, the widget sends each page's contents to BugSmash. Turn it on only for review windows and never at go-live."])


# ---- Core ----

async def _check_mongo():
    await db.command("ping", maxTimeMS=2000)
    return {"ok": True, "detail": "MongoDB answered ping"}


register("mongodb", "MongoDB", "Core", mode_fn=lambda: "live", check=_check_mongo, icon="database",
         blurb="The primary database.", docs="Set in the server environment.",
         fields=[field("MONGO_URL", "Connection string", readonly=True, help="Server environment only. Contains the database password, so it is never shown."),
                 field("DB_NAME", "Database name", readonly=True, help="Server environment only.")],
         steps=["The database connection is set in the server environment (backend/.env, or the hosting dashboard), never from this page, because the app needs it to start.",
                "Keep free disk space on the database server and rotate its log file.",
                "Test sends a ping and reports whether the database answered."],
         links=[_link("MongoDB connection strings", "https://www.mongodb.com/docs/manual/reference/connection-string/")])


def _backup_dir() -> Path:
    raw = get_setting("BACKUP_DIR", "backups")
    p = Path(raw)
    return p if p.is_absolute() else BACKEND_DIR.parent / p


def _backup_mode() -> str:
    return "live" if _backup_dir().is_dir() else "off"


async def _check_backups():
    d = _backup_dir()
    files = sorted(d.glob("jb-*.archive.gz"), key=lambda f: f.stat().st_mtime, reverse=True) if d.is_dir() else []
    if not files:
        return {"ok": False, "detail": f"No backup archive found in {d.name}/. Run backend/scripts/backup.sh on a schedule."}
    age_h = (now().timestamp() - files[0].stat().st_mtime) / 3600
    size = files[0].stat().st_size / 1_000_000
    if age_h > 36:
        return {"ok": False, "detail": f"Newest backup is {age_h / 24:.1f} days old ({size:.1f} MB). It should be under 36 hours."}
    return {"ok": True, "detail": f"Newest backup {age_h:.0f} hours old, {size:.1f} MB, {len(files)} kept"}


register("backups", "Backups", "Core", mode_fn=_backup_mode, check=_check_backups, icon="archive", optional=True,
         blurb="Checks that a recent database backup exists. Read-only health.",
         docs="backend/scripts/backup.sh writes jb-*.archive.gz files. This card looks for the newest one.",
         fields=[field("BACKUP_DIR", "Backup folder", optional=True, placeholder="backups",
                       help="Where backup.sh writes its archives. A relative path starts at the project folder.")],
         steps=["On a managed database (Emergent or Atlas), turn on the provider's automatic backups and keep this card for self-run backups.",
                "For your own server, run backend/scripts/backup.sh every night (cron or a scheduler). It writes one jb-DATE.archive.gz per run and removes old ones.",
                "Type the folder the script writes to. A relative path starts at the project folder.",
                "Keep FIELD_ENCRYPTION_KEY somewhere safe and separate: encrypted fields (MFA secrets and every key saved on this page) cannot be restored without it.",
                "Test passes when the newest archive is under 36 hours old."])


from app.integrations import registrations_m365 as _registrations_m365  # noqa: E402,F401  P26D cards
from app.integrations import mcp_hub as _mcp_hub  # noqa: E402,F401  P26C MCP server cards
