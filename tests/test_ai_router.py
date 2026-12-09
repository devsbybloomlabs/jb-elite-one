"""P14E: multi-provider routing, fallback, usage logging and the OpenAI message mapping (in-process unit tests)."""

import asyncio
import importlib

import pytest

from app.ai import llm, provider
from app.ai import router as ai_router
from app.ai.openai_provider import to_openai_messages, to_openai_tools
from app.ai.provider import ProviderError

OK_USAGE = {"input_tokens": 3, "output_tokens": 2}


class Fake:
    def __init__(self, name, fail=None, delay=0):
        self.name, self.fail, self.delay, self.calls = name, fail, delay, []

    async def _go(self, what, fast):
        self.calls.append((what, fast))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail == "provider":
            raise ProviderError(f"{self.name} is down")
        if self.fail == "boom":
            raise RuntimeError("sdk exploded")

    async def complete(self, system, prompt, *, fast=False, task=None):
        await self._go("complete", fast)
        return {"text": self.name, "usage": OK_USAGE, "model": f"{self.name}-m"}

    async def structured(self, task, system, prompt, schema, *, fast=False, images=None):
        await self._go("structured", fast)
        return {"data": {"by": self.name}, "usage": OK_USAGE, "model": f"{self.name}-m"}

    async def tool_call(self, task, system, messages, tools, *, fast=False):
        await self._go("tool_call", fast)
        return {"tool": None, "input": {}, "text": self.name, "usage": OK_USAGE, "model": f"{self.name}-m"}


