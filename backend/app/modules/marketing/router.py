"""/api/marketing: BloomEngage / BloomConnect inside JB Elite (MKT-01..06). RBAC module `marketing`.
See docs/plan/p8a-build-brief.md (Agent M)."""

from fastapi import APIRouter

from app.core.db import db

router = APIRouter(prefix="/marketing", tags=["marketing"])


async def ensure_indexes():
    await db.marketing_leads.create_index("external_id", unique=True)
    await db.marketing_leads.create_index([("status", 1), ("created_at", -1)])
    await db.bloom_events.create_index("event_id", unique=True)
    await db.bloom_events.create_index([("type", 1), ("at", -1)])
