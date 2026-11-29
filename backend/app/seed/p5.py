"""P5 seed orchestrator: runs when `employees` has no seeded rows. Order matters: people and time records first,
then expense claims/advances and commissions (which queue payroll inputs), then payroll history that consumes them."""

from app.seed import p5_expenses, p5_hr, p5_kpi


async def seed_p5(db):
    if await db.employees.find_one({"seed": "p5"}, {"_id": 1}):
        return
    await p5_hr.seed_people(db)       # employees, org, attendance, leave, overtime, skills, recruitment, assets
    await p5_expenses.seed(db)        # claims in every state, advances (open + overdue), petty cash fund
    await p5_kpi.seed(db)             # commission runs from P3 worked/windfall deals, KPI targets
    await p5_hr.seed_payroll(db)      # last month's payroll run (approved, posted, paid) using queued inputs
