"""Model provider (AI-10, AI-11).

`get_provider()` returns the Claude adapter when AI_PROVIDER=claude and an Anthropic credential is set,
otherwise a deterministic mock so tests, demos and CI never call the network. Usage runs on an
Anthropic account in JB Elite's name (AI-10); the API does not train on customer data (AI-11).

Every provider exposes three calls:
- complete(system, prompt)            -> {"text", "usage", "model"}
- structured(task, system, prompt, schema) -> {"data", "usage", "model"}   (JSON matching schema)
- tool_call(task, system, messages, tools) -> {"tool", "input", "text", "usage", "model"}
"""

import json
import logging
from typing import Protocol

from app.ai import mock_rules
from app.core.settings_store import get_setting, on_change

log = logging.getLogger(__name__)


def ai_provider() -> str:
    """mock | claude | auto (route across providers, see router.py). Read at call time (Integrations page)."""
    return get_setting("AI_PROVIDER", "mock")


def ai_model() -> str:
    return get_setting("AI_MODEL", "claude-opus-5-5")


def ai_model_fast() -> str:
    return get_setting("AI_MODEL_FAST", "claude-haiku-5-5")


def ai_fallbacks() -> str:
    """Server-side refusal fallback on the main model ("default" routes by refusal category; "off" disables)."""
    return get_setting("AI_FALLBACKS", "default")


_LEGACY = {"AI_PROVIDER": ai_provider, "AI_MODEL": ai_model, "AI_MODEL_FAST": ai_model_fast, "AI_FALLBACKS": ai_fallbacks}


def __getattr__(name):  # the old module constants stay readable
    if name in _LEGACY:
        return _LEGACY[name]()
    raise AttributeError(name)


class ProviderError(Exception):
    """The model could not produce a usable answer (refusal, truncation, API failure)."""


class Provider(Protocol):
    name: str

    async def complete(self, system: str, prompt: str, *, fast: bool = False, task: str | None = None) -> dict: ...

    async def structured(self, task: str, system: str, prompt: str, schema: dict, *, fast: bool = False,
                         images: list[dict] | None = None) -> dict: ...

    async def tool_call(self, task: str, system: str, messages: list[dict], tools: list[dict], *,
                        fast: bool = False) -> dict: ...


_NO_USAGE = {"input_tokens": 0, "output_tokens": 0}


class MockProvider:
    """Deterministic keyword rules standing in for the model (see app/ai/mock_rules.py)."""

    name = "mock"
    model = "mock"

    async def complete(self, system: str, prompt: str, *, fast: bool = False, task: str | None = None) -> dict:
        return {"text": mock_rules.complete(system, prompt), "usage": dict(_NO_USAGE), "model": self.model}

    async def structured(self, task: str, system: str, prompt: str, schema: dict, *, fast: bool = False,
                         images: list[dict] | None = None) -> dict:
        return {"data": mock_rules.structured(task, prompt), "usage": dict(_NO_USAGE), "model": self.model}

    async def tool_call(self, task: str, system: str, messages: list[dict], tools: list[dict], *,
                        fast: bool = False) -> dict:
        res = mock_rules.tool_call(task, messages, [t["name"] for t in tools])
        return {**res, "usage": dict(_NO_USAGE), "model": self.model}


