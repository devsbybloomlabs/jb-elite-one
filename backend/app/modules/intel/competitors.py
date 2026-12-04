"""P7 stub (owner per docs/plan/p7-build-brief.md). Replace with the real implementation."""

from fastapi import APIRouter

router = APIRouter()


async def opportunity_summary(scope: dict) -> dict:
    """CEO-04 seam (Agent D reads it): competitor accounts and units to target."""
    return {"accounts": 0, "units": 0, "top": []}
