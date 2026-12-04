"""/api/portal: customer portal (CSX-01..05). Customer users only (`deps.portal_user`), scoped by customer_code,
sections gated by the `portal_visibility` rule. Staff manage access under `/portal/admin/...` with the sales
permission. See docs/plan/p8a-build-brief.md (Agent P).

- `access.py`: domains, access requests, invites, sign-in, the customer's own users (CSX-01/02)
- `views.py`: orders and tracking, quotes and RFQs, machines, tickets (CSX-03..05)
"""

from fastapi import APIRouter

from app.core.db import db
from app.modules.portal import access, views

router = APIRouter(prefix="/portal", tags=["portal"])
router.include_router(access.router)
router.include_router(views.router)


async def ensure_indexes():
    await db.customers.create_index("portal_domains")
    await db.portal_requests.create_index([("email", 1), ("status", 1)])
    await db.portal_requests.create_index([("customer_code", 1), ("status", 1)])
    await db.portal_invites.create_index("token_hash", unique=True, sparse=True)
    await db.portal_invites.create_index("user_id")
    await db.users.create_index([("kind", 1), ("customer_code", 1)])
    await db.opportunities.create_index([("customer_code", 1), ("source", 1)])
