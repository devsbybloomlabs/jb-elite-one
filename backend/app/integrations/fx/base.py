from datetime import date
from decimal import Decimal
from typing import Protocol


class RateSource(Protocol):
    name: str

    async def fetch(self, on: date) -> dict[str, Decimal]:
        """PHP per one unit of each foreign currency for `on`. Empty dict if not published (weekend/holiday)."""
