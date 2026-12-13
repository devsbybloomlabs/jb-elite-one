"""Live Bloom Connect client (BLOOM_CONNECT_MODE=live). Plain httpx against the v1 API; never called in mock mode.

Handles the envelope quirks the docs call out: some failures answer HTTP 200 with `success: false` and the real status
in `error_code` (a duplicate contact is 409 with the existing `contactId`), and 429 carries `Retry-After`."""

import asyncio

import httpx

from app.core.settings_store import get_setting
from app.integrations.bloom_connect.base import ConnectError

DEFAULT_BASE = "https://api.connect.bybloomlabs.com/v1"


def _name(c: dict) -> str:
    return " ".join(p for p in (c.get("first_name") or c.get("firstName"), c.get("last_name") or c.get("lastName")) if p).strip()


def norm_contact(c: dict) -> dict:
    c = c.get("contact") if isinstance(c.get("contact"), dict) else c
    return {"id": c.get("id") or c.get("contactId"), "first_name": c.get("first_name") or c.get("firstName") or "",
            "last_name": c.get("last_name") or c.get("lastName") or "", "name": _name(c),
            "phone_number": c.get("phone_number") or c.get("phoneNumber") or c.get("phone"), "email": c.get("email"),
            "channel": c.get("channel"), "tags": c.get("tags") or [],
            "is_bot_active": c.get("is_bot_active", c.get("isBotActive")),
            "human_alerted": bool(c.get("human_alerted") or c.get("humanAlerted")),
            "last_message_at": c.get("last_message_at") or c.get("lastMessageAt")}


def norm_message(m: dict, contact_id: str | None = None) -> dict:
    return {"id": m.get("id") or m.get("messageId"), "contact_id": m.get("contact_id") or contact_id,
            "body": m.get("body") or m.get("text") or "", "direction": "inbound" if m.get("direction") == "inbound" else "outbound",
            "type": m.get("type") or "message", "source": m.get("source"), "channel": m.get("channel"),
            "status": m.get("status"), "author": m.get("author"),
            "created_at": m.get("created_at") or m.get("createdAt") or m.get("timestamp")}


