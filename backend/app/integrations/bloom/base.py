"""Contract for the Bloom API (MKT-01..05) plus webhook signing.

A webhook body is JSON `{event_id, type, timestamp (unix seconds), data}` signed as
`X-Bloom-Signature: sha256=<hex HMAC-SHA256 of the raw body with BLOOM_WEBHOOK_SECRET>`.
Campaign rows: {id, product: bloomengage|bloomconnect, name, channel, status, started_at}.
Stats: {sent, delivered, replies, leads, credits_used}. Credit usage: {used, by_product: {product: credits}}."""

import hashlib
import hmac
from datetime import datetime
from typing import Protocol

from app.core.settings_store import get_setting

DEV_SECRET = "jb-dev-bloom-secret"


def secret() -> str:
    return get_setting("BLOOM_WEBHOOK_SECRET") or DEV_SECRET


def sign(body: bytes, key: str | None = None) -> str:
    return "sha256=" + hmac.new((key or secret()).encode(), body, hashlib.sha256).hexdigest()


def verify_signature(body: bytes, header: str | None, key: str | None = None) -> bool:
    if not header or not header.startswith("sha256="):
        return False
    return hmac.compare_digest(sign(body, key), header.strip())


class BloomClient(Protocol):
    mode: str

    async def list_campaigns(self) -> list[dict]:
        ...

    async def campaign_stats(self, campaign_id: str) -> dict:
        ...

    async def credit_usage(self, since: datetime | None = None) -> dict:
        ...

    def verify_signature(self, body: bytes, header: str | None) -> bool:
        ...
