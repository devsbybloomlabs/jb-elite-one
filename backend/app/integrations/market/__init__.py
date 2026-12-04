"""Market data adapters (INT-09): public sources plus any licensed feed JB Elite approves. Only the mock exists
until a feed is approved; see `base.py` for the contract a real adapter must meet."""

from app.integrations.market.base import MarketSource, get_source

__all__ = ["MarketSource", "get_source"]
