"""Deterministic synthetic BSP-like rates, so demos and tests are stable."""

import hashlib
from datetime import date
from decimal import Decimal

BASE = {"USD": Decimal("58.50"), "SGD": Decimal("43.60"), "THB": Decimal("1.62")}


class MockSource:
    name = "mock"

    async def fetch(self, on: date) -> dict[str, Decimal]:
        if on.weekday() >= 5:  # BSP publishes on banking days only
            return {}
        out = {}
        for cur, base in BASE.items():
            h = int(hashlib.sha256(f"{on.isoformat()}:{cur}".encode()).hexdigest()[:8], 16)
            wiggle = Decimal((h % 2001) - 1000) / Decimal(100000)  # +/-1%
            out[cur] = (base * (1 + wiggle)).quantize(Decimal("0.0001"))
        return out
