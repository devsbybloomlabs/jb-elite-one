"""Live Bloom API. Not wired yet: needs the Bloom API key for JB Elite's workspace (docs/CLIENT-BLOCKERS.md)."""

from datetime import datetime

from app.integrations.bloom.base import verify_signature


class LiveBloom:
    mode = "live"

    async def list_campaigns(self) -> list[dict]:
        raise NotImplementedError("needs Bloom API key")

    async def campaign_stats(self, campaign_id: str) -> dict:
        raise NotImplementedError("needs Bloom API key")

    async def credit_usage(self, since: datetime | None = None) -> dict:
        raise NotImplementedError("needs Bloom API key")

    def verify_signature(self, body: bytes, header: str | None) -> bool:
        return verify_signature(body, header)
