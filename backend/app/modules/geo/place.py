"""Where a person actually is, in words (clock-ins, stories, visits and presence all use this one function).

Order: inside an active geofence (the office or site name), then within a small radius of a customer's map pin in the
same company ("At <customer>", rule `place_customer_radius_m`), then a reverse-geocoded address, then rounded
coordinates. It never reports a distance to the office: field staff work at client sites, so "24 km from the office"
says nothing about where they are.

The result is merged into the stored geo object: `place` (label), `place_kind` (office | customer | address | coords),
`place_ref` (fence id or customer code). The older `near`, `near_inside`, `near_m` and `fence` keys are still written
for the office and customer cases so older clients keep working. Reverse geocoding never blocks the caller: with a
short timeout; if it fails the label is the coordinates, `place_pending` is set and `fill_later` completes it."""

import asyncio
import logging
import math

from app import rules
from app.core.db import db
from app.integrations import geocode
from app.modules.geo import router as fences
from app.rules import seed, validator

log = logging.getLogger("place")

DEFAULT_RADIUS = {"radius_m": 250}
R = 111320.0  # metres per degree of latitude
_tasks: set[asyncio.Task] = set()
PLACE_KEYS = ("place", "place_kind", "place_ref", "place_ref_name", "place_pending", "near", "near_inside", "near_m", "fence")


@validator("place_customer_radius_m")
def _v_radius(value):
    if not isinstance(value, dict) or not isinstance(value.get("radius_m"), (int, float)) or not 10 <= value["radius_m"] <= 5000:
        raise ValueError("radius_m must be a number from 10 to 5000 metres")


async def seed_rules(db_):
    await seed(db_, "place_customer_radius_m", DEFAULT_RADIUS, category="hr", label="Customer place radius",
               description="How close (metres) a clock-in, story or visit must be to a customer's map pin to be labelled "
                           "\"At <customer>\" instead of a street address.", placeholder=True)


def coords_label(lat: float, lng: float) -> str:
    return f"{lat:.4f}, {lng:.4f}"


async def customer_near(company_id: str | None, lat: float, lng: float, radius_m: float) -> tuple[dict, float] | None:
    """The nearest customer pin inside radius_m (same company when one is given)."""
    dlat = radius_m / R
    dlng = radius_m / (R * max(0.2, math.cos(math.radians(lat))))
    q: dict = {"lat": {"$gte": lat - dlat, "$lte": lat + dlat}, "lng": {"$gte": lng - dlng, "$lte": lng + dlng}}
    if company_id:
        q["company_id"] = company_id
    best = None
    async for c in db.customers.find(q, {"code": 1, "name": 1, "lat": 1, "lng": 1}):
        d = fences.distance_m(lat, lng, c["lat"], c["lng"])
        if d <= radius_m and (best is None or d < best[1]):
            best = (c, d)
    return best


async def resolve(user: dict, company_id: str | None, lat: float | None, lng: float | None, accuracy_m: float | None = None,
                  *, timeout: float = 2.5) -> dict:
    """Fields to merge into a geo object. {} when there is no point."""
    if lat is None or lng is None:
        return {}
    fence = None
    try:
        for f in await fences.fences_for(user, company_id):
            if fences.contains(f, lat, lng, accuracy_m):
                fence = f
                break
    except Exception:
        log.exception("fence lookup failed")
    if fence:
        return {"place": f"At {fence['name']}", "place_kind": "office", "place_ref": fence["_id"], "near": fence["name"],
                "near_inside": True, "near_m": 0, "fence": fences.shape(fence)}
    radius = float((await rules.get("place_customer_radius_m", DEFAULT_RADIUS) or DEFAULT_RADIUS).get("radius_m") or 250)
    hit = await customer_near(company_id, lat, lng, radius)
    if hit:
        c, d = hit
        return {"place": f"At {c['name']}", "place_kind": "customer", "place_ref": c["code"], "near": c["name"],
                "near_inside": True, "near_m": round(d)}
    label = await geocode.reverse(lat, lng, timeout=timeout)
    if label:
        return {"place": label, "place_kind": "address", "place_ref": None}
    return {"place": coords_label(lat, lng), "place_kind": "coords", "place_ref": None,
            "place_pending": geocode.provider() != "off"}


def customer_place(code: str, name: str) -> dict:
    """The place for a record that names its customer outright (a visit check-in at that customer)."""
    return {"place": f"At {name}", "place_kind": "customer", "place_ref": code, "near": name, "near_inside": True}


def apply(geo: dict | None, fields: dict) -> dict | None:
    """Merge resolve()'s fields into geo, dropping any older place keys first."""
    if not geo:
        return geo
    for k in PLACE_KEYS:
        geo.pop(k, None)
    geo.update(fields)
    return geo


def schedule_fill(geo: dict | None, targets: list[tuple[str, str, list[str]]]) -> None:
    """When the label is still coordinates, look the address up in the background and write it into every
    (collection, document id, [geo field paths]) target. Never raises; a miss stays coordinates until the backfill."""
    if not geo or not geo.get("place_pending"):
        return
    task = asyncio.get_running_loop().create_task(_fill(geo["lat"], geo["lng"], targets))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _fill(lat: float, lng: float, targets: list[tuple[str, str, list[str]]]):
    try:
        for delay in (0, 5, 30):
            await asyncio.sleep(delay)
            label = await geocode.reverse(lat, lng, timeout=10)
            if label:
                await write_label(targets, label)
                return
    except Exception:
        log.exception("background place fill failed")


async def write_label(targets: list[tuple[str, str, list[str]]], label: str):
    for coll, _id, paths in targets:
        sets = {}
        for p in paths:
            sets.update({f"{p}.place": label, f"{p}.place_kind": "address", f"{p}.place_pending": False})
        await db[coll].update_one({"_id": _id, **{f"{paths[0]}.place_pending": True}}, {"$set": sets})
