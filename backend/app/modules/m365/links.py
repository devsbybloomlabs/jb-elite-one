"""The link between a JB Elite One person and their Microsoft account (collection `m365_links`, one row per person)
plus their Microsoft options (calendar sync, send as me, Teams brief)."""

from app.core.db import db, register_indexes
from app.core.ids import now


@register_indexes
async def _indexes():
    await db.m365_links.create_index([("tid", 1), ("oid", 1)], unique=True)
    await db.m365_auth_states.create_index("created_at", expireAfterSeconds=600)
    await db.m365_login_codes.create_index("created_at", expireAfterSeconds=120)


def public(link: dict | None) -> dict:
    if not link:
        return {"linked": False, "calendar_sync": False, "send_as_me": False, "teams_brief": False, "teams_chat": False}
    return {"linked": True, "upn": link.get("upn"), "linked_at": link.get("linked_at"),
            "calendar_sync": bool(link.get("calendar_sync")), "send_as_me": bool(link.get("send_as_me")),
            "teams_brief": bool(link.get("teams_brief")), "teams_chat": bool((link.get("bot") or {}).get("conversation_id")),
            "sync_error": link.get("sync_error")}


async def for_user(user_id: str) -> dict | None:
    return await db.m365_links.find_one({"_id": user_id})


async def for_identity(tid: str | None, oid: str) -> dict | None:
    return await db.m365_links.find_one({"tid": tid, "oid": oid})


async def link(user: dict, ident: dict) -> None:
    """Bind this Microsoft identity to the person. A Microsoft account can belong to one person only."""
    other = await for_identity(ident["tid"], ident["oid"])
    if other and other["_id"] != user["_id"]:
        raise ValueError("That Microsoft account is already linked to someone else.")
    await db.m365_links.update_one(
        {"_id": user["_id"]},
        {"$set": {"oid": ident["oid"], "tid": ident["tid"], "upn": ident["email"], "linked_at": now()},
         "$setOnInsert": {"calendar_sync": False, "send_as_me": False, "teams_brief": False}}, upsert=True)


async def unlink(user_id: str) -> bool:
    return (await db.m365_links.delete_one({"_id": user_id})).deleted_count == 1
