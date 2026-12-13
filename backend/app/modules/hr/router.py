"""/api/hr: employee records and org (HR-01), time, leave and overtime (HR-02), payroll (HR-03/04), training and skills
(HR-05), recruitment and onboarding (HR-06), assets and admin requests (HR-07), self-service at /api/hr/me (HR-08) and
the payroll parallel run (INT-06)."""

from fastapi import APIRouter

from app.core.db import db
from app.modules.hr.admin import router as admin_router
from app.modules.hr.employees import router as employees_router
from app.modules.hr.me import router as me_router
from app.modules.hr.parallel import router as parallel_router
from app.modules.hr.payroll import router as payroll_router
from app.modules.hr.talent import router as talent_router
from app.modules.hr.time import router as time_router
from app.modules.hr.statutory_reports import router as statutory_router
from app.modules.hr.privacy import router as privacy_router
from app.modules.hr.manager import router as manager_router

router = APIRouter(prefix="/hr", tags=["hr"])
for r in (me_router, employees_router, time_router, payroll_router, talent_router, admin_router, parallel_router, statutory_router, privacy_router, manager_router):
    router.include_router(r)


async def ensure_indexes():
    await db.attendance.create_index([("employee_id", 1), ("date", 1)], unique=True)
    await db.attendance.create_index([("company_id", 1), ("date", 1)])
    await db.attendance.create_index([("user_id", 1), ("date", 1)])
    await db.leave_requests.create_index([("employee_id", 1), ("start", -1)])
    await db.leave_requests.create_index([("company_id", 1), ("status", 1)])
    await db.overtime_requests.create_index([("employee_id", 1), ("date", -1)])
    await db.employees.create_index([("company_id", 1), ("status", 1)])
    await db.employees.create_index("manager_id")
    await db.employees.create_index("probation_end", sparse=True)  # P21 C: probations and contracts ending
    await db.employees.create_index("contract_end", sparse=True)
    await db.payroll_runs.create_index([("company_id", 1), ("period", -1), ("cycle", 1)])
    await db.payslips.create_index([("run_id", 1)])
    await db.payslips.create_index([("employee_id", 1), ("period", -1)])
    await db.payslips.create_index([("company_id", 1), ("period", 1)])
    await db.payroll_inputs.create_index("run_id")
    await db.payroll_coverage.create_index("run_id")  # _id is company:period:cycle:employee, unique by construction
    from app.modules.hr.payroll import backfill_coverage
    await backfill_coverage()
    await db.employee_skills.create_index([("employee_id", 1), ("skill", 1)], unique=True)
    await db.employee_skills.create_index("skill")
    await db.certifications.create_index([("expires_on", 1), ("alerted_at", 1)])
    await db.candidates.create_index("requisition_id")
    await db.company_assets.create_index("assigned_to.id")
    await db.admin_requests.create_index([("employee_id", 1), ("created_at", -1)])
    await db.legacy_payroll.create_index([("company_id", 1), ("period", 1)])
