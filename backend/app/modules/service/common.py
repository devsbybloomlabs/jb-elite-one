"""Shared P6 service helpers: ticket statuses and transitions, SLA clocks, scoping and engineer lookups.

Service tickets live in the existing `db.tickets` collection (P2 Teams tickets are the same documents) so KPI-06
(`kpi/metrics.ticket_rows`) counts them without changes. Fields KPI reads: `assigned_to{id,name}`, `created_at`,
`first_response_at`, `resolved_at`, `status`, `company_id` (datetimes)."""

from datetime import datetime, timedelta

from fastapi import HTTPException

from app.core.dates import local_today
from app.core.db import db
from app.core.rbac import scope_filter
from app.modules.service.rules import DEFAULT_SLA, PRIORITIES
from app.rules import get

STATUSES = ("open", "triaged", "assigned", "in_progress", "on_hold", "resolved", "closed", "cancelled")
TRANSITIONS = {  # status -> statuses it may move to by hand (assign/report move it too)
    "open": {"triaged", "assigned", "cancelled"},
    "triaged": {"assigned", "cancelled", "on_hold"},
    "assigned": {"in_progress", "on_hold", "cancelled", "triaged"},
    "in_progress": {"on_hold", "resolved", "cancelled"},  # P28 (FLOW4-19): called off mid-job, e.g. a duplicate or a wrong machine
    "on_hold": {"assigned", "in_progress", "cancelled"},
    "resolved": {"closed", "in_progress"},       # back to in_progress = reopen (counts against first-time fix)
    "closed": {"in_progress"},                   # reopen
    "cancelled": set(),
}
OPEN_STATUSES = ("open", "triaged", "assigned", "in_progress", "on_hold")
SOURCES = ("teams", "staff", "portal", "email", "pm", "history")
WO_STATUSES = ("scheduled", "en_route", "on_site", "completed", "cancelled")
WO_OPEN = ("scheduled", "en_route", "on_site")
ENGINEER_ROLES = ("service_engineer",)
MANAGER_ROLES = ("service_manager", "super_admin", "ceo")


def is_manager(user: dict) -> bool:
    return bool(set(user.get("role_ids") or []) & set(MANAGER_ROLES))


def ticket_filter(user: dict) -> dict:
    """Managers see their companies' tickets; engineers see only tickets assigned to them."""
    q = dict(scope_filter(user))
    if not is_manager(user):
        q["assigned_to.id"] = user["_id"]
    return q


async def get_ticket(tid: str, user: dict) -> dict:
    t = await db.tickets.find_one({"_id": tid, **ticket_filter(user)})
    if not t:
        raise HTTPException(404, "Ticket not found")
    return t


def check_priority(p: str) -> str:
    if p not in PRIORITIES:
        raise HTTPException(400, f"priority must be one of {', '.join(PRIORITIES)}")
    return p


async def sla_due(created_at: datetime, priority: str, contract_tier: str | None = None) -> dict:
    """SVC-08: response and resolution deadlines for a ticket."""
    sla = await get("service_sla", DEFAULT_SLA)
    mult = (sla.get("contract_tiers") or {}).get(contract_tier, 1.0) if contract_tier else 1.0
    p = priority if priority in PRIORITIES else "normal"
    return {"response_due_at": created_at + timedelta(hours=sla["response_hours"][p] * mult),
            "resolution_due_at": created_at + timedelta(hours=sla["resolution_hours"][p] * mult),
            "tier": contract_tier, "warned": [], "breached": []}


async def active_contract(customer_code: str, serial_no: str | None = None, on: str | None = None) -> dict | None:
    """The active service contract covering a customer (and the serial, when the contract lists serials)."""
    from app.modules.common import as_date
    day = on or as_date(local_today())
    q = {"customer_code": customer_code, "status": "active", "start": {"$lte": day}, "end": {"$gte": day}}
    async for c in db.service_contracts.find(q).sort("end", -1):
        if not c.get("serials") or not serial_no or serial_no in c["serials"]:
            return c
    return None


async def engineers(company_id: str | None = None) -> list[dict]:
    """Active users with an engineer role (optionally limited to one company)."""
    q = {"role_ids": {"$in": list(ENGINEER_ROLES)}, "active": True}
    if company_id:
        q["company_ids"] = {"$in": [company_id, "*"]}
    return [u async for u in db.users.find(q, {"name": 1, "email": 1, "company_ids": 1, "role_ids": 1})]
