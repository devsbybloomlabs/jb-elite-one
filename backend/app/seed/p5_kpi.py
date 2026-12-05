"""P5 KPI seed (synthetic): last month's commission run per company, approved through the real approval chain (so it
posts Dr 6120 / Cr 2340 and queues each rep's commission for the payroll seed), this month's draft run, and a
history of service tickets handled by the field engineers so KPI-06 has response and resolution times.
Companies without worked/windfall deals in a month get no run."""

import random
from datetime import date, datetime, timedelta, timezone

from app.core import approvals, seq
from app.core.dates import local_today
from app.core.ids import new_id
from app.modules.kpi import commissions

SYSTEM = {"type": "system", "id": "system", "name": "System"}
ENGINEERS = [("usr_fse_ph", "Arnel Torres", "JBE-PH"), ("usr_fse_th", "Kittisak Chai", "JBE-TH")]
SUBJECTS = ["Jam alarm on lane 2", "Contactor wear, test yield dropping", "Handler will not home after power cut",
            "Change kit alignment off by 0.2 mm", "Vision camera losing focus", "Vacuum pick-up failing on QFN",
            "Temperature soak chamber over-shooting", "Preventive maintenance overdue"]


def _month(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


async def _approve(db, run: dict):
    """Submit and approve through the authority matrix, as the people in the chain would."""
    requester = await db.users.find_one({"_id": "usr_salesmgr"}) or await db.users.find_one({"_id": "usr_admin"})
    apr = await approvals.request(doc_type="commission", doc_id=run["_id"],
                                  title=f"Commission run {run['number']} ({run['company_id']}, {run['period']})",
                                  requester=requester, amount_minor=run["total_minor"], currency=run["currency"],
                                  company_id=run["company_id"], link=f"/kpi/commissions/{run['_id']}", department="Sales")
    await db.commission_runs.update_one({"_id": run["_id"]}, {"$set": {"status": "submitted", "approval_id": apr["_id"]}})
    by_role = {"finance_manager": "usr_fin", "ceo": "usr_ceo"}
    for step in apr["steps"]:
        uid = by_role.get(step["role"])
        approver = uid and await db.users.find_one({"_id": uid})
        if not approver:
            return
        await approvals.decide(apr["_id"], approver, True, "Seeded approval (synthetic)")


async def _tickets(db):
    if await db.tickets.find_one({"seed": "p5"}, {"_id": 1}):
        return
    rnd = random.Random(55)
    today = local_today()
    docs = []
    for uid, name, company in ENGINEERS:
        customers = [c async for c in db.customers.find({"company_id": company}, {"code": 1, "name": 1}).limit(6)]
        if not customers:
            continue
        for i in range(36):
            day = today - timedelta(days=rnd.randint(1, 175))
            opened = datetime(day.year, day.month, day.day, rnd.randint(8, 16), rnd.randint(0, 59), tzinfo=timezone.utc)
            resp = opened + timedelta(minutes=rnd.randint(20, 420))
            resolved = resp + timedelta(hours=rnd.randint(2, 70)) if rnd.random() < 0.85 else None
            c = rnd.choice(customers)
            docs.append({"_id": new_id("tkt"), "number": await seq.next_number("TK", company), "customer_code": c["code"],
                         "customer_name": c.get("name"), "company_id": company, "subject": rnd.choice(SUBJECTS),
                         "description": "Service history (synthetic)", "priority": "high" if rnd.random() < 0.2 else "normal",
                         "status": "resolved" if resolved else "in_progress", "source": "history",
                         "assigned_to": {"id": uid, "name": name}, "created_at": opened, "first_response_at": resp,
                         "resolved_at": resolved, "seed": "p5"})
    if docs:
        await db.tickets.insert_many(docs)


async def seed(db):
    await _tickets(db)
    if await db.commission_runs.find_one({"seed": "p5"}, {"_id": 1}):
        return
    today = local_today()
    last = _month(today.replace(day=1) - timedelta(days=1))
    current = _month(today)
    async for co in db.companies.find({}, {"_id": 1}).sort("_id", 1):
        for period, approve in ((last, True), (current, False)):
            if await db.commission_runs.find_one({"company_id": co["_id"], "period": period,
                                                  "status": {"$in": ["draft", "submitted"]}}, {"_id": 1}):
                continue
            run = await commissions.create_run(co["_id"], period, SYSTEM)
            if not run["lines"]:  # nothing commissionable that month
                await commissions.release_deals(run["_id"])
                await db.commission_lines.delete_many({"run_id": run["_id"]})
                await db.commission_runs.delete_one({"_id": run["_id"]})
                continue
            await db.commission_runs.update_one({"_id": run["_id"]}, {"$set": {"seed": "p5"}})
            if approve:
                await _approve(db, run)
