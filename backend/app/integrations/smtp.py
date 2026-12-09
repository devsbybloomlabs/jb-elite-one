"""Outbound email over SMTP (P16B), for sites that send from their own mail server or a provider such as Resend,
Postmark, SendGrid or Amazon SES instead of Microsoft 365. Used only when Microsoft 365 is not in live mode and
EMAIL_MODE=smtp. Settings: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY (starttls | ssl | none)."""

import asyncio
import smtplib
import ssl
from email.message import EmailMessage

from app.core.settings_store import get_setting


def enabled() -> bool:
    return get_setting("EMAIL_MODE", "mock") == "smtp" and bool(get_setting("SMTP_HOST"))


def _port() -> int:
    try:
        return int(get_setting("SMTP_PORT", "587"))
    except ValueError:
        return 587


def _connect() -> smtplib.SMTP:
    host, port = get_setting("SMTP_HOST", ""), _port()
    security = get_setting("SMTP_SECURITY", "starttls")
    ctx = ssl.create_default_context()
    if security == "ssl":
        server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=20, context=ctx)
    else:
        server = smtplib.SMTP(host, port, timeout=20)
        server.ehlo()
        if security == "starttls":
            server.starttls(context=ctx)
            server.ehlo()
    user = get_setting("SMTP_USER")
    if user:
        server.login(user, get_setting("SMTP_PASSWORD", ""))
    return server


def _probe() -> str:
    server = _connect()
    try:
        server.noop()
    finally:
        server.quit()
    return f"{get_setting('SMTP_HOST')}:{_port()}"


def _send(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = get_setting("SMTP_FROM") or get_setting("SMTP_USER") or "no-reply@localhost"
    msg["To"], msg["Subject"] = to, subject
    msg.set_content(body)
    server = _connect()
    try:
        server.send_message(msg)
    finally:
        server.quit()


async def probe() -> str:
    """Connect and sign in without sending anything. Raises on failure."""
    return await asyncio.to_thread(_probe)


async def send(to: str, subject: str, body: str) -> None:
    await asyncio.to_thread(_send, to, subject, body)
