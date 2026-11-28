"""Rules engine: every Rulebook-driven value is stored as data, versioned and editable in super admin.

Values the client has not confirmed carry `placeholder: True` (shown as PLACEHOLDER in the UI)
until JB Elite enters its rulebook (client input 3).
"""

from typing import Any, Callable

from app.core import audit
from app.core.db import db
from app.core.ids import now

VALIDATORS: dict[str, Callable[[Any], None]] = {}


def validator(key: str):
    def wrap(fn):
        VALIDATORS[key] = fn
        return fn

    return wrap


async def get(key: str, default: Any = None) -> Any:
    doc = await db.rules.find_one({"_id": key})
    return doc["value"] if doc else default


async def put(key: str, value: Any, user: dict, reason: str | None = None, placeholder: bool | None = None) -> dict:
    if key in VALIDATORS:
        VALIDATORS[key](value)
    before = await db.rules.find_one({"_id": key})
    if not before:
        raise KeyError(key)
    after = {**before, "value": value, "version": before.get("version", 1) + 1, "updated_at": now(),
             "updated_by": user["_id"], "placeholder": before.get("placeholder", False) if placeholder is None else placeholder}
    await db.rules.replace_one({"_id": key}, after)
    await db.rules_history.insert_one({**{k: v for k, v in before.items() if k != "_id"}, "key": key, "replaced_at": now()})
    await audit.log(user, "rule.updated", "rule", key, before=before, after=after, reason=reason)
    return after


async def seed(db_, key: str, value: Any, *, category: str, label: str, description: str, placeholder: bool):
    if await db_.rules.find_one({"_id": key}, {"_id": 1}):
        return
    await db_.rules.insert_one({"_id": key, "value": value, "category": category, "label": label,
                                "description": description, "placeholder": placeholder, "version": 1,
                                "updated_at": now(), "updated_by": "seed"})
