"""Deterministic synthetic seed data. Each seeder only runs when its collection is empty."""

from app.seed.companies import seed_companies
from app.seed.dashboard import seed_dashboard
from app.seed.fx import seed_fx
from app.seed.org import seed_users
from app.seed.p1 import seed_p1
from app.seed.roles import seed_roles
from app.seed.rules import seed_rules


async def seed_all(db):
    await seed_dashboard(db)
    await seed_companies(db)
    await seed_roles(db)
    await seed_users(db)
    await seed_fx(db)
    await seed_rules(db)
    await seed_p1(db)
