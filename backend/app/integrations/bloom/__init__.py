"""BloomEngage (outbound campaigns, LinkedIn auto-messaging) and BloomConnect (inbound capture, WhatsApp) adapters
(MKT-01..04). Both are Bloom DevLabs' own products that JB Elite embeds; this package is the server side seam.

BLOOM_MODE=mock (default) serves deterministic demo campaigns and reads credit use from Mongo.
BLOOM_MODE=live is the real Bloom API; it raises until the Bloom API key exists (client input, docs/CLIENT-BLOCKERS.md).
Webhook signatures use BLOOM_WEBHOOK_SECRET (dev default below) in both modes."""

import os

from app.integrations.bloom.base import BloomClient, sign, verify_signature

BLOOM_MODE = os.environ.get("BLOOM_MODE", "mock")  # mock | live


def client() -> BloomClient:
    if BLOOM_MODE == "live":
        from app.integrations.bloom.live import LiveBloom
        return LiveBloom()
    from app.integrations.bloom.mock import MockBloom
    return MockBloom()


__all__ = ["BLOOM_MODE", "BloomClient", "client", "sign", "verify_signature"]
