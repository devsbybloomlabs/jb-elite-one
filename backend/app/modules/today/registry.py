"""P21: the one registry behind every first screen, the lead studio and the period summaries.

A section is a named number ("figure"), a short list of things that need the person ("needs") or a titled card of rows
("list": {items: [{key, title, detail, meta, badge, tone, link}], empty, more_link}), built by a function
that reads the same queries the module pages use. Each section names the module and action it needs, so a person only
ever sees what they could open, and the AI never writes a number: it can only pick section keys.

Sections register themselves with `@section(...)` in `app/modules/today/sections/*`. Role screens (`SCREENS`) list
section keys and shortcuts per role; the first role a person holds that has a screen wins."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Awaitable, Callable

from app.core.rbac import can

Builder = Callable[[dict, date], Awaitable[dict | list | None]]


@dataclass(frozen=True)
class Section:
    key: str
    label: str
    kind: str  # "figure" | "needs" | "list"
    module: str
    action: str = "view"
    build: Builder | None = None
    help: str = ""  # one line for the studio's suggestion chips and the glossary
    keywords: tuple[str, ...] = field(default_factory=tuple)  # the mock studio planner matches these
    more: str = ""  # needs sections: the full list behind "N more"


SECTIONS: dict[str, Section] = {}


def section(key: str, label: str, kind: str, module: str, action: str = "view", help: str = "",
            keywords: tuple[str, ...] = (), more: str = ""):
    if kind not in ("figure", "needs", "list"):
        raise ValueError("kind must be figure, needs or list")

    def wrap(fn: Builder) -> Builder:
        SECTIONS[key] = Section(key, label, kind, module, action, fn, help, keywords, more)
        return fn
    return wrap


async def allowed(user: dict, s: Section) -> bool:
    return await can(user, s.module, s.action)


async def visible(user: dict, kind: str | None = None) -> list[Section]:
    """Every section this person may see (the studio offers only these)."""
    _load()
    return [s for s in SECTIONS.values() if (kind is None or s.kind == kind) and await allowed(user, s)]


async def build(user: dict, keys: list[str], day: date) -> list[dict]:
    """Build the named sections the person may see, in order; unknown or forbidden keys are skipped, and a section
    that fails is left out rather than breaking the screen."""
    import logging
    _load()
    out = []
    for k in keys:
        s = SECTIONS.get(k)
        if not s or not await allowed(user, s):
            continue
        try:
            data = await s.build(user, day)
        except Exception:  # noqa: BLE001 - one broken section must not take the screen down
            logging.getLogger(__name__).exception("today section %s failed", k)
            continue
        if data is None:
            continue
        out.append({"key": s.key, "label": s.label, "kind": s.kind, "module": s.module, **(
            data if isinstance(data, dict) else {"items": data})})
    return out


_loaded = False


def _load():
    """Import the section modules once (they register themselves)."""
    global _loaded
    if _loaded:
        return
    import importlib
    import pkgutil
    from app.modules.today import sections
    for m in pkgutil.iter_modules(sections.__path__):
        importlib.import_module(f"{sections.__name__}.{m.name}")
    _loaded = True


# ---------- role screens ----------
# figures: at most 4; needs: merged and capped at 3 items; lists: cards in order;
# shortcuts: {key, label, link | do, module, action, resolve}
Shortcut = dict


def shortcut(key: str, label: str, module: str | None, action: str = "view", link: str | None = None,
             do: str | None = None, q: str | None = None, resolve: str | None = None) -> Shortcut:
    """resolve names a function in RESOLVERS that returns the link for this person today (None hides the shortcut),
    e.g. "check in to my next visit"."""
    return {"key": key, "label": label, "module": module, "perm": action, "link": link, "do": do, "q": q,
            "resolve": resolve}


RESOLVERS: dict[str, Callable[[dict, date], Awaitable[str | None]]] = {}


def resolver(name: str):
    def wrap(fn):
        RESOLVERS[name] = fn
        return fn
    return wrap


DEFAULT_SCREEN = {
    "title": "Today",
    "figures": ["my_open_tasks", "waiting_on_me"],
    "needs": ["approvals_waiting", "overdue_tasks"],
    "shortcuts": [shortcut("clock", "Clock in", None, do="clock"),  # None: everyone (clock-in is self-service)
                  shortcut("new_task", "New task", "comms", "create", link="/comms/tasks?new=1"),
                  shortcut("search", "Search", None, do="search")],
}

# Filled in by the role phases (A: reps, B: department heads, C: HR) from their own section files with
# `register_screen(...)`, so parallel phases never edit one shared dict. A role with no entry gets DEFAULT_SCREEN.
SCREENS: dict[str, dict] = {}
ROLE_ORDER: list[str] = []  # which role's screen wins when a person holds several (lower priority first)
_PRIORITY: dict[str, int] = {}


def register_screen(roles: tuple[str, ...] | list[str], screen: dict, priority: int = 50):
    """Give these roles a first screen. A person holding several roles gets the screen with the lowest priority
    number (leads before their staff roles: CEO 0, department heads 10, HR 20, staff 50)."""
    for r in roles:
        SCREENS[r] = screen
        _PRIORITY[r] = priority
    ROLE_ORDER[:] = sorted(SCREENS, key=lambda r: (_PRIORITY.get(r, 50), r))


# Pages built from the same sections for anyone who can open their module, whatever their role's own screen is
# (P21 C: People Hub's Overview). `module` is checked on top of each section's own check.
PAGES: dict[str, dict] = {}


def register_page(name: str, page: dict, module: str, action: str = "view"):
    PAGES[name] = {**page, "module": module, "perm": action}


def screen_for(user: dict) -> tuple[str | None, dict]:
    _load()
    roles = user.get("role_ids") or []
    for r in ROLE_ORDER:
        if r in roles and r in SCREENS:
            return r, SCREENS[r]
    for r in roles:
        if r in SCREENS:
            return r, SCREENS[r]
    return None, DEFAULT_SCREEN
