"""Registers every adapter with the integrations hub (P14D). Importing this module is enough.

Checks are read-only: they call the adapter the app really uses. In mock mode they exercise the mock adapter and the
hub labels the card "mock". Config lists hold variable NAMES only; the hub reports set or unset, never values."""

import os
from datetime import timedelta
from pathlib import Path

import httpx

from app.core import config
from app.core.db import db
from app.core.ids import now
from app.core.integrations import register

TILE_FALLBACK = "https://tile.openstreetmap.org/0/0/0.png"


def _mode(var: str, live: str, default: str = "mock") -> str:
    return "live" if os.environ.get(var, default) == live else "mock"


async def _inbound(coll: str, field: str, label: str) -> dict:
    last = await db[coll].find_one({}, {field: 1}, sort=[(field, -1)])
    day = await db[coll].count_documents({field: {"$gte": now() - timedelta(days=1)}})
    return {"label": label, "last_received": (last or {}).get(field), "count_24h": day}


# ---- Microsoft 365 ----

async def _check_mail():
    from app.integrations import m365
    rows = await m365.mail().list_new(limit=1)
    return {"ok": True, "detail": f"Mailbox read ok ({'Graph' if m365.M365_MODE == 'graph' else 'mock mailbox'}), {len(rows)} waiting"}


async def _check_teams():
    from app.integrations import m365
    if m365.M365_MODE == "graph":
        from app.integrations.m365.graph import _access_token
        await _access_token()
        return {"ok": True, "detail": "Graph sign-in ok (app-only token issued)"}
    m365.teams()
    return {"ok": True, "detail": "Mock Teams adapter ready"}


GRAPH_NAMES = ["M365_MODE", "GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"]


def _m365_mode() -> str:
    from app.integrations import m365
    return "live" if m365.M365_MODE == "graph" else "mock"


register("m365_mail", "Microsoft 365 mail", "Microsoft 365", mode_fn=_m365_mode,
         config_names=GRAPH_NAMES + ["GRAPH_MAILBOX"], check=_check_mail, icon="mail",
         blurb="Shared mailbox read for the inbox and RFQ pipeline, and outbound replies.",
         docs="Mock mode keeps mail in MongoDB and needs nothing. For live: set M365_MODE=graph, then GRAPH_TENANT_ID, "
              "GRAPH_CLIENT_ID and GRAPH_CLIENT_SECRET from an Entra app registration with Mail.ReadWrite and Mail.Send "
              "application permissions and admin consent, and GRAPH_MAILBOX to the shared mailbox address. "
              "The Graph path is unproven until it runs on a real tenant.")

register("m365_teams", "Microsoft 365 Teams", "Microsoft 365", mode_fn=_m365_mode,
         config_names=GRAPH_NAMES + ["GRAPH_SUPPORT_USER", "TEAMS_CLIENT_STATE"], check=_check_teams, icon="message",
         inbound=lambda: _inbound("support_events", "received_at", "Teams webhook"),
         blurb="Client Support agent: Teams chat notifications in, replies out.",
         docs="Uses the same Entra app as mail plus Chat.ReadWrite. Set GRAPH_SUPPORT_USER to the support account and "
              "TEAMS_CLIENT_STATE to a long random string (never the dev default on staging). Graph posts change "
              "notifications to /api/support/teams/webhook, so the API must be reachable over HTTPS.")


# ---- Bloom ----

async def _check_bloom():
    from app.integrations import bloom
    rows = await bloom.client().list_campaigns()
    return {"ok": True, "detail": f"{len(rows)} campaigns listed ({'Bloom API' if bloom.BLOOM_MODE == 'live' else 'mock'})"}


for _k, _n, _blurb in (("bloom_connect", "Bloom Connect", "Inbound capture and WhatsApp, embedded in the app."),
                       ("bloom_engage", "Bloom Engage", "Outbound campaigns and LinkedIn messaging, embedded in the app.")):
    register(_k, _n, "Customers and marketing", mode_fn=lambda: _mode("BLOOM_MODE", "live"),
             config_names=["BLOOM_MODE", "BLOOM_WEBHOOK_SECRET",
                           "REACT_APP_CONNECT_EMBED_URL" if _k == "bloom_connect" else "REACT_APP_ENGAGE_EMBED_URL"],
             check=_check_bloom, icon="megaphone", blurb=_blurb,
             inbound=lambda: _inbound("bloom_events", "received_at", "Bloom webhook"),
             docs="Mock mode serves demo campaigns. For live: set BLOOM_MODE=live once Bloom issues the API key, set "
                  "BLOOM_WEBHOOK_SECRET to the shared signing secret (Bloom signs events to /api/marketing/bloom/webhook), "
                  "and set the embed URL in frontend/.env so the product opens inside the app.")


