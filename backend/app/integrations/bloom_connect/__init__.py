"""Bloom Connect (BloomCONNECT) REST adapter, P26B. Bloom DevLabs' own AI messaging CRM; JB Elite embeds it (P26A) and
talks to it through this package: contacts, messages, notes, deals, tasks, appointments, analytics and webhooks.

BLOOM_CONNECT_MODE=mock (default) serves realistic in-memory data and never touches the network.
BLOOM_CONNECT_MODE=live calls `BLOOM_CONNECT_BASE_URL` (default https://api.connect.bybloomlabs.com/v1) with the
`BLOOM_CONNECT_API_KEY` in the X-API-Key header. Read settings through `get_setting`, never `os.environ`.

Webhooks are signed per subscription (docs: integrations/webhooks.md "Signed Payloads"): `X-Webhook-Signature: v1=<hex>`
is HMAC-SHA256 of `<X-Webhook-Timestamp>.<raw body>` keyed with the subscription's signing secret (`whsec_...`)."""

import hashlib
import hmac
import time

from app.core.settings_store import get_setting
from app.integrations.bloom_connect.base import ConnectClient, ConnectError

MAX_AGE_S = 300


def mode() -> str:
    return "live" if get_setting("BLOOM_CONNECT_MODE", "mock") == "live" else "mock"


def client() -> ConnectClient:
    if mode() == "live":
        from app.integrations.bloom_connect.live import LiveConnect
        return LiveConnect()
    from app.integrations.bloom_connect.mock import MockConnect
    return MockConnect()


def sign(body: bytes, timestamp: str | int, secret: str) -> str:
    return "v1=" + hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def verify_signature(body: bytes, signature: str | None, timestamp: str | None, secret: str | None,
                     now_s: float | None = None) -> str | None:
    """None when the delivery is genuine, else the reason ("secret", "signature", "timestamp")."""
    if not secret:
        return "secret"
    if not signature or not timestamp:
        return "signature"
    try:
        ts = int(timestamp)
    except ValueError:
        return "timestamp"
    if abs((now_s if now_s is not None else time.time()) - ts) > MAX_AGE_S:
        return "timestamp"
    if not hmac.compare_digest(sign(body, ts, secret).removeprefix("v1="), signature.strip().removeprefix("v1=")):
        return "signature"
    return None


__all__ = ["ConnectClient", "ConnectError", "client", "mode", "sign", "verify_signature"]
