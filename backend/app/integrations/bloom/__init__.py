"""BloomEngage (outbound campaigns, LinkedIn auto-messaging) and BloomConnect (inbound capture, WhatsApp) adapters
(MKT-01..04). Both are Bloom DevLabs' own products that JB Elite embeds; this package is the server side seam.

BLOOM_MODE=mock (default) serves deterministic demo campaigns and reads credit use from Mongo.
BLOOM_MODE=live is the real Bloom API; it raises until the Bloom API key exists (client input, docs/CLIENT-BLOCKERS.md).
Webhook signatures use BLOOM_WEBHOOK_SECRET (dev default below) in both modes."""

from app.core.settings_store import get_setting
from app.integrations.bloom.base import BloomClient, sign, verify_signature


def mode() -> str:
    """mock | live, read at call time so the Integrations page can switch it without a restart."""
    return "live" if get_setting("BLOOM_MODE", "mock") == "live" else "mock"


def __getattr__(name):  # BLOOM_MODE stays readable for older callers
    if name == "BLOOM_MODE":
        return mode()
    raise AttributeError(name)


def client() -> BloomClient:
    if mode() == "live":
        from app.integrations.bloom.live import LiveBloom
        return LiveBloom()
    from app.integrations.bloom.mock import MockBloom
    return MockBloom()


__all__ = ["BloomClient", "client", "mode", "sign", "verify_signature"]
