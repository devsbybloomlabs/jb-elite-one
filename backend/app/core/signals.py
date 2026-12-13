"""A tiny in-process seam (P26D): a module announces that something changed and other modules react, without the
announcer importing them. `emit` never raises and never waits on a failing listener, so a slow or broken integration
cannot break the request that announced the change.

    @signals.on("itinerary.changed")
    async def sync(user_id: str, **_): ...
    await signals.emit("itinerary.changed", user_id=uid)
"""

import logging
from typing import Awaitable, Callable

log = logging.getLogger("signals")
_listeners: dict[str, list[Callable[..., Awaitable]]] = {}


def on(name: str):
    def deco(fn):
        _listeners.setdefault(name, []).append(fn)
        return fn
    return deco


async def emit(name: str, **kw) -> None:
    for fn in _listeners.get(name, []):
        try:
            await fn(**kw)
        except Exception:
            log.exception("listener for %s failed", name)
