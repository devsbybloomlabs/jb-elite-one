"""'Send as me' (P26D): outgoing customer mail from the person's own Microsoft mailbox when they opted in."""

from app.modules.m365 import links


async def sender_for(user_id: str) -> str | None:
    """The person's own address when they turned "Send customer replies from my own mailbox" on, else None (the shared
    mailbox sends). Mock mail records the sender on the outbox row so demos can show it."""
    link = await links.for_user(user_id)
    return link["upn"] if link and link.get("send_as_me") else None
