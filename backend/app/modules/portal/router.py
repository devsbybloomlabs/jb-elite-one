"""/api/portal: customer portal (CSX-01..05). Customer users only (`deps.portal_user`), scoped by customer_code,
sections gated by the `portal_visibility` rule. See docs/plan/p8a-build-brief.md (Agent P)."""

from fastapi import APIRouter

from app.core.db import db

router = APIRouter(prefix="/portal", tags=["portal"])


async def ensure_indexes():
    await db.customers.create_index("portal_domains")
    await db.portal_requests.create_index([("email", 1), ("status", 1)])
    await db.portal_requests.create_index([("customer_code", 1), ("status", 1)])
    await db.portal_invites.create_index("token_hash", unique=True, sparse=True)
    await db.users.create_index([("kind", 1), ("customer_code", 1)])
