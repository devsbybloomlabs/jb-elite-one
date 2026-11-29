"""Bank API adapters (INT-05). Statement import is the default path; an adapter is used only where the bank
offers an API. `mock` returns deterministic lines for the demo until a real bank is connected."""


def get_bank(name: str):
    if name == "mock":
        from app.integrations.banks.mock import MockBank
        return MockBank()
    raise NotImplementedError(f"No bank adapter for {name!r} yet (needs the bank's API documentation)")
