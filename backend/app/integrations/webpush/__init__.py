"""Web push (P18B) for the installed app and browsers. The VAPID key pair is saved in Integrations (Web push card).
With no keys the sender is a mock: the notification is recorded in the `outbox` only. Subscriptions the push service
reports gone (404/410) are returned so the caller can delete them."""

import asyncio
import base64
import json
import logging

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01

from app.core.settings_store import get_setting

log = logging.getLogger(__name__)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def generate_keys() -> dict:
    """A fresh VAPID pair as url-safe base64: the public key is the 65-byte uncompressed point browsers need."""
    v = Vapid01()
    v.generate_keys()
    pub = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    priv = v.private_key.private_numbers().private_value.to_bytes(32, "big")
    return {"public": _b64(pub), "private": _b64(priv)}


def public_key() -> str:
    return get_setting("VAPID_PUBLIC_KEY") or ""


def configured() -> bool:
    return bool(get_setting("VAPID_PUBLIC_KEY") and get_setting("VAPID_PRIVATE_KEY"))


def mode() -> str:
    return "live" if configured() else "mock"


def _send_one(sub: dict, payload: str) -> str | None:
    """None when delivered, "gone" when the subscription expired, "error" otherwise."""
    from pywebpush import WebPushException, webpush
    try:
        webpush(subscription_info={"endpoint": sub["endpoint"], "keys": sub["keys"]}, data=payload,
                vapid_private_key=get_setting("VAPID_PRIVATE_KEY"),
                vapid_claims={"sub": get_setting("VAPID_SUBJECT") or "mailto:admin@jbelite.example"}, ttl=3600)
        return None
    except WebPushException as e:
        code = getattr(e.response, "status_code", None)
        if code in (404, 410):
            return "gone"
        log.warning("web push failed (%s)", code)
        return "error"
    except Exception:
        log.exception("web push failed")
        return "error"


async def send(subs: list[dict], title: str, body: str, data: dict | None = None) -> list[str]:
    """subs: stored subscription rows ({_id, endpoint, keys}). Returns the ids of subscriptions that are gone."""
    if not configured() or not subs:
        return []
    payload = json.dumps({"title": title, "body": body, "data": data or {}})
    results = await asyncio.gather(*[asyncio.to_thread(_send_one, s, payload) for s in subs])
    return [s["_id"] for s, r in zip(subs, results) if r == "gone"]
