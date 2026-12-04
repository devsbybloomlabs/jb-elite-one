"""P7 stub: machine AI (MAI-01..06, INT-08), owner Agent B. Mounted under /api/service by service/router.py."""

from fastapi import APIRouter

router = APIRouter()


async def fleet_risk(scope: dict) -> list[dict]:
    """CEO-04 seam: `[{serial_no, customer_name, model, risk, reason}]`."""
    return []
