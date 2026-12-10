"""Multi-provider routing (P14E).

The `ai_routing` rule (PLACEHOLDER, editable in Super Admin > Rules) lists, per task category, the providers to try
in order. An entry is a provider key (`claude`, `openai`, `opencode`, `openrouter`, `mock`), optionally `:fast` to use that
provider's fast model (`"openai:fast"`). Providers without a credential are skipped. When one fails (ProviderError,
timeout, anything unexpected) the next one answers; every failed hop is kept on the result so `llm._record` can log it
on the usage row. When nothing is configured the mock answers, so a fresh checkout and CI never call the network.

`get_provider()` returns a `RoutedProvider` when AI_PROVIDER=auto (or claude with another provider key set). With
AI_PROVIDER=mock the mock is used on its own and this module is never consulted.

The integrations hub imports `provider_status()` and `test_provider(key)` from here.
"""

import asyncio
import logging
import time
from typing import Any

from app.ai import provider as base
from app.ai.provider import MockProvider, ProviderError
from app.core.settings_store import get_setting

log = logging.getLogger(__name__)

RULE = "ai_routing"
KEYS = ("claude", "openai", "opencode", "openrouter", "mock")
ALIASES = {"anthropic": "claude"}
CATEGORIES = ("chat", "classify", "extract", "reasoning", "forecast", "code", "vision")

DEFAULT_ROUTING: dict[str, Any] = {
    "routes": {
        "chat": ["claude", "openai", "opencode", "openrouter"],
        "classify": ["openai:fast", "claude:fast", "opencode", "openrouter:fast"],
        "extract": ["openai:fast", "claude:fast", "opencode", "openrouter:fast"],
        "reasoning": ["claude", "openai", "opencode", "openrouter"],
        "forecast": ["claude", "openai", "openrouter"],
        "code": ["opencode", "claude", "openai", "openrouter"],
        "vision": ["claude", "openai", "openrouter"],
    },
    "default_category": "chat",
    "timeout_seconds": 90,
    # Which category each named AI task uses; a task not listed falls back to its kind (see category_for).
    "task_categories": {
        "categorize_message": "classify", "ticket_triage": "classify", "carrier_email": "classify",
        "rfq_extract": "extract", "supplier_update_extract": "extract", "competitor_extract": "extract",
        "visit_minutes": "extract", "comparison_summary": "extract", "receipt_validation": "extract",
        "receipt_ocr": "vision", "clockin_face_check": "vision",
        "machine_diagnosis": "reasoning", "management_advice": "reasoning", "market_brief": "reasoning",
        "finance_insights": "reasoning", "forecast_shortfall": "forecast",
        "draft_reply": "chat", "help_answer": "chat", "support_turn": "chat", "agent_chat": "chat",
        "collection_reminder": "chat", "morning_brief": "chat",
        "lead_dashboard": "reasoning", "period_summary": "chat",  # P21 I lead studio
        "feed_filter": "extract",  # P22 Home feed: words to filters
    },
}

META = {
    "claude": {"name": "Anthropic Claude"},
    "openai": {"name": "OpenAI"},
    "opencode": {"name": "OpenCode"},
    "openrouter": {"name": "OpenRouter"},
    "mock": {"name": "Mock (built-in demo rules)"},
}


def key_of(entry: str) -> tuple[str, bool]:
    """'openai:fast' -> ('openai', True); 'anthropic' -> ('claude', False)."""
    name, _, mode = entry.strip().lower().partition(":")
    return ALIASES.get(name, name), mode == "fast"


def category_for(routing: dict, task: str | None, kind: str, fast: bool, images: bool = False) -> str:
    if images:
        return "vision"
    cat = (routing.get("task_categories") or {}).get(task or "")
    if cat in (routing.get("routes") or {}):
        return cat
    if kind == "structured":
        return "classify" if fast else "extract"
    return routing.get("default_category") or "chat"


# ---------- provider registry ----------

_injected: dict[str, Any] = {}  # tests swap providers per key
_built: dict[str, Any] = {}


