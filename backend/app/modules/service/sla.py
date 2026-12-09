"""SVC-08 SLA monitoring: response and resolution clocks per ticket, a 15-minute job that warns at `warn_at_pct` of
a window and flags breaches (each notification once per ticket and window), and `GET /sla`.

Tickets from before P6 have no `sla` block; it is computed lazily from `common.sla_due` (and stored by the job)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.core import jobs
from app.core.db import db
from app.core.ids import now
from app.core.notifications import notify
from app.core.rbac import require
from app.modules.common import ensure_company
from app.modules.service.common import OPEN_STATUSES, sla_due, ticket_filter
from app.modules.service.rules import DEFAULT_SLA
from app.rules import get

router = APIRouter()
WINDOWS = ("response", "resolution")


async def ensure_sla(t: dict) -> dict:
    """The ticket's SLA block; computed from its priority (and contract tier) when missing."""
    sla = t.get("sla") or {}
    if sla.get("response_due_at") and sla.get("resolution_due_at"):
        return sla
    tier = sla.get("tier")
    if not tier and t.get("contract_id"):
        c = await db.service_contracts.find_one({"_id": t["contract_id"]}, {"tier": 1})
        tier = (c or {}).get("tier")
    return {**await sla_due(t["created_at"], t.get("priority") or "normal", tier),
            "warned": sla.get("warned") or [], "breached": sla.get("breached") or []}


