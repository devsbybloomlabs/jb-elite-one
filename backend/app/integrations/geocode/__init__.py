"""Reverse geocoding: a pair of coordinates in, a short human address out ("Ayala Ave, Bel-Air, Makati City").

Providers (setting GEOCODE_PROVIDER): nominatim (OpenStreetMap, default, dev and demo use only), google, mapbox, off.
Results are cached by coordinates rounded to about 25 m in `geocode_cache` (TTL 90 days), so the same spot is never
looked up twice. Nominatim's usage policy is respected: one request per second at most, a descriptive User-Agent, no
bulk use. Coordinates leave the system for the chosen provider; that is said on the integrations card.

`reverse()` never raises: it returns None when the provider is off, slow or failing, and the caller keeps the
coordinates and fills the label in later (see `app/modules/geo/place.py`)."""

import asyncio
import logging
import time

import httpx

from app.core.db import db, register_indexes
from app.core.ids import now
from app.core.settings_store import get_setting

log = logging.getLogger("geocode")

CACHE_TTL_DAYS = 90
GRID_DEG = 0.00025  # about 28 m of latitude
USER_AGENT = "JB Elite One (dev)"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
PROVIDERS = ("nominatim", "google", "mapbox", "off")

_gate = asyncio.Lock()
_last_call = 0.0  # monotonic time of the last Nominatim request


def provider() -> str:
    p = (get_setting("GEOCODE_PROVIDER", "nominatim") or "nominatim").lower()
    return p if p in PROVIDERS else "nominatim"


def cache_key(lat: float, lng: float) -> str:
    return f"{round(lat / GRID_DEG)}:{round(lng / GRID_DEG)}"


@register_indexes
async def _indexes():
    await db.geocode_cache.create_index("at", expireAfterSeconds=CACHE_TTL_DAYS * 86400)


def _join(*parts) -> str:
    out: list[str] = []
    for p in parts:
        p = (p or "").strip()
        if p and p.lower() not in [o.lower() for o in out]:
            out.append(p)
    return ", ".join(out)


def short_nominatim(data: dict) -> str | None:
    a = data.get("address") or {}
    road = a.get("road") or a.get("pedestrian") or a.get("footway") or a.get("path")
    if road and a.get("house_number"):
        road = f"{a['house_number']} {road}"
    area = a.get("suburb") or a.get("neighbourhood") or a.get("quarter") or a.get("city_district") or a.get("hamlet")
    city = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or a.get("county")
    name = data.get("name") if not road else None
    label = _join(road or name, area, city)
    if not label:
        label = _join(*(str(data.get("display_name") or "").split(",")[:3]))
    return label or None


def short_google(data: dict) -> str | None:
    for r in data.get("results") or []:
        comps = {t: c["long_name"] for c in r.get("address_components", []) for t in c.get("types", [])}
        road = comps.get("route")
        if road and comps.get("street_number"):
            road = f"{comps['street_number']} {road}"
        label = _join(road or comps.get("premise"), comps.get("sublocality") or comps.get("neighborhood"), comps.get("locality"))
        if label:
            return label
    return None


def short_mapbox(data: dict) -> str | None:
    feats = data.get("features") or []
    if not feats:
        return None
    parts = [p.strip() for p in str(feats[0].get("place_name") or "").split(",")]
    return _join(*parts[:3]) or None


async def _nominatim(c: httpx.AsyncClient, lat: float, lng: float) -> str | None:
    global _last_call
    async with _gate:  # one request per second, across the whole process
        wait = 1.05 - (time.monotonic() - _last_call)
        if wait > 0:
            await asyncio.sleep(wait)
        _last_call = time.monotonic()
        r = await c.get(NOMINATIM_URL, params={"format": "jsonv2", "lat": lat, "lon": lng, "zoom": 18, "addressdetails": 1,
                                               "accept-language": "en"})
    r.raise_for_status()
    return short_nominatim(r.json())


async def _google(c: httpx.AsyncClient, lat: float, lng: float) -> str | None:
    key = get_setting("GEOCODE_GOOGLE_KEY")
    if not key:
        raise RuntimeError("No Google key saved")
    r = await c.get("https://maps.googleapis.com/maps/api/geocode/json", params={"latlng": f"{lat},{lng}", "key": key, "language": "en"})
    r.raise_for_status()
    data = r.json()
    if data.get("status") not in ("OK", "ZERO_RESULTS"):
        raise RuntimeError(f"Google answered {data.get('status')}")
    return short_google(data)


async def _mapbox(c: httpx.AsyncClient, lat: float, lng: float) -> str | None:
    token = get_setting("GEOCODE_MAPBOX_TOKEN")
    if not token:
        raise RuntimeError("No Mapbox token saved")
    r = await c.get(f"https://api.mapbox.com/geocoding/v5/mapbox.places/{lng},{lat}.json",
                    params={"access_token": token, "limit": 1, "types": "address,poi,neighborhood,locality,place", "language": "en"})
    r.raise_for_status()
    return short_mapbox(r.json())


async def lookup(lat: float, lng: float, *, timeout: float = 3.0) -> str | None:
    """Ask the provider (no cache). Raises on failure; used by the card's Test."""
    p = provider()
    if p == "off":
        raise RuntimeError("Reverse geocoding is switched off")
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": USER_AGENT}) as c:
        fn = {"nominatim": _nominatim, "google": _google, "mapbox": _mapbox}[p]
        return await asyncio.wait_for(fn(c, lat, lng), timeout=timeout + 1)


async def reverse(lat: float | None, lng: float | None, *, timeout: float = 3.0) -> str | None:
    """A short address for the point, from the cache or the provider. None when unavailable (never raises)."""
    if lat is None or lng is None or provider() == "off":
        return None
    key = cache_key(lat, lng)
    hit = await db.geocode_cache.find_one({"_id": key}, {"label": 1})
    if hit:
        return hit["label"] or None
    try:
        label = await lookup(lat, lng, timeout=timeout)
    except Exception as e:  # slow, blocked or out of quota: the caller keeps coordinates and retries later
        log.warning("reverse geocode failed (%s): %s", provider(), e.__class__.__name__)
        return None
    if label:  # an empty answer (open sea) is not cached, so a later provider change gets another go
        await db.geocode_cache.update_one({"_id": key}, {"$set": {"label": label, "provider": provider(), "at": now()}}, upsert=True)
    return label
