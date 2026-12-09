"""SVC-04 engineer availability, live map and heat map, plus the engineer's own endpoints: location pings and
"my jobs". Managers see every engineer of their companies; an engineer sees only themself and their own jobs."""

from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import audit
from app.core.dates import local_today
from app.core.db import db
from app.core.ids import new_id, now
from app.core.rbac import require, scope_filter
from app.modules.common import ensure_company, out
from app.modules.service import common
from app.modules.service.dispatch import engineer_state

router = APIRouter()
HEAT_DAYS = 90


async def _engineers(user: dict, company_id: str | None = None) -> list[dict]:
    if company_id:
        ensure_company(user, company_id)
    users = await common.engineers(company_id)
    if not common.is_manager(user):
        users = [u for u in users if u["_id"] == user["_id"]]
    companies = user.get("company_ids") or []
    if "*" not in companies:
        users = [u for u in users if "*" in (u.get("company_ids") or []) or set(u.get("company_ids") or []) & set(companies)]
    return users


@router.get("/engineers")
async def list_engineers(user: dict = Depends(require("service")), company_id: str | None = None):
    rows = []
    for u in await _engineers(user, company_id):
        st = await engineer_state(u)
        rows.append({"user_id": st["user_id"], "name": st["name"], "company_id": st["company_id"],
                     "company_ids": st["company_ids"], "status": st["status"], "open_jobs": st["open_jobs"],
                     "position": st["position"], "certifications": st["certifications"],
                     "skills": [{"skill": k, "level": v} for k, v in sorted(st["skills"].items(), key=lambda kv: -kv[1])]})
    return rows


@router.get("/map")
async def service_map(user: dict = Depends(require("service")), company_id: str | None = None):
    engineers = [{"user_id": e["user_id"], "name": e["name"], "lat": e["position"]["lat"], "lng": e["position"]["lng"],
                  "at": e["position"]["at"], "status": e["status"], "open_jobs": e["open_jobs"]}
                 for e in await list_engineers(user, company_id) if e["position"]]
    tq = {**common.ticket_filter(user), "status": {"$in": list(common.OPEN_STATUSES)}}
    if company_id:
        tq["company_id"] = company_id
    open_t = [t async for t in db.tickets.find(tq, {"number": 1, "customer_code": 1, "customer_name": 1, "priority": 1,
                                                    "status": 1, "assigned_to": 1}).limit(1000)]
    hq = {**common.ticket_filter(user), "created_at": {"$gte": now() - timedelta(days=HEAT_DAYS)}}
    if company_id:
        hq["company_id"] = company_id
    counts: dict[str, int] = {}
    async for r in db.tickets.aggregate([{"$match": hq}, {"$group": {"_id": "$customer_code", "n": {"$sum": 1}}}]):
        counts[r["_id"]] = r["n"]
    codes = list({t["customer_code"] for t in open_t} | set(counts))
    pins = {c["code"]: c async for c in db.customers.find({"code": {"$in": codes}, "lat": {"$ne": None}},
                                                          {"code": 1, "lat": 1, "lng": 1})}
    tickets = [{"id": t["_id"], "number": t.get("number"), "customer_name": t.get("customer_name"),
                "lat": pins[t["customer_code"]]["lat"], "lng": pins[t["customer_code"]]["lng"],
                "priority": t.get("priority"), "status": t.get("status"), "assigned_to": t.get("assigned_to")}
               for t in open_t if t.get("customer_code") in pins]
    top = max(counts.values(), default=1)
    heat = [[pins[c]["lat"], pins[c]["lng"], round(n / top, 3)] for c, n in counts.items() if c in pins]
    return {"engineers": engineers, "tickets": tickets, "heat": heat}


class LocationIn(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    accuracy_m: float | None = Field(None, ge=0, le=100_000)


@router.post("/me/location")
async def ping_location(body: LocationIn, user: dict = Depends(require("service", "create"))):
    doc = {"_id": new_id("epos"), "user_id": user["_id"], "name": user.get("name"),
           "company_id": (user.get("company_ids") or [None])[0], "lat": body.lat, "lng": body.lng,
           "accuracy_m": body.accuracy_m, "at": now(), "source": "ping"}
    await db.engineer_positions.insert_one(doc)
    await audit.log(user, "engineer.location", "engineer_position", doc["_id"],
                    after={"lat": body.lat, "lng": body.lng, "accuracy_m": body.accuracy_m}, company_id=doc["company_id"])
    return out(doc)


@router.get("/me/jobs")
async def my_jobs(user: dict = Depends(require("service"))):
    tq = {**scope_filter(user), "assigned_to.id": user["_id"], "status": {"$in": list(common.OPEN_STATUSES)}}
    # every critical and high ticket, then the newest others, so neither an old urgent job nor a fresh assignment is
    # hidden by a backlog; re-sorted by priority below
    proj = {"events": 0, "notes": 0, "ai.similar": 0}
    tickets = [out(t) async for t in db.tickets.find({**tq, "priority": {"$in": ["critical", "high"]}}, proj)
               .sort("created_at", 1).limit(200)]
    tickets += [out(t) async for t in db.tickets.find({**tq, "priority": {"$nin": ["critical", "high"]}}, proj)
                .sort("created_at", -1).limit(max(0, 200 - len(tickets)))]
    order = {"critical": 0, "high": 1, "normal": 2, "low": 3}
    tickets.sort(key=lambda t: (order.get(t.get("priority"), 2), t.get("created_at")))
    # today and upcoming jobs first, then the 50 most recent past-due open jobs (a stale backlog never hides today)
    wq = {"engineer.id": user["_id"], "status": {"$in": list(common.WO_OPEN)}}
    day0 = datetime.combine(local_today() - timedelta(days=1), time.min, tzinfo=timezone.utc)
    overdue = [out(w) async for w in db.work_orders.find({**wq, "scheduled_start": {"$lt": day0}})
               .sort("scheduled_start", -1).limit(50)]
    upcoming = [out(w) async for w in db.work_orders.find({**wq, "scheduled_start": {"$gte": day0}})
                .sort("scheduled_start", 1).limit(200)]
    wos = upcoming + overdue
    # SVC-12: what the job is, how urgent, and where (an address and a pin for directions) without opening it
    tix = {t["_id"]: t async for t in db.tickets.find({"_id": {"$in": [w["ticket_id"] for w in wos if w.get("ticket_id")]}},
                                                      {"subject": 1, "priority": 1})}
    custs = {c["code"]: c async for c in db.customers.find({"code": {"$in": list({w.get("customer_code") for w in wos})}},
                                                           {"code": 1, "address": 1, "lat": 1, "lng": 1})}
    for w in wos:
        tk, cu = tix.get(w.get("ticket_id")) or {}, custs.get(w.get("customer_code")) or {}
        w.update(ticket_subject=tk.get("subject"), priority=tk.get("priority"), address=cu.get("address"),
                 lat=cu.get("lat"), lng=cu.get("lng"))
    # the lists are capped; the totals let the apps say "312 work orders" instead of the page size
    return {"tickets": tickets, "work_orders": wos, "tickets_total": await db.tickets.count_documents(tq),
            "work_orders_total": await db.work_orders.count_documents(wq)}
