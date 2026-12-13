"""Notifications (PLT-06): in-app, email and push, sorted into admin, urgent and standard tiers."""

from app.core import events
from app.core.db import db
from app.core.ids import new_id, now
from app.integrations.messaging import send_email, send_push

TIERS = ("admin", "urgent", "standard")
# Default channels per tier; overridable by the `notification_channels` rule.
DEFAULT_CHANNELS = {
    "admin": ["in_app", "email"],
    "urgent": ["in_app", "email", "push"],
    "standard": ["in_app"],
}


async def _channels(tier: str) -> list[str]:
    rule = await db.rules.find_one({"_id": "notification_channels"})
    if rule and isinstance(rule.get("value"), dict) and tier in rule["value"]:
        return rule["value"][tier]
    return DEFAULT_CHANNELS[tier]


async def _push_entities() -> list[str]:
    rule = await db.rules.find_one({"_id": "mobile_push"}, {"value": 1})
    return list(((rule or {}).get("value") or {}).get("entities") or [])


async def resolve(user_ids: list[str] | None = None, roles: list[str] | None = None,
                  company_id: str | None = None) -> list[dict]:
    """P28 (FLOW4-3): people named by id always count; people reached through a role count only when they cover
    `company_id` (their company_ids hold it or "*"), so one business's documents do not ping another's heads."""
    q: dict = {"active": True}
    ors = []
    if user_ids:
        ors.append({"_id": {"$in": user_ids}})
    if roles:
        r = {"role_ids": {"$in": roles}}
        if company_id:
            r["company_ids"] = {"$in": [company_id, "*"]}
        ors.append(r)
    if not ors:
        return []
    q["$or"] = ors
    return await db.users.find(q, {"_id": 1, "email": 1, "name": 1, "prefs.notify": 1}).to_list(1000)


async def notify(
    *,
    title: str,
    body: str = "",
    tier: str = "standard",
    user_ids: list[str] | None = None,
    roles: list[str] | None = None,
    link: str | None = None,
    entity: str | None = None,
    entity_id: str | None = None,
    channels: list[str] | None = None,
    company_id: str | None = None,
) -> int:
    if tier not in TIERS:
        raise ValueError(f"tier must be one of {TIERS}")
    recipients = await resolve(user_ids, roles, company_id)
    chans = list(channels or await _channels(tier))
    if "push" not in chans and entity and entity in await _push_entities():  # MOB-04: these always reach the phone
        chans.append("push")
    for r in recipients:
        mine = [c for c in chans if ((((r.get("prefs") or {}).get("notify") or {}).get(tier) or {}).get(c, True))]  # P15: their own choices
        await db.notifications.insert_one({
            "_id": new_id("ntf"), "user_id": r["_id"], "tier": tier, "title": title, "body": body, "link": link,
            "entity": entity, "entity_id": entity_id, "channels": mine, "read": False, "created_at": now(),
        })
        events.publish("notification", {"tier": tier, "entity": entity}, users=[r["_id"]])
        if "email" in mine and r.get("email"):
            await send_email(r["email"], f"[{tier.upper()}] {title}" if tier != "standard" else title, body,
                             {"link": link})
        if "push" in mine:
            await send_push(r["_id"], title, body, {"link": link})
    return len(recipients)
