"""Deterministic synthetic seed data. Runs on startup when collections are empty."""

from app.seed.dashboard import seed_dashboard


async def seed_all(db):
    await seed_dashboard(db)
