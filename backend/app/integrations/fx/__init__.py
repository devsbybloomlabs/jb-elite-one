"""BSP reference-rate sources. `get_source()` picks one from FX_SOURCE."""

from app.core import config
from app.integrations.fx.base import RateSource


def get_source() -> RateSource:
    if config.FX_SOURCE == "bsp":
        from app.integrations.fx.bsp import BspSource

        return BspSource()
    from app.integrations.fx.mock import MockSource

    return MockSource()
