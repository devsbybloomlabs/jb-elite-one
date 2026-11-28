"""Live Bangko Sentral ng Pilipinas reference rates.

UNCONFIRMED: the exact BSP endpoint/format must be verified before FX_SOURCE=bsp is used.
Until then this adapter raises, and the job falls back to keeping the last known rate.
"""

from datetime import date
from decimal import Decimal


class BspSource:
    name = "bsp"

    async def fetch(self, on: date) -> dict[str, Decimal]:
        raise NotImplementedError("BSP endpoint not yet confirmed; set FX_SOURCE=mock")
