"""P7 stub: courier and freight tracking (INT-07), owner Agent B. Mounted under /api/logistics."""

from fastapi import APIRouter

router = APIRouter(prefix="/logistics", tags=["logistics"])
