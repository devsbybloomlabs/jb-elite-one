"""Model provider interface. The real Claude adapter is wired in P2 (key from env, AI-10)."""

from typing import Protocol


class Provider(Protocol):
    name: str

    async def complete(self, system: str, prompt: str, **kw) -> dict:
        """Returns {"text": str, "confidence": float | None, "usage": {...}}."""


class MockProvider:
    name = "mock"

    async def complete(self, system: str, prompt: str, **kw) -> dict:
        return {"text": f"[mock] {prompt[:200]}", "confidence": 0.9, "usage": {"input_tokens": 0, "output_tokens": 0}}


def get_provider() -> Provider:
    return MockProvider()