def _minutes(delta) -> int:
    return int(delta.total_seconds() // 60)


def warn_of(cfg: dict | None) -> tuple[float, float]:
    """(warn_at_pct, warn_minutes_before) from the service_sla rule."""
    cfg = cfg or DEFAULT_SLA
    return (float(cfg.get("warn_at_pct", DEFAULT_SLA["warn_at_pct"])),
            float(cfg.get("warn_minutes_before", DEFAULT_SLA["warn_minutes_before"])))


def clock(t: dict, sla: dict, at: datetime, warn_pct: float, warn_minutes: float | None = None) -> dict:
    """State of each running window. A window stops when its event happens (first response / resolution).
    At risk once `warn_pct` of the window is used or `warn_minutes` or fewer are left, whichever comes first."""
    if warn_minutes is None:
        warn_minutes = DEFAULT_SLA["warn_minutes_before"]
    created = t["created_at"]
    is_open = t.get("status") in OPEN_STATUSES
    windows = {}
    for kind, due, done in (("response", sla["response_due_at"], t.get("first_response_at")),
                            ("resolution", sla["resolution_due_at"], t.get("resolved_at") if not is_open else None)):
        if done or not is_open:
            end = done or t.get("resolved_at") or t.get("closed_at")
            windows[kind] = {"due_at": due, "running": False,
                             "state": "breached" if end and end > due else "ok", "minutes_left": None}
            continue
        span = max((due - created).total_seconds(), 1)
        used = (at - created).total_seconds() / span * 100
        left = (due - at).total_seconds() / 60
        state = "breached" if at >= due else "at_risk" if used >= warn_pct or left <= warn_minutes else "ok"
        windows[kind] = {"due_at": due, "running": True, "state": state, "minutes_left": _minutes(due - at),
                         "used_pct": round(used, 1)}
    order = {"ok": 0, "at_risk": 1, "breached": 2}
    state = max((w["state"] for w in windows.values()), key=order.get)
    running = [w["minutes_left"] for w in windows.values() if w["running"]]
    return {"response_due_at": sla["response_due_at"], "resolution_due_at": sla["resolution_due_at"],
            "state": state, "minutes_left": min(running) if running else None, "windows": windows}


async def sla_state(t: dict, at: datetime | None = None) -> dict:
    """`{response_due_at, resolution_due_at, state: ok|at_risk|breached, minutes_left, windows}` for a ticket."""
    return clock(t, await ensure_sla(t), at or now(), *warn_of(await get("service_sla", DEFAULT_SLA)))


async def open_states(scope: dict) -> list[tuple[dict, dict]]:
    warn, at, rows = warn_of(await get("service_sla", DEFAULT_SLA)), now(), []
    async for t in db.tickets.find({**scope, "status": {"$in": list(OPEN_STATUSES)}, "source": {"$ne": "history"}},
                                   {"events": 0, "notes": 0, "ai": 0}):
        rows.append((t, clock(t, await ensure_sla(t), at, *warn)))
    return rows


async def counts(scope: dict) -> dict:
    rows = await open_states(scope)
    return {"open": len(rows), "at_risk": sum(s["state"] == "at_risk" for _, s in rows),
            "breached": sum(s["state"] == "breached" for _, s in rows)}


@router.get("/sla")
async def list_sla(user: dict = Depends(require("service")), state: str | None = Query(None, pattern="^(ok|at_risk|breached)$"),
                   company_id: str | None = None, limit: int = Query(200, ge=1, le=1000)):
    scope = ticket_filter(user)
    if company_id:
        ensure_company(user, company_id)
        scope["company_id"] = company_id
    rows = [(t, s) for t, s in await open_states(scope) if not state or s["state"] == state]
    rows.sort(key=lambda r: (r[1]["minutes_left"] if r[1]["minutes_left"] is not None else 10 ** 9))
    items = [{"id": t["_id"], "number": t.get("number"), "subject": t.get("subject"), "customer_name": t.get("customer_name"),
              "company_id": t.get("company_id"), "priority": t.get("priority"), "status": t.get("status"),
              "assigned_to": t.get("assigned_to"), "created_at": t["created_at"],
              **{k: s[k] for k in ("response_due_at", "resolution_due_at", "minutes_left", "state")},
              "windows": {k: {"state": w["state"], "minutes_left": w["minutes_left"]} for k, w in s["windows"].items()}}
             for t, s in rows]
    return {"items": items[:limit], "total": len(items)}


async def sla_job() -> dict:
    """Warn once at the warning point and flag each breach once, per ticket and window (conditional $addToSet)."""
    warned = breached = stored = 0
    for t, s in await open_states({}):
        if not (t.get("sla") or {}).get("resolution_due_at"):
            sla = await ensure_sla(t)
            res = await db.tickets.update_one({"_id": t["_id"], "sla.resolution_due_at": {"$exists": False}},
                                              {"$set": {"sla": sla}})
            stored += res.modified_count
        for kind in WINDOWS:
            w = s["windows"][kind]
            if not w["running"] or w["state"] == "ok":
                continue
            field = "breached" if w["state"] == "breached" else "warned"
            res = await db.tickets.update_one({"_id": t["_id"], f"sla.{field}": {"$ne": kind}},
                                              {"$addToSet": {f"sla.{field}": kind}})
            if not res.modified_count:
                continue
            who = [(t.get("assigned_to") or {}).get("id")] if t.get("assigned_to") else None
            label = f"{t.get('number') or t['_id']} {t.get('customer_name') or ''}".strip()
            if field == "breached":
                breached += 1
                await notify(title=f"SLA breached: {label}", tier="urgent", user_ids=who, roles=["service_manager"],
                             body=f"The {kind} deadline passed ({w['due_at']:%Y-%m-%d %H:%M} UTC).",
                             link=f"/service/tickets/{t['_id']}", entity="ticket", entity_id=t["_id"])
            else:
                warned += 1
                await notify(title=f"SLA at risk: {label}", user_ids=who, roles=["service_manager"],
                             body=f"{w['minutes_left']} minutes left on the {kind} window.",
                             link=f"/service/tickets/{t['_id']}", entity="ticket", entity_id=t["_id"])
    return {"warned": warned, "breached": breached, "sla_stored": stored}


jobs.register("service_sla_check", sla_job, description="Warn on service tickets near their SLA and flag breaches (SVC-08)",
              minute="*/15", ttl=600)
