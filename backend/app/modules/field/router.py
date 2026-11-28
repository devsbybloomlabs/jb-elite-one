"""/api/field: field sales (P3) - visits, matching, territories, map and targets."""

from fastapi import APIRouter

from app.modules.field.insights import router as insights_router
from app.modules.field.matching import router as matching_router
from app.modules.field.visits import router as visits_router

router = APIRouter()
for r in (visits_router, matching_router, insights_router):
    router.include_router(r)
