"""Microsoft Graph adapters (app-only, client-credentials). UNPROVEN until run on the Bloom M365 dev tenant.

Env: GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_CLIENT_SECRET, GRAPH_MAILBOX (shared mailbox UPN the AI reads),
GRAPH_SUPPORT_USER (support account for the 'connected account' Teams reply route).
Permissions (application): Mail.ReadWrite, Mail.Send, Chat.Read.All (or ChatMessage.Read.All) for intake.
Posting into a chat as an app needs either a Teams bot (Bot Framework) or a delegated token for the support
account; which route is used is decided by the feasibility test (TMS-01/TMS-07, docs/feasibility-report.md).
"""

import re
import time
from urllib.parse import quote

import httpx

from app.core.settings_store import get_setting, on_change

GRAPH = "https://graph.microsoft.com/v1.0"
_token: dict = {"value": None, "exp": 0.0}


_UPN = re.compile(r"^[^@/\\?#%\s]+@[^@/\\?#%\s]+$")


def sender_authenticated(headers: list | None) -> bool:
    """P28 (SEC4-4): the mailbox provider's verdict on the From address. True only when an Authentication-Results header
    shows SPF or DKIM passing and DMARC (when present) not failing; a message with no such header counts as unverified."""
    verdicts = [(h.get("value") or "").lower() for h in headers or [] if (h.get("name") or "").lower() == "authentication-results"]
    if not verdicts:
        return False
    text = " ".join(verdicts)
    if "dmarc=fail" in text or "dmarc=softfail" in text:
        return False
    return "spf=pass" in text or "dkim=pass" in text


def user_path(upn: str) -> str:
    """P27 (SEC3-15): an address that goes into a Graph URL path must be a plain email, encoded."""
    if not _UPN.match(upn or ""):
        raise GraphError("That is not a valid mailbox address")
    return quote(upn, safe="@")


class GraphError(Exception):
    pass


@on_change
def _forget_token(changed: set):
    if changed & {"GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"}:
        _token.update(value=None, exp=0.0)  # new credentials: sign in again


async def _access_token() -> str:
    if _token["value"] and _token["exp"] > time.time() + 60:
        return _token["value"]
    tenant = get_setting("GRAPH_TENANT_ID")
    if not tenant:
        raise GraphError("GRAPH_TENANT_ID is not set")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token", data={
            "client_id": get_setting("GRAPH_CLIENT_ID", ""), "client_secret": get_setting("GRAPH_CLIENT_SECRET", ""),
            "scope": "https://graph.microsoft.com/.default", "grant_type": "client_credentials"})
    if r.status_code != 200:
        raise GraphError(f"Graph sign-in failed ({r.status_code})")
    body = r.json()
    _token.update(value=body["access_token"], exp=time.time() + int(body.get("expires_in", 3600)))
    return _token["value"]


async def _call(method: str, path: str, **kw) -> dict:
    token = await _access_token()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.request(method, f"{GRAPH}{path}", headers={"Authorization": f"Bearer {token}"}, **kw)
    if r.status_code >= 400:
        raise GraphError(f"Graph {method} {path} failed ({r.status_code})")
    return r.json() if r.content else {}


class GraphMail:
    name = "graph"

    def __init__(self):
        self.mailbox = get_setting("GRAPH_MAILBOX", "")

    async def list_new(self, limit: int = 50) -> list[dict]:
        data = await _call("GET", f"/users/{self.mailbox}/mailFolders/inbox/messages", params={
            "$filter": "isRead eq false", "$top": str(limit), "$orderby": "receivedDateTime asc",
            "$select": "id,internetMessageId,from,subject,body,receivedDateTime,conversationId,hasAttachments,internetMessageHeaders"})
        out = []
        for m in data.get("value", []):
            sender = (m.get("from") or {}).get("emailAddress") or {}
            out.append({"message_id": m["internetMessageId"] or m["id"], "graph_id": m["id"],
                        "from_email": (sender.get("address") or "").lower(), "from_name": sender.get("name"),
                        "to": self.mailbox, "subject": m.get("subject") or "", "body": (m.get("body") or {}).get("content", ""),
                        "received_at": m.get("receivedDateTime"), "conversation_id": m.get("conversationId"),
                        "auth_ok": sender_authenticated(m.get("internetMessageHeaders")), "attachments": []})
        return out

    async def mark_processed(self, message_id: str, graph_id: str | None = None):
        if graph_id:
            await _call("PATCH", f"/users/{self.mailbox}/messages/{graph_id}", json={"isRead": True})

    async def send(self, to: str, subject: str, body: str, *, reply_to_id: str | None = None,
                   meta: dict | None = None, sender: str | None = None) -> str:
        # `sender` (P26D "send as me"): a person's own address; needs Mail.Send for that mailbox, else the shared one
        await _call("POST", f"/users/{user_path(sender or self.mailbox)}/sendMail", json={"message": {
            "subject": subject, "body": {"contentType": "Text", "content": body},
            "toRecipients": [{"emailAddress": {"address": to}}]}, "saveToSentItems": True})
        return f"graph:{int(time.time())}"


class GraphTeams:
    name = "graph"

    async def get_message(self, chat_id: str, message_id: str) -> dict | None:
        m = await _call("GET", f"/chats/{chat_id}/messages/{message_id}")
        user = ((m.get("from") or {}).get("user") or {})
        return {"message_id": m["id"], "chat_id": chat_id, "sender_id": user.get("id"),
                "sender_name": user.get("displayName"), "sender_email": None,
                "text": (m.get("body") or {}).get("content", ""), "sent_at": m.get("createdDateTime")}

    async def post_reply(self, chat_id: str, text: str, *, as_name: str = "JB Elite Support") -> str:
        # Route A (connected support account) needs a delegated token; Route B (bot) posts via Bot Framework.
        # Chosen after TMS-01; until then this raises so nothing is sent by surprise.
        raise GraphError("Teams reply route not chosen yet (TMS-07, see docs/feasibility-report.md)")

    async def subscribe(self, notification_url: str, client_state: str) -> dict:
        from datetime import datetime, timedelta, timezone
        exp = (datetime.now(timezone.utc) + timedelta(minutes=55)).isoformat()
        return await _call("POST", "/subscriptions", json={
            "changeType": "created", "notificationUrl": notification_url, "resource": "/chats/getAllMessages",
            "expirationDateTime": exp, "clientState": client_state})
