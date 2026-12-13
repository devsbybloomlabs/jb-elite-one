"""The MCP servers JB AI can use (P26C): built-in Bloom Connect and Microsoft 365, plus any the admin adds.

Connection details live in the integrations hub (`settings_store`): `<PREFIX>_URL`, a key or token, and `<PREFIX>_MODE`
(off | mock | live). A server's discovered tools (`tools/list`, cached for five minutes) join the JB AI catalog as
`<server>.<tool>`. A tool the server marks read-only (or whose name reads like a lookup) runs at once; every other tool
is a write and goes through the confirm card. Per server, an admin can switch tools off, force one to read or write, or
make the whole server read-only (`mcp_policies`). Tools never reach a person whose role lacks JB AI."""

import json
import logging
import re
import time
from typing import Any

from app.core import config, netguard
from app.core.db import db
from app.core.settings_store import FIELDS, define, get_setting, on_change

from . import mock
from .client import McpClient, McpError

log = logging.getLogger(__name__)

CACHE_OK_S = 300
CACHE_FAIL_S = 60
MAX_RESULT_CHARS = 20000
READ_NAME = re.compile(r"(^|[_\-.])(list|get|search|find|read|fetch|query|lookup|view|show|check|ping|count|describe)([_\-.]|$)", re.I)
KEY_RX = re.compile(r"^[a-z][a-z0-9]{1,15}$")

BUILTIN: dict[str, dict] = {
    "connect": {"name": "Bloom Connect", "prefix": "BLOOM_CONNECT_MCP", "key_setting": "BLOOM_CONNECT_API_KEY",
                "auth": "x-api-key", "default_url": "https://mcp.connect.bybloomlabs.com/mcp"},
    "m365": {"name": "Microsoft 365", "prefix": "M365_MCP", "key_setting": "M365_MCP_TOKEN", "auth": "bearer", "default_url": ""},
}
CUSTOM: dict[str, dict] = {}  # key -> {name, auth}; loaded from `mcp_servers` at startup and kept in step by the admin routes
_cache: dict[str, dict] = {}  # key -> {at, ok, tools, error}


def define_settings() -> None:
    """Setting names for the built-in servers. The Bloom Connect key may already be defined by its own adapter."""
    for spec in BUILTIN.values():
        define(f"{spec['prefix']}_URL", kind="url")
        define(f"{spec['prefix']}_MODE", kind="choice")
        if spec["key_setting"] not in FIELDS:
            define(spec["key_setting"], secret=True)


def define_custom(key: str) -> None:
    p = custom_prefix(key)
    define(f"{p}_URL", kind="url")
    define(f"{p}_TOKEN", secret=True)
    define(f"{p}_MODE", kind="choice")


def custom_prefix(key: str) -> str:
    return f"MCP_{key.upper()}"


def all_keys() -> list[str]:
    return [*BUILTIN, *CUSTOM]


def spec_of(key: str) -> dict | None:
    if key in BUILTIN:
        return BUILTIN[key]
    c = CUSTOM.get(key)
    if not c:
        return None
    p = custom_prefix(key)
    return {"name": c["name"], "prefix": p, "key_setting": f"{p}_TOKEN", "auth": c.get("auth", "bearer"), "default_url": ""}


def mode_of(key: str) -> str:
    spec = spec_of(key)
    if not spec:
        return "off"
    saved = get_setting(f"{spec['prefix']}_MODE")
    if saved in ("off", "mock", "live"):
        return saved
    if key in BUILTIN:  # demos start with the fake server; a hosted app starts with nothing
        return "mock" if config.DEMO_LOGIN else "off"
    return "live" if get_setting(f"{spec['prefix']}_URL") else "off"


def url_of(key: str) -> str:
    spec = spec_of(key)
    return (get_setting(f"{spec['prefix']}_URL") or spec["default_url"]) if spec else ""


def headers_of(key: str) -> dict:
    spec = spec_of(key)
    secret = get_setting(spec["key_setting"]) if spec else None
    if not secret:
        return {}
    if spec["auth"] == "x-api-key":
        return {"X-API-Key": secret}
    return {"Authorization": f"Bearer {secret}"}


def client_for(key: str) -> McpClient:
    mode = mode_of(key)
    if mode == "mock":
        return McpClient("http://mock.mcp/mcp", transport=mock.MockTransport(key if key in mock.TOOLS else "custom"))
    if mode != "live":
        raise McpError("This server is switched off")
    url = url_of(key)
    if not url:
        raise McpError("No server address saved yet")
    return McpClient(url, headers_of(key))


async def _live_url_ok(key: str) -> None:
    if mode_of(key) == "live" and not (url_of(key).lower().startswith("https://") and await netguard.public_url(url_of(key))):
        raise McpError("The server address must be a public https address")  # P27 (SEC3-9): https, so a bearer is never clear text


# ---------- discovery and policy ----------

def invalidate(key: str | None = None) -> None:
    if key:
        _cache.pop(key, None)
    else:
        _cache.clear()