@pytest.fixture
def registry(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE", "OPENAI_API_KEY", "OPENCODE_API_KEY"):
        monkeypatch.delenv(k, raising=False)

    def make(**fakes):
        ai_router.set_registry(fakes)

    yield make
    ai_router.set_registry(None)
    provider.set_provider(None)


ROUTING = {"routes": {"chat": ["claude", "openai"], "classify": ["openai:fast", "claude:fast"], "extract": ["openai:fast"],
                      "code": ["opencode", "claude"], "vision": ["claude"], "reasoning": ["claude", "openai"]},
           "default_category": "chat", "timeout_seconds": 1,
           "task_categories": {"categorize_message": "classify", "machine_diagnosis": "reasoning"}}


def test_default_routing_covers_every_category():
    assert set(ai_router.DEFAULT_ROUTING["routes"]) == set(ai_router.CATEGORIES)
    assert ai_router.key_of("anthropic:fast") == ("claude", True)


def test_category_for_task_kind_and_images():
    r = ai_router.DEFAULT_ROUTING
    assert ai_router.category_for(r, "categorize_message", "structured", True) == "classify"
    assert ai_router.category_for(r, "unknown_task", "structured", False) == "extract"
    assert ai_router.category_for(r, "unknown_task", "structured", True) == "classify"
    assert ai_router.category_for(r, "x", "structured", False, images=True) == "vision"
    assert ai_router.category_for(r, None, "complete", False) == "chat"


def test_unconfigured_providers_are_skipped_and_mock_answers(registry, run):
    registry()
    res = run(ai_router.RoutedProvider(ROUTING).complete("s", "p", task="draft_reply"))
    assert res["provider"] == "mock" and res["hops"] == []


def test_route_order_and_fast_model(registry, run):
    claude, openai = Fake("claude"), Fake("openai")
    registry(claude=claude, openai=openai)
    p = ai_router.RoutedProvider(ROUTING)
    res = run(p.structured("categorize_message", "s", "p", {}))
    assert res["provider"] == "openai" and openai.calls == [("structured", True)] and not claude.calls
    res = run(p.complete("s", "p", task="draft_reply"))
    assert res["provider"] == "claude" and claude.calls == [("complete", False)]


@pytest.mark.parametrize("failure", ["provider", "boom"])
def test_falls_back_on_failure(registry, run, failure):
    registry(claude=Fake("claude", fail=failure), openai=Fake("openai"))
    res = run(ai_router.RoutedProvider(ROUTING).complete("s", "p", task="draft_reply"))
    assert res["provider"] == "openai"
    assert [h["provider"] for h in res["hops"]] == ["claude"]


def test_falls_back_on_timeout(registry, run):
    registry(claude=Fake("claude", delay=5), openai=Fake("openai"))
    res = run(ai_router.RoutedProvider(ROUTING).complete("s", "p", task="draft_reply"))
    assert res["provider"] == "openai" and "timed out" in res["hops"][0]["error"]


def test_all_failing_raises_with_hops(registry, run):
    registry(claude=Fake("claude", fail="provider"), openai=Fake("openai", fail="provider"))
    with pytest.raises(ProviderError) as e:
        run(ai_router.RoutedProvider(ROUTING).complete("s", "p", task="draft_reply"))
    assert [h["provider"] for h in e.value.hops] == ["claude", "openai"]


def test_image_calls_use_the_vision_route(registry, run):
    registry(claude=Fake("claude"), openai=Fake("openai"))
    res = run(ai_router.RoutedProvider(ROUTING).structured("receipt_ocr", "s", "p", {},
                                                           images=[{"media_type": "image/png", "data": b"x"}]))
    assert res["provider"] == "claude" and res["category"] == "vision"


def test_usage_row_records_provider_and_fallback(registry, run):
    from app.core.db import db
    registry(claude=Fake("claude", fail="provider"), openai=Fake("openai"))
    provider.set_provider(ai_router.RoutedProvider(ROUTING))
    assert run(llm.complete("draft_reply", "s", "p", ref="p14e-fallback")) == "openai"
    row = run(db.ai_usage.find_one({"ref": "p14e-fallback"}))
    assert row["provider"] == "openai" and row["fallbacks"] == 1 and row["hops"][0]["provider"] == "claude"
    registry(claude=Fake("claude", fail="provider"), openai=Fake("openai", fail="provider"))
    assert run(llm.complete("draft_reply", "s", "p", ref="p14e-allfail")) is None
    row = run(db.ai_usage.find_one({"ref": "p14e-allfail"}))
    assert row["ok"] is False and len(row["hops"]) == 2
    by = {r["provider"]: r for r in run(llm.usage_summary(1))["providers"]}
    assert by["claude"]["failed"] >= 2 and by["openai"]["fallbacks"] >= 1


def test_mock_mode_unchanged(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "mock")
    importlib.reload(provider)
    provider.set_provider(None)
    assert provider.get_provider().name == "mock"
    monkeypatch.delenv("AI_PROVIDER")
    importlib.reload(provider)
    provider.set_provider(None)


def test_auto_without_keys_answers_with_mock(registry, monkeypatch, run):
    registry()
    monkeypatch.setenv("AI_PROVIDER", "auto")
    importlib.reload(provider)
    provider.set_provider(None)
    p = provider.get_provider()
    assert p.name == "routed"
    assert run(p.complete("s", "p", task="help_answer"))["provider"] == "mock"
    monkeypatch.delenv("AI_PROVIDER")
    importlib.reload(provider)
    provider.set_provider(None)


def test_status_and_test_without_keys(registry, run):
    registry()
    st = {s["key"]: s for s in run(ai_router.provider_status())}
    assert set(st) == {"anthropic", "openai", "opencode", "openrouter", "mock"}
    assert st["openai"]["configured"] is False and st["openai"]["mode"] == "off" and st["mock"]["mode"] == "mock"
    out = run(ai_router.test_provider("openai"))
    assert out["ok"] is True and "Mock" in out["detail"] and isinstance(out["latency_ms"], int)
    assert run(ai_router.test_provider("nope"))["ok"] is False


def test_openai_message_and_tool_mapping():
    tools = to_openai_tools([{"name": "t", "description": "d", "input_schema": {"type": "object", "properties": {}}}])
    assert tools[0]["function"]["name"] == "t" and tools[0]["function"]["parameters"]["type"] == "object"
    msgs = to_openai_messages("sys", [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": [{"type": "text", "text": "ok"},
                                          {"type": "tool_use", "id": "c1", "name": "t", "input": {"a": 1}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "done"}]}])
    assert msgs[0] == {"role": "system", "content": "sys"}
    assert msgs[2]["tool_calls"][0]["function"] == {"name": "t", "arguments": '{"a": 1}'}
    assert msgs[3] == {"role": "tool", "tool_call_id": "c1", "content": "done"}


def test_openai_provider_with_fake_client(run):
    from types import SimpleNamespace as NS

    from app.ai.openai_provider import OpenAICompatProvider

    class Completions:
        async def create(self, **kw):
            self.kw = kw
            call = NS(id="c9", function=NS(name="t", arguments='{"x": 2}'))
            return NS(choices=[NS(finish_reason="tool_calls", message=NS(content=None, tool_calls=[call]))],
                      usage=NS(prompt_tokens=5, completion_tokens=1), model="gpt-x")

    comp = Completions()
    p = OpenAICompatProvider(name="openai", api_key="k", base_url=None, model="m", model_fast="mf",
                             client=NS(chat=NS(completions=comp)))
    res = run(p.tool_call("t", "sys", [{"role": "user", "content": "go"}],
                          [{"name": "t", "description": "d", "input_schema": {"type": "object"}}], fast=True))
    assert res["tool"] == "t" and res["input"] == {"x": 2} and res["id"] == "c9" and comp.kw["model"] == "mf"
    assert res["usage"] == {"input_tokens": 5, "output_tokens": 1}
