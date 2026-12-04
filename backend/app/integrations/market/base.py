"""Contract for a market data source (INT-09).

A source returns signals shaped like `market_signals` rows:
    {external_id, kind: expansion|investment|technology|prospect, title, company, country, est_value_minor | None,
     currency, source, url | None, at (datetime, UTC), summary}
`external_id` must be stable so a re-run of the sweep updates instead of duplicating. Sources are listed in the
`market_feed` rule; a licensed feed is only called when its entry has `licensed: true` and `enabled: true`
(JB Elite approval pending, so only the mock is wired)."""

from datetime import datetime
from typing import Protocol

KINDS = ("expansion", "investment", "technology", "prospect")


class MarketSource(Protocol):
    key: str
    label: str

    async def fetch(self, since: datetime | None = None) -> list[dict]:
        ...


def get_source(key: str) -> MarketSource:
    if key == "mock_public":
        from app.integrations.market.mock import MockPublicSource
        return MockPublicSource()
    raise NotImplementedError(f"No market data adapter for {key!r} yet (needs JB Elite's approval and the feed's API)")
