"""/api/intel: sales forecasting (FCT-01..08, SAL-13), cross-sell (FCT-06), customer scorecards (PUR-08), competitor
and market intelligence (CMI-01..07, AI-04, INT-09). RBAC module `intel`. See docs/plan/p7-build-brief.md."""

from fastapi import APIRouter

from app.core.db import db
from app.modules.intel import briefs, competitors, crosssell, forecast, markets, scorecards

router = APIRouter(prefix="/intel", tags=["intel"])
for m in (forecast, crosssell, scorecards, competitors, markets, briefs):
    router.include_router(m.router)


async def ensure_indexes():
    await db.forecast_snapshots.create_index([("period", 1), ("start", 1), ("dimension", 1), ("at", -1)])
    await db.supplier_flags.create_index([("supplier_code", 1), ("kind", 1), ("status", 1)])
    await db.machine_logs.create_index([("serial_no", 1), ("at", -1)])
    await db.machine_uploads.create_index([("serial_no", 1), ("created_at", -1)])
    await db.competitor_equipment.create_index([("customer_code", 1), ("status", 1)])
    await db.competitor_equipment.create_index([("country", 1), ("brand", 1)])
    await db.installed_base_events.create_index([("customer_code", 1), ("at", -1)])
    await db.market_signals.create_index([("country", 1), ("at", -1)])
    await db.digests.create_index("date", unique=True)
    await db.market_signals.create_index([("source", 1), ("external_id", 1)], unique=True)
    await db.competitor_equipment.create_index([("account_key", 1), ("competitor_id", 1), ("status", 1)])
    await db.installed_base_events.create_index([("account_key", 1), ("at", -1)])
    await db.installed_base_events.create_index([("competitor_id", 1), ("at", -1)])
