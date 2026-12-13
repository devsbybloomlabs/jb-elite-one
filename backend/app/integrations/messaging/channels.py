"""WhatsApp Business, Viber and WeChat (COM-07, INT-02). PLACEHOLDER: mock only.

The official business APIs need accounts in JB Elite's name (client input, docs/CLIENT-BLOCKERS.md). Until then
inbound messages arrive through the mock and enter the same comms inbox as email, so routing, drafting and
escalation are already exercised. Each real channel plugs in behind `send`.
"""

from app.core.db import db
from app.core.ids import new_id, now

CHANNELS = {"whatsapp": "WhatsApp Business", "viber": "Viber", "wechat": "WeChat",
            "bloomconnect": "Bloom Connect"}  # P8a MKT-02: BloomConnect inbound (WhatsApp etc.) lands in the same inbox


async def send(channel: str, to: str, text: str, meta: dict | None = None) -> str:
    if channel not in CHANNELS:
        raise ValueError(f"Unknown channel {channel}")
    oid = new_id("out")
    await db.outbox.insert_one({"_id": oid, "channel": channel, "to": to, "subject": None, "body": text,
                                "meta": meta or {}, "status": "mock_sent", "placeholder": True, "at": now()})
    return oid
