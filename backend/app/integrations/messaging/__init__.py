"""Outbound email and push. Mock adapters write to the `outbox` collection; real ones
(Microsoft Graph mail, Expo push) plug in behind the same functions in later phases."""

from app.core.db import db
from app.core.ids import new_id, now


async def send_email(to: str, subject: str, body: str, meta: dict | None = None) -> str:
    from app.integrations.m365 import M365_MODE, mail
    if M365_MODE == "graph":
        return await mail().send(to, subject, body, meta=meta)
    oid = new_id("out")
    await db.outbox.insert_one({"_id": oid, "channel": "email", "to": to, "subject": subject, "body": body,
                                "meta": meta or {}, "status": "mock_sent", "at": now()})
    return oid


async def send_push(user_id: str, title: str, body: str, meta: dict | None = None) -> str:
    """One outbox row per push (the record), fanned out to the user's registered devices (MOB-04)."""
    from app.integrations import push
    devices = await db.devices.find({"user_id": user_id}, {"token": 1}).to_list(20)
    oid = new_id("out")
    await db.outbox.insert_one({"_id": oid, "channel": "push", "to": user_id, "subject": title, "body": body,
                                "meta": meta or {}, "devices": len(devices),
                                "status": "sent" if push.PUSH_MODE == "expo" and devices else "mock_sent", "at": now()})
    dead = await push.send([{"to": d["token"], "title": title, "body": body, "data": meta or {}} for d in devices])
    if dead:
        await db.devices.delete_many({"token": {"$in": dead}})
    return oid
