"""Integration settings saved in the app (P16B).

Admins paste keys in Control Room > Integrations. A value saved there is stored in the `integration_settings`
collection (secret fields encrypted with the field-encryption key) and wins over the server environment variable of the
same name. Every adapter reads through `get_setting(name)`, which is synchronous and cheap: it reads an in-memory
snapshot that is replaced on every save and refreshed from MongoDB every few seconds, so a saved key takes effect within
seconds, on every worker, without a restart.

Only names registered with `define()` can be saved. Secrets are returned to the browser masked (first 4 and last 4
characters) and never in full. Core only: this module imports nothing from `app/modules`.
"""

import asyncio
import logging
import os
from typing import Callable

from app.core import security
from app.core.db import db
from app.core.ids import now

log = logging.getLogger("settings_store")

COLLECTION = "integration_settings"
REFRESH_SECONDS = 5
MAX_LEN = 4000

FIELDS: dict[str, dict] = {}  # name -> {secret, kind}
_values: dict[str, str] = {}  # name -> plain value saved in the app
_hooks: list[Callable[[set], None]] = []
_task: asyncio.Task | None = None


def define(name: str, *, secret: bool = False, kind: str = "text") -> None:
    """Allow `name` to be saved from the app. kind: text | url | choice | number."""
    FIELDS[name] = {"secret": secret, "kind": kind}


def is_secret(name: str) -> bool:
    return bool(FIELDS.get(name, {}).get("secret"))


def get_setting(name: str, default: str | None = None) -> str | None:
    """The value saved in the app, else the server environment variable, else `default`."""
    v = _values.get(name)
    if v:
        return v
    return os.environ.get(name) or default


def has_setting(name: str) -> bool:
    return bool(get_setting(name))


def source_of(name: str) -> str | None:
    """"saved" (in the app), "env" (server environment) or None."""
    if _values.get(name):
        return "saved"
    return "env" if os.environ.get(name) else None


def mask(value: str) -> str:
    """First 4 and last 4 characters around bullets. Short values show less, never the whole thing."""
    n = len(value)
    if n >= 12:
        return f"{value[:4]}•••••{value[-4:]}"
    if n >= 6:
        return f"•••••{value[-2:]}"
    return "•••••"


def describe(name: str) -> dict:
    """What the browser may see: where the value comes from and, for non-secrets, the value itself."""
    v = get_setting(name)
    secret = is_secret(name)
    return {"name": name, "secret": secret, "set": bool(v), "source": source_of(name),
            "masked": mask(v) if (v and secret) else None, "value": None if secret else (v or "")}


def on_change(fn: Callable[[set], None]):
    """Register fn(changed_names) to run, synchronously, after a snapshot changes (reset cached clients here)."""
    _hooks.append(fn)
    return fn


def _fire(changed: set[str]):
    for fn in _hooks:
        try:
            fn(changed)
        except Exception:
            log.exception("settings hook failed")


def _replace(new: dict[str, str]):
    global _values
    changed = {k for k in set(_values) | set(new) if _values.get(k) != new.get(k)}
    _values = new
    if changed:
        _fire(changed)


async def load() -> None:
    """Replace the snapshot with what MongoDB holds. A row that cannot be decrypted is skipped, not fatal."""
    new: dict[str, str] = {}
    async for row in db[COLLECTION].find({}):
        raw = row.get("value") or ""
        try:
            new[row["_id"]] = security.decrypt(raw) if row.get("secret") else raw
        except Exception:
            log.warning("saved setting %s cannot be decrypted (was FIELD_ENCRYPTION_KEY changed?)", row["_id"])
    _replace(new)


async def check_url(value: str) -> None:
    """P27 (SEC3-9): an address the server will call (or send a key to) must be https on a public host. Demo servers
    (DEMO_LOGIN, not hosted) may use local addresses. Raises ValueError."""
    from app.core import netguard
    from app.core.startup_checks import mock_allowed
    if mock_allowed():
        return
    if not value.lower().startswith("https://") or not await netguard.public_url(value):
        raise ValueError("Use a public https address (not this server or a private network)")


async def save(name: str, value: str, user: dict | None = None) -> None:
    if name not in FIELDS:
        raise KeyError(name)
    value = value.strip()
    if not value:
        return await clear(name, user)
    if len(value) > MAX_LEN:
        raise ValueError("That value is too long")
    secret = FIELDS[name]["secret"]
    if FIELDS[name]["kind"] == "url":
        await check_url(value)
    await db[COLLECTION].update_one(
        {"_id": name},
        {"$set": {"value": security.encrypt(value) if secret else value, "secret": secret, "updated_at": now(),
                  "updated_by": (user or {}).get("email") or (user or {}).get("_id")}},
        upsert=True)
    _replace({**_values, name: value})


async def clear(name: str, user: dict | None = None) -> None:
    if name not in FIELDS:
        raise KeyError(name)
    await db[COLLECTION].delete_one({"_id": name})
    _replace({k: v for k, v in _values.items() if k != name})


async def _loop():
    while True:
        await asyncio.sleep(REFRESH_SECONDS)
        try:
            await load()
        except Exception:
            log.exception("settings refresh failed")


async def start() -> None:
    global _task
    try:
        await load()
    except Exception:
        log.exception("could not load saved settings; using the server environment")
    _task = asyncio.create_task(_loop())


async def stop() -> None:
    global _task
    if _task:
        _task.cancel()
        _task = None
