"""Deterministic courier tracking for the demo. The scan history depends only on the carrier, the tracking number and
the dispatch date, so tests and demos see the same answer every time:

- day 0 picked up, day 1 departed origin hub, day 2 arrived destination hub, transit_days - 1 out for delivery,
  transit_days delivered (transit days per carrier from CARRIERS, plus 0-1 days from the tracking number).
- tracking numbers containing "EXC" report a failed delivery attempt (exception) on the out-for-delivery day.
- tracking numbers containing "DLV" are delivered already (handy for demos and tests)."""

import hashlib
from datetime import date, datetime, time, timedelta, timezone

from app.core.dates import TZ, local_today
from app.integrations.couriers.base import CARRIERS, DEFAULT_TRANSIT_DAYS, Courier, carrier_key

HUBS = {"lbc": ("Pasay hub", "Laguna hub"), "2go": ("Manila port", "Batangas port"),
        "dhl": ("Singapore gateway", "Manila gateway"), "fedex": ("Subic hub", "Manila hub"),
        "kerry": ("Bangkok hub", "Chonburi hub")}


def _at(d: date, hour: int) -> datetime:
    """Scan hours are local (warehouse) hours, stored in UTC."""
    return datetime.combine(d, time(hour, 0), tzinfo=TZ).astimezone(timezone.utc)


class MockCourier(Courier):
    name = "mock"

    async def track(self, carrier: str | None, tracking_no: str, *, dispatched: str | None = None,
                    dispatched_at: datetime | None = None, today: date | None = None) -> dict:
        key = carrier_key(carrier)
        moment = datetime.now(timezone.utc) if today is None else None  # a fixed `today` (tests) checks dates only
        today = today or local_today()
        tn = (tracking_no or "").upper()
        extra = int(hashlib.sha1(tn.encode()).hexdigest(), 16) % 2
        transit = (CARRIERS.get(key, {}).get("transit_days") or DEFAULT_TRANSIT_DAYS) + extra
        start = date.fromisoformat(dispatched) if dispatched else today
        if "DLV" in tn:
            start = min(start, today - timedelta(days=transit))
        origin, dest = HUBS.get(key, ("Origin hub", "Destination hub"))
        plan = [(0, 9, "in_transit", origin, "Picked up from JB Elite warehouse"),
                (1, 7, "in_transit", origin, "Departed origin hub"),
                (2, 15, "in_transit", dest, "Arrived at destination hub"),
                (transit - 1, 8, "out_for_delivery", dest, "Out for delivery")]
        if "EXC" in tn:
            plan.append((transit - 1, 17, "exception", dest, "Delivery attempt failed: consignee not available"))
        else:
            plan.append((transit, 11, "delivered", "Consignee", "Delivered, signed by receiving clerk"))
        events = []
        for day, hour, status, loc, text in sorted(plan, key=lambda p: (p[0], p[1])):
            d = start + timedelta(days=day)
            if d > today:
                break
            at = _at(d, hour)
            if day == 0 and dispatched_at and dispatched_at.astimezone(TZ).date() == d:
                at = dispatched_at.replace(second=0, microsecond=0)  # picked up when it was dispatched
            if moment and at > moment:
                break  # OPS-16: never a scan later than now
            events.append({"at": at, "status": status, "location": loc, "description": text})
        status = events[-1]["status"] if events else "in_transit"
        eta = None if status == "delivered" else (
            (today + timedelta(days=1)).isoformat() if status == "exception" else
            max(start + timedelta(days=transit), today).isoformat())
        signed = "Receiving clerk" if status == "delivered" else None
        return {"carrier": CARRIERS.get(key, {}).get("label") or carrier, "tracking_no": tracking_no,
                "status": status, "events": events, "eta": eta, "signed_by": signed, "source": self.name}
