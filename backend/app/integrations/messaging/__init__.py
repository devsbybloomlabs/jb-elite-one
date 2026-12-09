"""Outbound email and push. Mock adapters write to the `outbox` collection; real ones
(Microsoft Graph mail, Expo push) plug in behind the same functions in later phases."""

from app.core.db import db
from app.core.ids import new_id, now


async def send_email(to: str, subject: str, body: str, meta: dict | None = None) -> str:
    from app.integrations import m365
    if m365.mode() == "graph":
        return await m365.mail().send(to, subject, body, meta=meta)
    from app.integrations import smtp
    if smtp.enabled():
        status, error = "sent", None
        try:
            await smtp.send(to, subject, body)
        except Exception as e:  # a failed send is recorded, never silently dropped
            status, error = "failed", type(e).__name__
        oid = new_id("out")
        await db.outbox.insert_one({"_id": oid, "channel": "email", "to": to, "subject": subject, "body": body,
                                    "meta": meta or {}, "status": status, "error": error, "at": now()})
        return oid
    oid = new_id("out")
    await db.outbox.insert_one({"_id": oid, "channel": "email", "to": to, "subject": subject, "body": body,
                                "meta": meta or {}, "status": "mock_sent", "at": now()})
    return oid


async def send_push(user_id: str, title: str, body: str, meta: dict | None = None) -> str:
    """One outbox row per push (the record), fanned out to the user's registered devices (MOB-04)."""
    from app.integrations import push, webpush
    devices = await db.devices.find({"user_id": user_id}, {"token": 1}).to_list(20)
    subs = await db.web_push_subscriptions.find({"user_id": user_id}).to_list(20)  # P18B: browsers and installed web app
    oid = new_id("out")
    await db.outbox.insert_one({"_id": oid, "channel": "push", "to": user_id, "subject": title, "body": body,
                                "meta": meta or {}, "devices": len(devices), "web_devices": len(subs),
                                "status": "sent" if (push.mode() == "expo" and devices) or (webpush.configured() and subs) else "mock_sent",
                                "at": now()})
    dead = await push.send([{"to": d["token"], "title": title, "body": body, "data": meta or {}} for d in devices])
    if dead:
        await db.devices.delete_many({"token": {"$in": dead}})
    gone = await webpush.send(subs, title, body, meta or {})  # expired subscriptions (404/410) are removed
    if gone:
        await db.web_push_subscriptions.delete_many({"_id": {"$in": gone}})
    return oid