# ---- AI providers ----

AI_PROVIDERS = [
    ("anthropic", "Anthropic Claude", ["AI_PROVIDER", "ANTHROPIC_API_KEY", "AI_MODEL", "AI_MODEL_FAST"]),
    ("openai", "OpenAI", ["OPENAI_API_KEY", "OPENAI_MODEL"]),
    ("opencode", "OpenCode (OpenAI-compatible)", ["OPENCODE_API_KEY", "OPENCODE_BASE_URL", "OPENCODE_MODEL"]),
    ("mock", "Mock AI (deterministic)", []),
]
LEGACY_KEYS = {"anthropic": "claude", "mock": "mock"}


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
        live = provider.AI_PROVIDER == "claude" and provider.has_credentials()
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


for _key, _name, _names in AI_PROVIDERS:
    register(f"ai_{_key}", _name, "AI", mode_fn=_ai_mode(_key), config_names=_names, check=_ai_check(_key), icon="sparkles",
             blurb="Model provider for the assistant, drafting and sorting." if _key != "mock"
             else "Built-in stand-in used for tests, demos and as the last fallback.",
             docs=("Needs no setup." if _key == "mock" else
                   f"Set {_names[1] if _key == 'anthropic' else _names[0]} in backend/.env"
                   + (" and AI_PROVIDER=claude" if _key == "anthropic" else "")
                   + ". Provider order and task routing are set in the AI routing rule. Tests send one tiny prompt."))


# ---- Finance ----

async def _check_bank():
    from app.integrations.banks import get_bank
    rows = await get_bank("mock").fetch({"company_id": "_probe", "currency": "PHP"}, "2000-01-01")
    return {"ok": isinstance(rows, list), "detail": f"Mock bank feed answered ({len(rows)} lines)"}


register("banks", "Bank feeds", "Finance", mode_fn=lambda: "mock", config_names=[], check=_check_bank, icon="bank",
         blurb="Statement import is the default; an API adapter is used only where the bank offers one.",
         docs="Only the mock adapter exists. A real adapter needs the bank's API documentation and credentials; until "
              "then upload statements in Finance > Bank reconciliations.")


async def _check_fx():
    from app.core.dates import local_today
    from app.integrations.fx import get_source
    src = get_source()
    rates = await src.fetch(local_today())
    return {"ok": True, "detail": f"{src.name}: {len(rates)} rates" + ("" if rates else " (none published today)")}


register("fx", "Exchange rates", "Finance", mode_fn=lambda: "live" if config.FX_SOURCE == "bsp" else "mock",
         config_names=["FX_SOURCE"], check=_check_fx, icon="coins",
         blurb="Daily BSP reference rates for multi-currency documents.",
         docs="FX_SOURCE=mock serves fixed demo rates. FX_SOURCE=bsp fetches the BSP reference rates daily; it needs "
              "outbound internet. Rates can also be entered by hand in Admin > Exchange rates.")


async def _check_payroll():
    from app.integrations.payroll_tools import get_tool
    rows = await get_tool("mock").fetch_register("_probe", "2000-01")
    return {"ok": isinstance(rows, list), "detail": "Mock payroll register answered"}


register("payroll_tools", "Payroll tool (parallel run)", "Finance", mode_fn=lambda: "mock", config_names=[],
         check=_check_payroll, icon="wallet", blurb="Pulls the current payroll tool's register to compare with our payslips.",
         docs="Only the mock exists. A real adapter needs access to JB Elite's current payroll tool; CSV upload works meanwhile.")


# ---- Logistics ----

async def _check_courier():
    from app.integrations.couriers import get_courier
    res = await get_courier().track("lbc", "PROBE0001")
    return {"ok": bool(res), "detail": "Mock courier tracking answered"}


register("couriers", "Courier tracking", "Logistics",
         mode_fn=lambda: "mock" if os.environ.get("COURIER_MODE", "mock") == "mock" else "live",
         config_names=["COURIER_MODE"], check=_check_courier, icon="truck",
         blurb="Shipment tracking by carrier; carrier emails are also read by the AI.",
         docs="Only the mock adapter exists until JB Elite names its carriers and shares API credentials.")

# ---- Operations ----

async def _check_market():
    from app.integrations.market import get_source
    rows = await get_source("mock_public").fetch()
    return {"ok": True, "detail": f"Mock market feed returned {len(rows)} items"}


