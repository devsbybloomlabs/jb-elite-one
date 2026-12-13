"""A small in-memory failure limiter for public routes that call out or write on a bad request (P27, SEC3-10).

`blocked(key)` says the caller already failed too often; `fail(key)` counts one failure. Per process and reset on
restart, which is enough to stop an anonymous flood from growing the audit log or the outbound fetches."""

import time
from collections import defaultdict, deque

from app.core import config

_hits: dict[str, deque] = defaultdict(deque)
LIMIT = 30
WINDOW_S = 300


def _exempt(key: str) -> bool:
    # local dev and E2E runs call from loopback hundreds of times (the same rule as the sign-in throttle)
    return bool(config.DEMO_LOGIN) and key.rsplit(":", 1)[-1] in {"127.0.0.1", "::1", "localhost", "testclient", "None"}


def blocked(key: str, limit: int = LIMIT, window: int = WINDOW_S) -> bool:
    q = _hits.get(key)
    if not q:
        return False
    t = time.time()
    while q and t - q[0] > window:
        q.popleft()
    return len(q) >= limit


def fail(key: str) -> None:
    if _exempt(key):
        return
    _hits[key].append(time.time())
    if len(_hits) > 5000:  # forget idle callers
        t = time.time()
        for k in [k for k, q in _hits.items() if not q or t - q[-1] > WINDOW_S]:
            _hits.pop(k, None)


def reset(key: str | None = None) -> None:
    _hits.pop(key, None) if key else _hits.clear()
