"""Money is stored as integer minor units plus an ISO currency code. Never floats."""

from decimal import ROUND_HALF_EVEN, Decimal

CURRENCIES = {"PHP": 2, "USD": 2, "THB": 2, "SGD": 2}
BASE_CURRENCY = "PHP"  # BSP reference rates are quoted in PHP per unit


def check(currency: str) -> str:
    if currency not in CURRENCIES:
        raise ValueError(f"Unsupported currency {currency}")
    return currency


def to_minor(amount: Decimal | str | int, currency: str) -> int:
    q = Decimal(str(amount)) * (10 ** CURRENCIES[check(currency)])
    return int(q.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def from_minor(minor: int, currency: str) -> Decimal:
    return Decimal(minor) / (10 ** CURRENCIES[check(currency)])


def money(minor: int, currency: str) -> dict:
    return {"amount_minor": int(minor), "currency": check(currency)}
