"""/api/geofences (P13b, Sprout geofencing): office, warehouse and customer-site fences, a circle (centre + radius) or a
polygon. Clock-ins are checked against the fences that apply to the person's roles; outside every fence the clock-in is
flagged and, when the rule says so, needs a reason. HR edits the fences; anyone signed in can check a point."""

import math

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.core import quota
from app.core import audit
from app.core.auth import current_user
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import actor, ensure_company, out

router = APIRouter(prefix="/geofences", tags=["geofences"])
TYPES = ("office", "warehouse", "customer_site")


def distance_m(lat1, lng1, lat2, lng2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def in_polygon(lat: float, lng: float, poly: list[list[float]]) -> bool:
    """Ray casting on [lng, lat] points (GeoJSON order)."""
    inside, j = False, len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def contains(fence: dict, lat: float, lng: float, accuracy_m: float | None = None) -> bool:
    slack = min(accuracy_m or 0, 50)  # a fix's uncertainty widens a circle a little, never a lot
    if fence.get("polygon"):
        return in_polygon(lat, lng, fence["polygon"])
    return distance_m(lat, lng, fence["lat"], fence["lng"]) <= fence["radius_m"] + slack


async def fences_for(user: dict, company_id: str | None) -> list[dict]:
    q = {"active": True, "company_id": company_id} if company_id else {"active": True}
    roles = set(user.get("role_ids") or [])
    return [f async for f in db.geofences.find(q) if not f.get("roles") or roles & set(f["roles"])]


async def check(user: dict, company_id: str | None, lat: float | None, lng: float | None, accuracy_m: float | None) -> dict:
    """{fenced: there are fences for this person, inside: bool|None, fence: {id, name}|None}."""
    fences = await fences_for(user, company_id)
    if not fences or lat is None or lng is None:
        return {"fenced": bool(fences), "inside": None if not fences else False, "fence": None}
    hit = next((f for f in fences if contains(f, lat, lng, accuracy_m)), None)
    return {"fenced": True, "inside": bool(hit), "fence": {"id": hit["_id"], "name": hit["name"]} if hit else None}


def _centre(fence: dict) -> tuple[float, float]:
    if fence.get("polygon"):
        pts = fence["polygon"]  # [lng, lat]
        return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)
    return fence["lat"], fence["lng"]


def shape(fence: dict) -> dict:
    """The part of a fence a map needs (name and outline), for posts and attendance rows."""
    return {"id": fence["_id"], "name": fence["name"], "type": fence.get("type"), "lat": fence.get("lat"), "lng": fence.get("lng"),
            "radius_m": fence.get("radius_m"), "polygon": fence.get("polygon")}


async def describe(user: dict, company_id: str | None, lat: float | None, lng: float | None,
                   accuracy_m: float | None = None) -> dict | None:
    """The fence nearest a point: {name, inside, distance_m, fence}. None when no fence applies (P14B place line)."""
    if lat is None or lng is None:
        return None
    best = None
    for f in await fences_for(user, company_id):
        inside = contains(f, lat, lng, accuracy_m)
        c = _centre(f)
        d = 0.0 if inside else max(0.0, distance_m(lat, lng, *c) - (f.get("radius_m") or 0))
        if best is None or (inside, -d) > (best["inside"], -best["distance_m"]):
            best = {"name": f["name"], "inside": inside, "distance_m": round(d), "fence": shape(f)}
    return best


class FenceIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    type: str = Field("office", pattern="^(office|warehouse|customer_site)$")
    company_id: str
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    radius_m: float | None = Field(None, gt=0, le=20000)
    polygon: list[list[float]] | None = None
    roles: list[str] = []
    customer_code: str | None = None
    active: bool = True

    @model_validator(mode="after")
    def _shape(self):
        if self.polygon:
            if len(self.polygon) < 3 or any(len(p) != 2 for p in self.polygon):
                raise ValueError("A polygon needs at least 3 [lng, lat] points")
        elif self.lat is None or self.lng is None or not self.radius_m:
            raise ValueError("Give a centre (lat, lng) and a radius in metres, or a polygon")
        return self


@router.get("")
async def list_fences(user: dict = Depends(require("hr"))):
    return {"items": [out(f) async for f in db.geofences.find(scope_filter(user)).sort("name", 1)]}


@router.post("")
async def create_fence(body: FenceIn, user: dict = Depends(require("hr", "edit"))):
    ensure_company(user, body.company_id)
    doc = {"_id": new_id("gf"), **body.model_dump(), "created_by": actor(user), "created_at": now()}
    await db.geofences.insert_one(doc)
    await audit.log(user, "geofence.created", "geofence", doc["_id"], after=body.model_dump(), company_id=body.company_id)
    return out(doc)


@router.put("/{fid}")
async def update_fence(fid: str, body: FenceIn, user: dict = Depends(require("hr", "edit"))):
    before = await db.geofences.find_one({"_id": fid, **scope_filter(user)})
    if not before:
        raise HTTPException(404, "Fence not found")
    ensure_company(user, body.company_id)
    await db.geofences.update_one({"_id": fid}, {"$set": {**body.model_dump(), "updated_at": now()}})
    await audit.log(user, "geofence.updated", "geofence", fid, before=before, after=body.model_dump(), company_id=body.company_id)
    return out(await db.geofences.find_one({"_id": fid}))


@router.delete("/{fid}")
async def delete_fence(fid: str, user: dict = Depends(require("hr", "edit"))):
    f = await db.geofences.find_one({"_id": fid, **scope_filter(user)})
    if not f:
        raise HTTPException(404, "Fence not found")
    await db.geofences.update_one({"_id": fid}, {"$set": {"active": False, "updated_at": now()}})
    await audit.log(user, "geofence.deactivated", "geofence", fid, company_id=f.get("company_id"))
    return {"ok": True}


class CheckIn(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0)


@router.post("/check")
async def check_point(body: CheckIn, user: dict = Depends(quota.limit("geo_check", 300))):
    """Before clocking in: am I inside a fence that applies to me?"""
    company = next((c for c in user.get("company_ids") or [] if c != "*"), None)
    res = await check(user, company, body.lat, body.lng, body.accuracy_m)
    res["work_hours"] = await _work_hours_now()  # P18B: the office-area clock-in card only shows then
    return res


async def _work_hours_now() -> bool:
    """A working day, from an hour before shift start until an hour after the shift would end."""
    from app.core.dates import local_now
    from app.modules.hr.common import attendance_policy  # late import: hr imports geo
    pol = await attendance_policy()
    t = local_now()
    if t.weekday() not in pol.get("work_days", [0, 1, 2, 3, 4]):
        return False
    hh, _, mm = str(pol.get("shift_start", "08:30")).partition(":")
    start = int(hh) * 60 + int(mm)
    minutes = t.hour * 60 + t.minute
    return start - 60 <= minutes <= start + int(float(pol.get("hours_per_day") or 8) * 60) + 60


@router.post("/place")
async def place_now(body: CheckIn, user: dict = Depends(quota.limit("geo_place", 120))):
    """P23 (SOP: "verify that the displayed location is correct"): where this fix is, in words, before the person clocks
    in or out or posts. Office, customer pin, street address or coordinates; never a distance to the office."""
    from app.modules.geo import place as places  # late import: place imports this router
    company = next((c for c in user.get("company_ids") or [] if c != "*"), None)
    res = await places.resolve(user, company, body.lat, body.lng, body.accuracy_m, timeout=3)
    return {k: res.get(k) for k in ("place", "place_kind", "place_ref", "place_pending")}
