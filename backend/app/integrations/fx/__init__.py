"""BSP reference-rate sources. `get_source()` picks one from FX_SOURCE."""

from app.core.settings_store import get_setting
from app.integrations.fx.base import RateSource


def get_source() -> RateSource:
    if get_setting("FX_SOURCE", "mock") == "bsp":
        from app.integrations.fx.bsp import BspSource

        return BspSource()
    from app.integrations.fx.mock import MockSource

    return MockSource()
