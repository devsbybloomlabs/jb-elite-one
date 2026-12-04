"""/api/service: tickets (SVC-01), AI troubleshooting (SVC-02, AI-03), engineer dispatch (SVC-03), engineer map and
availability (SVC-04), work orders (SVC-05), after-work reports (SVC-06), repair KPIs (SVC-07), SLA monitoring
(SVC-08), preventive maintenance and PM parts quotations (SVC-09/11) and service contracts (SVC-10).

Managers (service LEAD) see every ticket of their companies; engineers (service WORK) see only their own jobs."""

from fastapi import APIRouter

from app.core.db import db
from app.modules.service import (ai, contracts, dispatch, engineers, machine_ai, metrics, pm, reports, sla,  # noqa: F401
                                 tickets, workorders)

router = APIRouter(prefix="/service", tags=["service"])
for m in (metrics, engineers, dispatch, ai, tickets, workorders, reports, pm, contracts, sla, machine_ai):
    router.include_router(m.router)


async def ensure_indexes():
    await db.tickets.create_index([("company_id", 1), ("status", 1), ("created_at", -1)])
    await db.tickets.create_index([("assigned_to.id", 1), ("status", 1)])
    await db.tickets.create_index([("serial_no", 1), ("created_at", -1)])
    await db.tickets.create_index([("customer_code", 1), ("created_at", -1)])
    await db.tickets.create_index("sla.resolution_due_at")
    await db.work_orders.create_index([("engineer.id", 1), ("status", 1), ("scheduled_start", 1)])
    await db.work_orders.create_index([("ticket_id", 1)])
    await db.work_orders.create_index([("company_id", 1), ("status", 1), ("scheduled_start", 1)])
    await db.service_reports.create_index([("digest_date", -1)])
    await db.service_reports.create_index("work_order_id", unique=True)
    await db.service_contracts.create_index([("customer_code", 1), ("status", 1), ("end", 1)])
    await db.pm_schedules.create_index([("serial_no", 1)], unique=True)
    await db.pm_schedules.create_index([("next_due", 1)])
    await db.engineer_positions.create_index([("at", -1)])
    await db.engineer_positions.create_index([("user_id", 1), ("at", -1)])
    await db.work_orders.create_index("pm_schedule_id")
    await db.pm_schedules.create_index("quote.id")
    await db.service_reports.create_index("ticket_id")
    await db.service_reports.create_index([("engineer.id", 1), ("digest_date", -1)])
    await db.service_contracts.create_index("renewed_from")
    await machine_ai.ensure_indexes()
