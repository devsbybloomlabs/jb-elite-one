"""Courier and freight tracking adapters (INT-07). Only the deterministic `mock` adapter exists until JB Elite names
its carriers and shares API credentials (PLACEHOLDER); carrier emails are read by the AI instead (see
modules/logistics/tracking.py)."""

from app.integrations.couriers.base import CARRIERS, Courier, carrier_key, get_courier

__all__ = ["CARRIERS", "Courier", "carrier_key", "get_courier"]