class ClaudeProvider:
    """Anthropic Messages API. Main model for drafting and agent turns, fast model for sorting."""

    name = "claude"

    def __init__(self):
        from anthropic import AsyncAnthropic

        key = get_setting("ANTHROPIC_API_KEY")
        self.client = AsyncAnthropic(api_key=key, timeout=90.0, max_retries=2) if key else AsyncAnthropic(timeout=90.0, max_retries=2)

    def _model(self, fast: bool) -> str:
        return ai_model_fast() if fast else ai_model()

    async def _create(self, *, fast: bool, **kw):
        import anthropic

        model = self._model(fast)
        effort = "low" if fast else "medium"
        try:
            if not fast and ai_fallbacks() != "off" and model != ai_model_fast():
                msg = await self.client.beta.messages.create(
                    model=model, betas=["server-side-fallback-2026-07-01"], fallbacks=ai_fallbacks(),
                    output_config={**kw.pop("output_config", {}), "effort": effort}, **kw)
            else:
                msg = await self.client.messages.create(
                    model=model, output_config={**kw.pop("output_config", {}), "effort": effort}, **kw)
        except anthropic.RateLimitError as e:
            raise ProviderError("AI provider is rate limited; try again shortly") from e
        except anthropic.APIStatusError as e:
            raise ProviderError(f"AI provider error {e.status_code}") from e
        except anthropic.APIConnectionError as e:
            raise ProviderError("AI provider unreachable") from e
        if msg.stop_reason == "refusal":
            raise ProviderError("The AI declined this request")
        if msg.stop_reason == "max_tokens":
            raise ProviderError("The AI answer was cut off")
        usage = {"input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens}
        return msg, usage

    @staticmethod
    def _text(msg) -> str:
        return "".join(b.text for b in msg.content if b.type == "text")

    async def complete(self, system: str, prompt: str, *, fast: bool = False, task: str | None = None) -> dict:
        msg, usage = await self._create(fast=fast, max_tokens=4000, system=system,
                                        messages=[{"role": "user", "content": prompt}])
        return {"text": self._text(msg), "usage": usage, "model": msg.model}

    @staticmethod
    def _content(prompt: str, images: list[dict] | None):
        """Plain prompt, or image/PDF blocks followed by the prompt (vision)."""
        if not images:
            return prompt
        import base64

        blocks = []
        for im in images:
            data = base64.b64encode(im["data"]).decode()
            kind = "document" if im["media_type"] == "application/pdf" else "image"
            blocks.append({"type": kind, "source": {"type": "base64", "media_type": im["media_type"], "data": data}})
        return [*blocks, {"type": "text", "text": prompt}]

    async def structured(self, task: str, system: str, prompt: str, schema: dict, *, fast: bool = False,
                         images: list[dict] | None = None) -> dict:
        msg, usage = await self._create(fast=fast, max_tokens=4000, system=system,
                                        messages=[{"role": "user", "content": self._content(prompt, images)}],
                                        output_config={"format": {"type": "json_schema", "schema": schema}})
        try:
            data = json.loads(self._text(msg))
        except json.JSONDecodeError as e:
            raise ProviderError("The AI returned malformed data") from e
        return {"data": data, "usage": usage, "model": msg.model}

    async def tool_call(self, task: str, system: str, messages: list[dict], tools: list[dict], *,
                        fast: bool = False) -> dict:
        defs = [{"name": t["name"], "description": t["description"], "strict": t.get("strict", True),
                 "input_schema": t["input_schema"]} for t in tools]
        msg, usage = await self._create(fast=fast, max_tokens=4000, system=system, messages=messages, tools=defs,
                                        tool_choice={"type": "auto", "disable_parallel_tool_use": True})
        use = next((b for b in msg.content if b.type == "tool_use"), None)
        return {"tool": use.name if use else None, "input": dict(use.input) if use else {},
                "id": use.id if use else None, "text": self._text(msg), "usage": usage, "model": msg.model}


_provider: Provider | None = None


def has_credentials() -> bool:
    return bool(get_setting("ANTHROPIC_API_KEY") or get_setting("ANTHROPIC_AUTH_TOKEN") or get_setting("ANTHROPIC_PROFILE"))


def get_provider() -> Provider:
    global _provider
    if _provider is None:
        from app.ai import router

        mode = ai_provider()
        if mode == "auto" or (mode == "claude" and router.others_configured()):
            _provider = router.build_routed()  # per-task routing with fallback; mock when nothing is configured
        elif mode == "claude" and has_credentials():
            _provider = ClaudeProvider()
        else:
            if mode == "claude":
                log.warning("AI_PROVIDER=claude but no Anthropic credential is set; using the mock provider")
            _provider = MockProvider()
    return _provider


def set_provider(p: Provider | None):
    """Swap the provider (tests, or a super-admin toggle later)."""
    global _provider
    _provider = p


_AI_NAMES = {"AI_PROVIDER", "AI_MODEL", "AI_MODEL_FAST", "AI_FALLBACKS", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
             "ANTHROPIC_PROFILE"}


@on_change
def _rebuild_on_change(changed: set):
    """A key or mode saved in Integrations: build the provider again on the next call."""
    global _provider
    if changed & _AI_NAMES or any(n.startswith(("OPENAI_", "OPENCODE_", "OPENROUTER_")) for n in changed):
        _provider = None
        from app.ai import router
        router.reset_built()