def set_registry(providers: dict[str, Any] | None):
    """Tests: replace the provider behind a key ({"claude": fake, ...}); None restores the real ones."""
    _injected.clear()
    _injected.update(providers or {})


def configured(key: str) -> bool:
    if key in _injected:
        return True
    if key == "mock":
        return True
    if key == "claude":
        return base.has_credentials()
    if key == "openai":
        return bool(get_setting("OPENAI_API_KEY"))
    if key == "opencode":
        return bool(get_setting("OPENCODE_API_KEY"))
    if key == "openrouter":
        return bool(get_setting("OPENROUTER_API_KEY"))
    return False


def provider_for(key: str):
    if key in _injected:
        return _injected[key]
    if key == "mock":
        return _built.setdefault("mock", MockProvider())
    if key not in _built:
        if key == "claude":
            _built[key] = base.ClaudeProvider()
        elif key == "openai":
            from app.ai.openai_provider import build_openai
            _built[key] = build_openai()
        elif key == "opencode":
            from app.ai.openai_provider import build_opencode
            _built[key] = build_opencode()
        elif key == "openrouter":
            from app.ai.openai_provider import build_openrouter
            _built[key] = build_openrouter()
    return _built.get(key)


def reset_built():
    """Credentials or models changed (Integrations page): rebuild the provider clients on next use."""
    _built.clear()


def others_configured() -> bool:
    return configured("openai") or configured("opencode") or configured("openrouter")


class RouteFailed(ProviderError):
    """Every provider in the route failed. `hops` lists each failed attempt."""

    def __init__(self, message: str, hops: list[dict]):
        super().__init__(message)
        self.hops = hops


async def load_routing() -> dict:
    from app.rules import get
    stored = await get(RULE, None) or {}
    routes = {**DEFAULT_ROUTING["routes"], **(stored.get("routes") or {})}
    return {**DEFAULT_ROUTING, **stored, "routes": routes,
            "task_categories": {**DEFAULT_ROUTING["task_categories"], **(stored.get("task_categories") or {})}}


class RoutedProvider:
    """Provider that delegates each call to the first working provider in the task category's list."""

    name = "routed"
    model = "routed"
    routed = True

    def __init__(self, routing: dict | None = None):
        self._routing = routing  # tests pass a fixed table; production reads the rule on each call

    async def plan(self, category: str, fast: bool) -> list[tuple[str, bool]]:
        routing = self._routing or await load_routing()
        out: list[tuple[str, bool]] = []
        for entry in (routing["routes"].get(category) or routing["routes"].get(routing["default_category"]) or []):
            key, entry_fast = key_of(entry)
            if key in KEYS and configured(key) and (key, entry_fast or fast) not in out:
                out.append((key, entry_fast or fast))
        return out

    async def _run(self, task, kind, fast, images, invoke) -> dict:
        routing = self._routing or await load_routing()
        category = category_for(routing, task, kind, fast, images)
        plan = await self.plan(category, fast) or [("mock", fast)]
        timeout = float(routing.get("timeout_seconds") or 90)
        hops: list[dict] = []
        for key, use_fast in plan:
            prov = provider_for(key)
            if prov is None:
                hops.append({"provider": key, "error": "not available"})
                continue
            try:
                res = await asyncio.wait_for(invoke(prov, use_fast), timeout)
            except asyncio.TimeoutError:
                hops.append({"provider": key, "error": f"timed out after {timeout:.0f}s"})
            except ProviderError as e:
                hops.append({"provider": key, "error": str(e)})
            except Exception as e:  # an SDK or network surprise must not stop the next provider answering
                log.warning("AI provider %s failed unexpectedly: %r", key, e)
                hops.append({"provider": key, "error": f"unexpected error: {type(e).__name__}"})
            else:
                return {**res, "provider": key, "category": category, "hops": hops}
            log.warning("AI provider %s failed for %s (%s): %s", key, task, category, hops[-1]["error"])
        raise RouteFailed(hops[-1]["error"] if hops else "No AI provider is available", hops)

    async def complete(self, system: str, prompt: str, *, fast: bool = False, task: str | None = None) -> dict:
        return await self._run(task, "complete", fast, False, lambda p, f: p.complete(system, prompt, fast=f))

    async def structured(self, task: str, system: str, prompt: str, schema: dict, *, fast: bool = False,
                         images: list[dict] | None = None) -> dict:
        kw = {"images": images} if images else {}
        return await self._run(task, "structured", fast, bool(images),
                               lambda p, f: p.structured(task, system, prompt, schema, fast=f, **kw))

    async def tool_call(self, task: str, system: str, messages: list[dict], tools: list[dict], *,
                        fast: bool = False) -> dict:
        return await self._run(task, "tool_call", fast, False,
                               lambda p, f: p.tool_call(task, system, messages, tools, fast=f))


