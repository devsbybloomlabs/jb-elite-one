"""Deterministic synthetic seed data. Each seeder only runs when its collection is empty."""

from app.seed.dashboard import seed_dashboard
from app.seed.org import seed_users
from app.seed.roles import seed_roles


async def seed_all(db):
    await seed_dashboard(db)
    await seed_roles(db)
    await seed_users(db)
