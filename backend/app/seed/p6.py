"""P6 seed orchestrator: runs when no ticket carries `seed: "p6"`. Tickets and engineer positions first, then
contracts, PM schedules, work orders and after-work reports that refer to them."""

from app.seed import p6_ops, p6_tickets


async def seed_p6(db):
    if await db.tickets.find_one({"seed": "p6"}, {"_id": 1}):
        return
    await p6_tickets.seed(db)   # engineer positions, tickets in every status (incl. false-urgency history)
    await p6_ops.seed(db)       # contracts, PM schedules, work orders, after-work reports
