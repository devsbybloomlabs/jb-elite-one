"""Courier adapter contract: `track(carrier, tracking_no) -> {status, events[], eta}`.

status is one of the shipment statuses used by logistics (in_transit, at_port, customs, out_for_delivery, delivered,
exception). events: [{at, status, location, description}] oldest first. eta: YYYY-MM-DD or None.

CARRIERS is PLACEHOLDER: the carriers seen in demo data with the email domains their tracking notices come from,
so the AI only reads carrier emails from known senders. Replace with JB Elite's real carrier list."""

import re

from app.core.settings_store import get_setting

CARRIERS = {
    "lbc": {"label": "LBC Express", "domains": ["lbcexpress.com", "lbc.example"], "transit_days": 3},
    "2go": {"label": "2GO Express", "domains": ["2go.com.ph", "2go.example"], "transit_days": 4},
    "dhl": {"label": "DHL Express", "domains": ["dhl.com", "dhl.example"], "transit_days": 5},
    "fedex": {"label": "FedEx", "domains": ["fedex.com", "fedex.example"], "transit_days": 5},
    "kerry": {"label": "Kerry Express", "domains": ["kerryexpress.com", "kerry.example"], "transit_days": 3},
}
DEFAULT_TRANSIT_DAYS = 4


def carrier_key(name: str | None) -> str | None:
    """'LBC Express' -> 'lbc'; unknown carriers -> None."""
    low = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    for key, c in CARRIERS.items():
        if low.startswith(key) or low == re.sub(r"[^a-z0-9]", "", c["label"].lower()):
            return key
    return None


def carrier_for_sender(email: str | None) -> str | None:
    domain = (email or "").lower().rsplit("@", 1)[-1]
    for key, c in CARRIERS.items():
        if any(domain == d or domain.endswith("." + d) for d in c["domains"]):
            return key
    return None


class Courier:
    name = "base"

    async def track(self, carrier: str | None, tracking_no: str, *, dispatched: str | None = None,
                    dispatched_at=None) -> dict:
        raise NotImplementedError


def get_courier(carrier: str | None = None) -> Courier:
    """One adapter per carrier once real APIs exist; COURIER_MODE=mock (default) serves every carrier."""
    mode = get_setting("COURIER_MODE", "mock")
    if mode == "mock":
        from app.integrations.couriers.mock import MockCourier
        return MockCourier()
    raise NotImplementedError(f"No courier adapter for mode {mode!r} yet (needs the carrier's API credentials)")
