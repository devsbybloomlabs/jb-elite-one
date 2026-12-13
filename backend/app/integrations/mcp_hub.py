"""Integrations hub cards for the MCP servers JB AI can use (P26C): Bloom Connect, Microsoft 365 and any the admin adds.
Test = `initialize` + `tools/list`; the card reports how many tools the server offers and how many change data. Importing
this module registers the built-in cards; custom servers are loaded from `mcp_servers` at startup."""

import logging

from app.ai.mcp import servers
from app.core.db import register_indexes
from app.core.integrations import field, register

log = logging.getLogger(__name__)

DOCS_URL = "https://docs.connect.bybloomlabs.com/ai-automation/mcp-servers/index.md"
MODE_HELP = ("Off keeps this server out of JB AI. Mock uses a built-in demo server with a few fake tools. Live talks to the "
             "real server. Tools that only read run at once; anything that changes data asks you to confirm.")


def _check(key: str):
    async def run():
        from app.ai.mcp.client import McpError
        found = await servers.discover(key, force=True)
        if not found["ok"]:
            raise McpError(found["error"] or "No answer")
        policy = await servers.policy_of(key)
        writes = sum(1 for t in found["tools"] if servers.is_write(t, policy))
        label = "demo server" if servers.mode_of(key) == "mock" else "server"
        return {"ok": True, "detail": f"Connected to the {label}: {len(found['tools'])} tools ({len(found['tools']) - writes} read, {writes} change data)"}
    return run


def _fields(key: str) -> list[dict]:
    spec = servers.spec_of(key)
    p = spec["prefix"]
    out = [field(f"{p}_MODE", "Mode", choices=["off", "mock", "live"], default=servers.mode_of(key), optional=True, help=MODE_HELP),
           field(f"{p}_URL", "Server address", kind="url", optional=bool(spec["default_url"]), placeholder=spec["default_url"] or "https://example.com/mcp",
                 help="The MCP endpoint (streamable HTTP)." + (" Leave empty to use the standard address." if spec["default_url"] else ""))]
    label = {"connect": "Bloom Connect API key", "m365": "Access token"}.get(key, "Access token (optional)")
    out.append(field(spec["key_setting"], label, secret=True, optional=key not in ("connect", "m365"),
                     help={"connect": "The same key as the Bloom Connect card. Sent as X-API-Key.",
                           "m365": "A bearer token for the Microsoft MCP server, from your Entra app registration."}.get(key, "Sent as a bearer token or X-API-Key, as chosen when the server was added.")))
    return out


STEPS = {
    "connect": ["Open Bloom Connect, go to Settings, then API keys, and make a key for JB Elite One.",
                "Paste it here (it is the same key the Bloom Connect card uses), leave the address empty and set Mode to live.",
                "Press Save, then Test. It lists the tools Bloom Connect offers (conversations, contacts, messages).",
                "Open Tools below to switch a tool off, or make the whole server read-only. Sending a message always asks you to confirm.",
                "Until the key is saved, keep Mode on mock to try JB AI against a built-in demo server."],
    "m365": ["Microsoft hosts MCP servers for Microsoft 365 (Outlook, Teams, SharePoint). Pick the one you need in your tenant's Agent 365 or Copilot admin settings and copy its address.",
             "Make an Entra app registration with the permissions that server needs, and get an access token for it.",
             "Paste the address and the token here, set Mode to live and press Save, then Test.",
             "Open Tools below to switch off anything you do not want JB AI to use. Reads run at once; sending or creating asks you to confirm.",
             "Until then, keep Mode on mock to try it with a built-in demo server."],
}


def _register(key: str) -> None:
    spec = servers.spec_of(key)
    builtin = key in servers.BUILTIN
    register(f"mcp_{key}", f"{spec['name']} (MCP)" if builtin else spec["name"], "MCP", mode_fn=lambda k=key: servers.mode_of(k), check=_check(key),
             icon="plug", optional=True, fields=_fields(key),
             blurb=({"connect": "Lets JB AI read conversations and contacts in Bloom Connect, and send messages after you confirm.",
                     "m365": "Lets JB AI use Outlook, Teams and SharePoint through Microsoft's MCP servers."}.get(key)
                    if builtin else "A server you added. JB AI can use its tools: reads run, changes ask you to confirm."),
             docs="MCP lets JB AI use another product's tools. Tools join JB AI as " + f"{key}.<tool>" + ". Changes always ask for confirmation.",
             steps=STEPS.get(key, ["Press Save after changing the address or key, then Test.",
                                    "Open Tools below to switch off anything JB AI should not use.",
                                    "Remove the server from the Tools panel when you no longer need it."]),
             links=[{"label": "Connect MCP guide", "url": DOCS_URL}] if key == "connect" else [])


def register_server(key: str) -> None:
    _register(key)


for _k in servers.BUILTIN:
    _register(_k)


@register_indexes
async def _load_custom():
    await servers.load_custom()
    for key in servers.CUSTOM:
        _register(key)