class LiveConnect:
    mode = "live"

    def __init__(self):
        self.key = get_setting("BLOOM_CONNECT_API_KEY")
        self.base = (get_setting("BLOOM_CONNECT_BASE_URL") or DEFAULT_BASE).rstrip("/")

    async def _check_base(self) -> None:
        """P27 (SEC3-9): the API key goes only to a public https address (the default or the saved one)."""
        from app.core import netguard
        if not self.base.lower().startswith("https://") or not await netguard.public_url(self.base):
            raise ConnectError("The Bloom Connect API address must be a public https address", 0)

    async def _call(self, method: str, path: str, *, params: dict | None = None, json: dict | None = None,
                    ok_404: bool = False) -> dict:
        if not self.key:
            raise ConnectError("Bloom Connect API key is not saved yet (Control Room, Integrations)", 0)
        await self._check_base()
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=15) as http:
                    r = await http.request(method, f"{self.base}{path}", params=params, json=json,
                                           headers={"X-API-Key": self.key, "Accept": "application/json"})
            except httpx.HTTPError as e:
                raise ConnectError(f"Could not reach Bloom Connect: {e.__class__.__name__}", 0)
            if r.status_code == 429 and attempt == 0:
                await asyncio.sleep(min(float(r.headers.get("Retry-After") or 1), 5))
                continue
            break
        try:
            data = r.json()
        except ValueError:
            data = {}
        status = int(data.get("error_code") or r.status_code) if isinstance(data, dict) and data.get("success") is False else r.status_code
        if ok_404 and status == 404:
            return {}
        if status >= 400 or (isinstance(data, dict) and data.get("success") is False):
            raise ConnectError((data.get("error") if isinstance(data, dict) else None) or f"Bloom Connect answered {status}", status)
        return data if isinstance(data, dict) else {"data": data}

    async def ping(self) -> dict:
        d = await self._call("GET", "/users/me/credits")
        return {"ok": True, "balance": d.get("balance")}

    # contacts
    async def list_contacts(self, *, limit=50, cursor=None, q=None) -> dict:
        d = await self._call("GET", "/contacts", params={"limit": limit, **({"cursor": cursor} if cursor else {}),
                                                         **({"search": q} if q else {})})
        rows = d.get("contacts") or d.get("data") or []
        return {"items": [norm_contact(c) for c in rows], "next_cursor": d.get("next_cursor")}

    async def find_contact(self, *, phone=None, email=None) -> dict | None:
        if not (phone or email):
            return None
        d = await self._call("GET", "/contacts", params={"phoneNumber": phone} if phone else {"email": email}, ok_404=True)
        c = d.get("contact") or (d.get("data") or {}).get("contact") if d else None
        return norm_contact(c) if c else None

    async def get_contact(self, contact_id: str) -> dict | None:
        d = await self._call("GET", f"/contacts/{contact_id}", ok_404=True)
        return norm_contact(d) if d else None

    async def create_contact(self, *, phone, first_name, last_name="", email=None, custom=None) -> dict:
        body = {"firstName": first_name, "lastName": last_name, **({"phoneNumber": phone} if phone else {}),
                **({"email": email} if email else {}), **(custom or {})}
        if not phone and email:
            body["channel"] = "email"
        try:
            d = await self._call("POST", "/contacts", json=body)
        except ConnectError as e:
            if e.status == 409:
                found = await self.find_contact(phone=phone, email=None if phone else email)
                if found:
                    return {"contact_id": found["id"], "duplicate": True}
            raise
        data = d.get("data") or d
        return {"contact_id": data.get("contactId") or d.get("contactId"), "duplicate": False}

    async def update_contact(self, contact_id, fields) -> dict:
        return await self._call("PUT", f"/contacts/{contact_id}", json=fields)

    # messages
    async def send_message(self, contact_id, body, *, human_reply=True) -> dict:
        d = await self._call("POST", f"/contacts/{contact_id}/send-message", json={"body": body, "human_reply": human_reply})
        return {"message_id": d.get("messageId") or d.get("message_id"), "channel": d.get("channel")}

    async def list_messages(self, contact_id, *, limit=50) -> list[dict]:
        d = await self._call("GET", f"/contacts/{contact_id}/messages", params={"limit": limit})
        rows = d.get("messages") or d.get("data") or []
        out = [norm_message(m, contact_id) for m in rows]
        return sorted(out, key=lambda m: str(m["created_at"] or ""))  # oldest first

    async def recent_sessions(self, *, hours=24) -> list[dict]:
        d = await self._call("GET", "/chat-sessions/recent", params={"hours": hours})
        return d.get("sessions") or d.get("data") or []

    async def add_note(self, contact_id, body, *, author=None, external_id=None) -> dict:
        d = await self._call("POST", "/contacts/notes", json={"contact_id": contact_id, "body": body,
                                                              **({"author": author} if author else {}),
                                                              **({"external_id": external_id} if external_id else {})})
        return {"id": d.get("id") or d.get("note_id") or d.get("messageId"), "duplicate": bool(d.get("duplicate"))}

    # deals
    async def list_pipelines(self) -> list[dict]:
        d = await self._call("GET", "/pipelines")
        return d.get("pipelines") or d.get("data") or []

    async def list_deals(self, *, contact_id=None, limit=100) -> list[dict]:
        d = await self._call("GET", "/deals", params={"limit": limit, **({"contact_id": contact_id} if contact_id else {})})
        return [{"id": x.get("id") or x.get("deal_id"), **{k: v for k, v in x.items() if k not in ("id", "deal_id")}}
                for x in (d.get("deals") or d.get("data") or [])]

    async def create_deal(self, *, title, stage, value=0, contact_id=None) -> dict:
        d = await self._call("POST", "/deals", json={"title": title, "stage": stage, "value": value,
                                                     **({"contact_id": contact_id} if contact_id else {})})
        return {"deal_id": d.get("deal_id")}

    async def update_deal(self, deal_id, fields) -> dict:
        return await self._call("PUT", f"/deals/{deal_id}", json=fields)

    async def move_deal(self, deal_id, stage, position=0) -> dict:
        return await self._call("POST", f"/deals/{deal_id}/move", json={"new_stage_id": stage, "new_position": position})

    # tasks
    async def list_tasks(self, *, status=None, contact_id=None, limit=100) -> list[dict]:
        d = await self._call("GET", "/tasks", params={"limit": limit, **({"status": status} if status else {}),
                                                      **({"contact_id": contact_id} if contact_id else {})})
        return d.get("tasks") or d.get("data") or []

    async def create_task(self, *, title, priority="medium", due_date=None, contact_id=None, description=None) -> dict:
        d = await self._call("POST", "/tasks", json={"title": title, "priority": priority,
                                                     **({"due_date": due_date} if due_date else {}),
                                                     **({"contact_id": contact_id} if contact_id else {}),
                                                     **({"description": description} if description else {})})
        return {"task_id": d.get("task_id")}

    async def complete_task(self, task_id, notes=None) -> dict:
        return await self._call("POST", f"/tasks/{task_id}/complete", json={"notes": notes} if notes else {})

    # appointments
    async def list_appointments(self, *, contact_id=None, limit=50) -> list[dict]:
        d = await self._call("GET", "/appointments", params={"limit": limit, **({"contact_id": contact_id} if contact_id else {})})
        return d.get("appointments") or d.get("data") or []

    async def create_appointment(self, *, contact_id, start_time, end_time, description=None) -> dict:
        d = await self._call("POST", "/appointments", json={"contact_id": contact_id, "start_time": start_time,
                                                            "end_time": end_time, **({"description": description} if description else {})})
        return {"appointment_id": d.get("appointment_id") or d.get("id")}

    # analytics
    async def credits(self) -> dict:
        d = await self._call("GET", "/users/me/credits")
        return {"balance": d.get("balance"), "monthly_credits": d.get("monthly_credits"),
                "used_this_month": d.get("used_this_month"), "low_credit_threshold": d.get("low_credit_threshold")}

    async def credit_ledger(self, *, start, end) -> dict:
        d = await self._call("GET", "/analytics/credits", params={"from": start, "to": end})
        return {"totals": d.get("totals") or {}, "by_date": d.get("by_date") or []}

    async def ai_cost(self, *, start, end) -> dict:
        d = await self._call("GET", "/analytics/ai-cost", params={"from": start, "to": end})
        return {k: v for k, v in d.items() if k != "success"}

    # webhooks
    async def list_webhooks(self) -> list[dict]:
        d = await self._call("GET", "/webhooks")
        return d.get("webhooks") or d.get("data") or []

    async def create_webhook(self, *, url, events, name) -> dict:
        d = await self._call("POST", "/webhooks", json={"url": url, "subscribed_to": events, "name": name,
                                                        "retries_enabled": True, "generate_signing_secret": True})
        return {"id": d.get("webhook_id") or d.get("id") or name, "name": name, "signing_secret": d.get("signing_secret")}

    async def delete_webhook(self, webhook_id) -> None:
        await self._call("DELETE", f"/webhooks/{webhook_id}", ok_404=True)

    async def test_webhook(self, webhook_id, event=None) -> dict:
        return await self._call("POST", f"/webhooks/{webhook_id}/test", json={"event": event} if event else {})
