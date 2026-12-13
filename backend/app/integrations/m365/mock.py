"""Mock mail and Teams backed by Mongo (`mock_mailbox`, `mock_teams`). Used in dev, tests and demos."""

from app.core.db import db
from app.core.ids import new_id, now


class MockMail:
    name = "mock"

    async def deliver(self, *, from_email: str, from_name: str | None, subject: str, body: str,
                      to: str = "sales@jbelite.demo", message_id: str | None = None) -> dict:
        """Put a message in the mock inbox (the dev 'Simulate inbound' tool and tests use this)."""
        doc = {"_id": message_id or new_id("mail"), "from_email": from_email.strip().lower(), "from_name": from_name,
               "to": to, "subject": subject, "body": body, "received_at": now(), "fetched": False, "attachments": []}
        await db.mock_mailbox.update_one({"_id": doc["_id"]}, {"$setOnInsert": doc}, upsert=True)
        return {**doc, "message_id": doc["_id"]}

    async def list_new(self, limit: int = 50) -> list[dict]:
        out = []
        async for m in db.mock_mailbox.find({"fetched": False}).sort("received_at", 1).limit(limit):
            out.append({**m, "message_id": m["_id"]})
        return out

    async def mark_processed(self, message_id: str):
        await db.mock_mailbox.update_one({"_id": message_id}, {"$set": {"fetched": True}})

    async def send(self, to: str, subject: str, body: str, *, reply_to_id: str | None = None,
                   meta: dict | None = None, sender: str | None = None) -> str:
        oid = new_id("out")
        await db.outbox.insert_one({"_id": oid, "channel": "email", "to": to, "subject": subject, "body": body,
                                    "meta": {**(meta or {}), "reply_to_id": reply_to_id}, "sender": sender, "status": "mock_sent",
                                    "at": now()})
        return oid


class MockTeams:
    name = "mock"

    async def inbound(self, *, chat_id: str, sender_id: str, sender_name: str, sender_email: str | None,
                      text: str, message_id: str | None = None) -> dict:
        """Record a client message as if Teams had it, and return the change notification Graph would send."""
        mid = message_id or new_id("tmsg")
        await db.mock_teams.update_one({"_id": mid}, {"$setOnInsert": {
            "_id": mid, "chat_id": chat_id, "direction": "in", "sender_id": sender_id, "sender_name": sender_name,
            "sender_email": (sender_email or "").lower() or None, "text": text, "sent_at": now()}}, upsert=True)
        return {"resource": f"chats('{chat_id}')/messages('{mid}')", "chat_id": chat_id, "message_id": mid}

    async def get_message(self, chat_id: str, message_id: str) -> dict | None:
        m = await db.mock_teams.find_one({"_id": message_id, "chat_id": chat_id, "direction": "in"})
        if not m:
            return None
        return {"message_id": m["_id"], "chat_id": chat_id, "sender_id": m["sender_id"], "sender_name": m["sender_name"],
                "sender_email": m.get("sender_email"), "text": m["text"], "sent_at": m["sent_at"]}

    async def post_reply(self, chat_id: str, text: str, *, as_name: str = "JB Elite Support") -> str:
        mid = new_id("tmsg")
        await db.mock_teams.insert_one({"_id": mid, "chat_id": chat_id, "direction": "out", "sender_name": as_name,
                                        "text": text, "sent_at": now()})
        return mid

    async def subscribe(self, notification_url: str, client_state: str) -> dict:
        return {"id": "mock-subscription", "resource": "/chats/getAllMessages", "notificationUrl": notification_url,
                "expirationDateTime": None}