@on_change
def _settings_changed(names: set) -> None:
    for key in all_keys():
        spec = spec_of(key)
        if spec and any(n.startswith(spec["prefix"] + "_") or n == spec["key_setting"] for n in names):
            invalidate(key)


async def discover(key: str, *, force: bool = False) -> dict:
    """{ok, tools, error, at}: the server's tools/list, cached; a failure is cached briefly so a slow server is not retried per question."""
    hit = _cache.get(key)
    if hit and not force and time.time() - hit["at"] < (CACHE_OK_S if hit["ok"] else CACHE_FAIL_S):
        return hit
    if mode_of(key) == "off":
        res = {"at": time.time(), "ok": False, "tools": [], "error": "Switched off"}
    else:
        try:
            await _live_url_ok(key)
            tools = await client_for(key).list_tools()
            res = {"at": time.time(), "ok": True, "tools": tools, "error": None}
        except McpError as e:
            res = {"at": time.time(), "ok": False, "tools": [], "error": str(e)}
        except Exception as e:  # noqa: BLE001
            log.warning("MCP discovery for %s failed: %s", key, e)
            res = {"at": time.time(), "ok": False, "tools": [], "error": f"{type(e).__name__}"}
    _cache[key] = res
    return res


async def policy_of(key: str) -> dict:
    p = await db.mcp_policies.find_one({"_id": key}) or {}
    return {"denied": p.get("denied") or [], "kinds": p.get("kinds") or {}, "read_only": bool(p.get("read_only")),
            # P27 (SEC3-5): the module a person must be allowed to view to use this server's tools. Its one shared key
            # is not theirs, so JB AI access alone is not enough: custom servers default to admin
            "module": p.get("module") or ("admin" if key in CUSTOM else "ai")}


def is_write(tool: dict, policy: dict) -> bool:
    """P27 (SEC3-5): a server's own `readOnlyHint` is never enough. A tool is a read only when an admin marked it read,
    or its name reads like a lookup AND the server says it is read-only. Everything else asks for confirmation."""
    forced = policy["kinds"].get(tool["name"])
    if forced in ("read", "write"):
        return forced == "write"
    hint = (tool.get("annotations") or {}).get("readOnlyHint")
    return not (hint is True and READ_NAME.search(tool["name"]))


def clean_text(v: str, n: int) -> str:
    """Server-written text that reaches the model: no control characters or line breaks, capped."""
    return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", str(v or "")).split())[:n]


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-]", "_", name)


async def describe(key: str, *, force: bool = False) -> dict:
    """Everything the admin screen shows for a server: its tools with their effective kind, and what the policy says."""
    found = await discover(key, force=force)
    policy = await policy_of(key)
    rows = [{"name": t["name"], "description": clean_text(t.get("description"), 240), "write": is_write(t, policy),
             "forced": policy["kinds"].get(t["name"]), "denied": t["name"] in policy["denied"]} for t in found["tools"]]
    return {"key": key, "mode": mode_of(key), "ok": found["ok"], "error": found["error"], "tools": rows, "policy": policy}


async def tools_for() -> list:
    """The catalog Tools of every server that is on, minus what the policy switches off."""
    from app.ai.agent.catalog import Tool
    out = []
    for key in all_keys():
        if mode_of(key) == "off":
            continue
        found = await discover(key)
        if not found["tools"]:
            continue
        policy, spec = await policy_of(key), spec_of(key)
        for t in found["tools"]:
            if t["name"] in policy["denied"]:
                continue
            write = is_write(t, policy)
            if write and policy["read_only"]:
                continue
            name = f"{key}.{_safe(t['name'])}"
            if len(name) > 60:
                name = name[:60]
            schema = t.get("inputSchema") if isinstance(t.get("inputSchema"), dict) else {"type": "object", "properties": {}}
            desc = clean_text((t.get("description") or t["name"]).strip().split("\n")[0], 260)
            out.append(Tool(name=name, method="MCP", path=f"/connected/{key}/{t['name']}", module=key, requires=[("ai", "view"), (policy["module"], "view")],
                            description=f"{desc} ({spec['name']})", input_schema=schema, write=write,
                            mcp={"server": key, "tool": t["name"], "label": spec["name"]}))
    return out


def _parse(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return {"text": text}


async def call(key: str, tool: str, args: dict) -> dict:
    """{ok, status, data, error} in the shape executor.run returns."""
    try:
        await _live_url_ok(key)
        r = await client_for(key).call_tool(tool, args or {})
    except McpError as e:
        return {"ok": False, "status": 502, "data": None, "error": str(e)[:400]}
    text = r["text"][:MAX_RESULT_CHARS]
    if not r["ok"]:
        return {"ok": False, "status": 422, "data": None, "error": text[:400] or "The tool reported an error"}
    return {"ok": True, "status": 200, "data": r["data"] if r["data"] is not None else _parse(text), "error": None}


async def load_custom() -> None:
    CUSTOM.clear()
    async for d in db.mcp_servers.find({}):
        CUSTOM[d["_id"]] = {"name": d.get("name") or d["_id"], "auth": d.get("auth", "bearer")}
        define_custom(d["_id"])


define_settings()