def build_routed() -> RoutedProvider:
    return RoutedProvider()


# ---------- status and test (integrations hub) ----------

def _models(key: str) -> dict:
    if key == "claude":
        return {"main": base.ai_model(), "fast": base.ai_model_fast()}
    if key == "openai":
        return {"main": get_setting("OPENAI_MODEL", "gpt-5"), "fast": get_setting("OPENAI_MODEL_FAST", "gpt-5-mini")}
    if key == "opencode":
        from app.ai.openai_provider import opencode_models
        return opencode_models()
    if key == "openrouter":
        return {"main": get_setting("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5"),
                "fast": get_setting("OPENROUTER_MODEL_FAST", "anthropic/claude-haiku-4.5")}
    return {"main": "mock", "fast": "mock"}


async def chat_is_mock() -> bool:
    """True when the `chat` route would be answered by the mock (no live provider configured). JB AI then plans with
    its keyword planner instead of asking a model."""
    p = base.get_provider()
    if getattr(p, "routed", False):
        plan = await p.plan("chat", False)
        return not plan or all(k == "mock" for k, _ in plan)
    return p.name == "mock"


async def provider_status() -> list[dict]:
    """[{key, name, configured, mode: live|mock|off, models}] for the integrations page (keys: anthropic, openai,
    opencode, openrouter, mock).
    live: a credential is set and AI_PROVIDER lets the router use it; off: not configured (or AI_PROVIDER=mock
    switches the real ones off); mock: the built-in demo rules."""
    routing_on = base.ai_provider() != "mock"
    out = []
    for key in KEYS:
        shown = "anthropic" if key == "claude" else key  # the integrations hub calls Claude "anthropic"
        if key == "mock":
            out.append({"key": shown, "name": META[key]["name"], "configured": True, "mode": "mock", "models": _models(key)})
            continue
        ok = configured(key)
        out.append({"key": shown, "name": META[key]["name"], "configured": ok,
                    "mode": "live" if ok and routing_on else "off", "models": _models(key)})
    return out


async def test_provider(key: str) -> dict:
    """A tiny real call when the provider is configured, the mock otherwise. Never raises."""
    key = ALIASES.get(key, key)
    if key not in KEYS:
        return {"ok": False, "detail": f"Unknown provider '{key}'", "latency_ms": 0}
    real = key != "mock" and configured(key) and base.ai_provider() != "mock"
    prov = provider_for(key) if real else MockProvider()
    start = time.monotonic()
    try:
        res = await asyncio.wait_for(prov.complete("Reply with the single word: pong", "ping", fast=True), 25)
    except asyncio.TimeoutError:
        return {"ok": False, "detail": "Timed out after 25 seconds", "latency_ms": int((time.monotonic() - start) * 1000)}
    except Exception as e:
        return {"ok": False, "detail": str(e) or type(e).__name__, "latency_ms": int((time.monotonic() - start) * 1000)}
    ms = int((time.monotonic() - start) * 1000)
    if not real:
        why = "no credential is set" if key != "mock" and not configured(key) else "AI_PROVIDER is mock"
        return {"ok": True, "detail": f"Mock answered ({why}); no live call was made", "latency_ms": ms}
    return {"ok": True, "detail": f"{res.get('model') or key} answered", "latency_ms": ms}
