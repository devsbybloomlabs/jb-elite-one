"""P7 stub (owner per docs/plan/p7-build-brief.md). Replace with the real implementation."""

from fastapi import APIRouter

router = APIRouter()


async def forecast_totals(user: dict, period_start: str, period_end: str, filters: dict | None = None) -> dict:
    """CEO-02 seam (Agent D reads it): PHP minor units for the period."""
    return {"actual_minor": 0, "most_likely_minor": 0, "best_minor": 0, "worst_minor": 0, "target_minor": None}
