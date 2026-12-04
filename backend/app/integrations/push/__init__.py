"""Mobile push (MOB-04). PUSH_MODE=mock (default) records each push per device in the `outbox` collection;
PUSH_MODE=expo sends through the Expo push service (https://exp.host/--/api/v2/push/send), which relays to APNs and FCM
with the credentials stored in Bloom's EAS project. `EXPO_ACCESS_TOKEN` is optional (only when the Expo project
enforces push security). Tokens Expo reports as `DeviceNotRegistered` are returned so the caller can drop them."""

import logging
import os

import httpx

PUSH_MODE = os.environ.get("PUSH_MODE", "mock")  # mock | expo
EXPO_URL = "https://exp.host/--/api/v2/push/send"
BATCH = 100  # Expo accepts up to 100 messages per request
log = logging.getLogger(__name__)


async def send(messages: list[dict]) -> list[str]:
    """messages: [{to, title, body, data}]. Returns tokens that are no longer registered."""
    if PUSH_MODE != "expo" or not messages:
        return []
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if os.environ.get("EXPO_ACCESS_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['EXPO_ACCESS_TOKEN']}"
    dead: list[str] = []
    async with httpx.AsyncClient(timeout=15) as client:
        for i in range(0, len(messages), BATCH):
            chunk = messages[i:i + BATCH]
            try:
                r = await client.post(EXPO_URL, json=[{**m, "sound": "default"} for m in chunk], headers=headers)
                r.raise_for_status()
                for m, ticket in zip(chunk, r.json().get("data", [])):
                    if ticket.get("status") == "error" and (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                        dead.append(m["to"])
            except Exception:  # push is best effort; the in-app notification is the record
                log.exception("expo push failed for %d messages", len(chunk))
    return dead