register("market", "Market feed", "Operations", mode_fn=lambda: "mock", config_names=[], check=_check_market, icon="trending",
         blurb="Public and licensed market news for Intelligence briefs.",
         docs="Only the mock exists until JB Elite approves a feed. See app/integrations/market/base.py for the contract.")


async def _check_machines():
    from app.integrations import machines
    path = Path(machines.__file__).parent / "samples" / "th-5800-sample.csv"
    rows = machines.parse("TH-5800", path.name, path.read_bytes())
    return {"ok": bool(rows), "detail": f"Parsed the TH-5800 sample into {len(rows)} rows; models: {', '.join(machines.supported())}"}


register("machine_exports", "Machine export parsers", "Operations", mode_fn=lambda: "mock", config_names=[],
         check=_check_machines, icon="cpu", blurb="CSV exports from handlers into the machine AI.",
         docs="Layouts are PLACEHOLDER until JB Elite sends real exports. The check parses a bundled sample.")


async def _check_transcribe():
    from app.ai import transcribe
    res = await transcribe.transcribe(b"probe", "audio/webm", customer_name="Probe")
    return {"ok": bool(res.get("text")), "detail": f"Provider {res.get('provider')} returned a transcript"}


register("transcription", "Speech to text", "Operations",
         mode_fn=lambda: "mock" if os.environ.get("TRANSCRIBE_PROVIDER", "mock") == "mock" else "live",
         config_names=["TRANSCRIBE_PROVIDER"], check=_check_transcribe, icon="mic",
         blurb="Turns visit recordings into text.", docs="Only the mock exists; the real provider is not chosen yet.")


async def _check_tiles():
    url = os.environ.get("REACT_APP_MAP_TILES_URL") or TILE_FALLBACK
    url = url.replace("{z}", "0").replace("{x}", "0").replace("{y}", "0").replace("{s}", "a").replace("{r}", "")
    async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "jb-elite-one-healthcheck"}) as c:
        r = await c.get(url)
    return {"ok": r.status_code == 200 and r.headers.get("content-type", "").startswith("image"),
            "detail": f"Tile request answered {r.status_code}"}


register("maps", "Map tiles", "Operations", mode_fn=lambda: "live", config_names=["REACT_APP_MAP_TILES_URL"],
         check=_check_tiles, icon="map", blurb="Background map for the heat map, visits and clock-in.",
         docs="Default is OpenStreetMap, fine for demos only. For go-live set REACT_APP_MAP_TILES_URL in frontend/.env "
              "to a licensed provider such as Mapbox or Google. The test fetches the world tile.")


# ---- Platform ----

async def _check_mongo():
    await db.command("ping", maxTimeMS=2000)
    return {"ok": True, "detail": "MongoDB answered ping"}


register("mongodb", "MongoDB", "Platform", mode_fn=lambda: "live", config_names=["MONGO_URL", "DB_NAME"],
         check=_check_mongo, icon="database", blurb="The primary database.",
         docs="Set MONGO_URL and DB_NAME in backend/.env. Keep disk space free and rotate the server log.")


async def _check_outbox():
    n = await db.outbox.count_documents({}, limit=1)
    return {"ok": True, "detail": "Outbox collection readable" + (" (has messages)" if n else "")}


register("email_outbox", "Email and push outbox", "Platform", mode_fn=lambda: _m365_mode() if _m365_mode() == "live" else "mock",
         config_names=["M365_MODE"], check=_check_outbox, icon="inbox",
         inbound=lambda: _inbound("outbox", "at", "Messages queued"),
         blurb="Every outbound email and push is recorded here; in mock mode they are only recorded.",
         docs="Mock mode never sends. Live email goes out through Microsoft 365 mail (see that card).")


async def _check_push():
    from app.integrations import push
    if push.PUSH_MODE == "expo":
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get("https://exp.host/--/api/v2/push/send")
        return {"ok": r.status_code < 500, "detail": f"Expo push service answered {r.status_code}"}
    n = await db.devices.count_documents({})
    return {"ok": True, "detail": f"Mock push records only; {n} registered devices"}


register("push", "Mobile push (Expo)", "Platform", mode_fn=lambda: _mode("PUSH_MODE", "expo"),
         config_names=["PUSH_MODE", "EXPO_ACCESS_TOKEN"], check=_check_push, icon="bell",
         blurb="Push notifications to the field app through Expo.",
         docs="PUSH_MODE=mock records pushes only. PUSH_MODE=expo sends through Expo; EXPO_ACCESS_TOKEN is needed only "
              "when the Expo project enforces push security. Device credentials live in the EAS project.")
