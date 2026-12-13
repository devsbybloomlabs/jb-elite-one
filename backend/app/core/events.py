"""Live updates (P18A): an in-process publish and subscribe hub behind the server-sent events stream.

Writers call `publish(...)`, which never raises and never waits: it drops the event into the queue of every open stream
whose person is in the audience. Each stream filters per person, so nobody hears about a post they cannot see.

Scope: this works in a single uvicorn process (what Emergent runs). With more than one worker, a publish in one process
would never reach a stream held by another; that needs Redis (or Mongo change streams) as the shared bus. Replace
`publish` and `Hub.attach` then; callers and the stream endpoint stay as they are.
"""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Awaitable, Callable

log = logging.getLogger(__name__)

QUEUE_MAX = 200
HEARTBEAT_S = 20
MAX_AGE_S = 15 * 60  # the stream ends after this and the browser reconnects, which signs the token in again

Check = Callable[[dict], Awaitable[bool]]


def company_check(company_ids: list[str] | None) -> Check:
    """P28 (SEC4-9): an audience test for events about a person: only people who share a company with them (or can see
    every company) hear it."""
    mine = set(company_ids or [])

    async def check(viewer: dict) -> bool:
        theirs = set(viewer.get("company_ids") or [])
        return "*" in theirs or "*" in mine or bool(theirs & mine)

    return check


@dataclass
class Event:
    type: str
    data: dict
    users: set[str] | None = None   # these people (always)
    roles: set[str] | None = None   # anyone holding one of these roles (super_admin always counts)
    check: Check | None = None      # a per-person test, e.g. "may this person see this post?"
    everyone: bool = False


@dataclass(eq=False)
class Sub:
    user: dict
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(QUEUE_MAX))


class Hub:
    def __init__(self):
        self.subs: set[Sub] = set()

    def attach(self, user: dict) -> Sub:
        s = Sub(user)
        self.subs.add(s)
        return s

    def detach(self, sub: Sub):
        self.subs.discard(sub)

    def publish(self, ev: Event):
        for s in list(self.subs):
            try:
                s.queue.put_nowait(ev)
            except asyncio.QueueFull:  # a stalled client: skip it; it refreshes everything when it reconnects
                log.warning("live queue full for %s", s.user.get("_id"))


hub = Hub()


def publish(type: str, data: dict | None = None, *, users=None, roles=None, check: Check | None = None, everyone: bool = False):
    """Send an event. `data` is small (ids and labels); the client fetches the rest through the normal, access-checked API."""
    try:
        if not (users or roles or check or everyone):
            return
        hub.publish(Event(type, data or {}, set(users) if users else None, set(roles) if roles else None, check, everyone))
    except Exception:  # live updates are a courtesy; they must never break the write that caused them
        log.exception("live publish failed: %s", type)


async def wants(ev: Event, user: dict) -> bool:
    if ev.everyone:
        return True
    if ev.users and user["_id"] in ev.users:
        return True
    mine = set(user.get("role_ids") or [])
    if ev.roles and (mine & ev.roles or "super_admin" in mine):
        return True
    if ev.check:
        try:
            return bool(await ev.check(user))
        except Exception:
            return False
    return False


def frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def stream(sub: Sub, is_disconnected: Callable[[], Awaitable[bool]]):
    """The SSE body: a hello, then matching events, with a comment heartbeat so proxies keep the connection open."""
    loop = asyncio.get_running_loop()
    started = loop.time()
    try:
        yield "retry: 3000\n\n" + frame("hello", {"user": sub.user["_id"]})
        while loop.time() - started < MAX_AGE_S:
            try:
                ev = await asyncio.wait_for(sub.queue.get(), timeout=HEARTBEAT_S)
            except asyncio.TimeoutError:
                if await is_disconnected():
                    return
                yield ": ping\n\n"
                continue
            if await wants(ev, sub.user):
                yield frame(ev.type, ev.data)
    finally:
        hub.detach(sub)
