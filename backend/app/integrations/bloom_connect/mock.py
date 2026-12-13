"""Mock Bloom Connect (BLOOM_CONNECT_MODE=mock): realistic in-memory data, never touches the network.

State lives at module level, so it is shared by every request in the process and resets on restart. A few demo
contacts with WhatsApp threads, one pipeline, tasks, an appointment and a credit balance are seeded on first use."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from app.integrations.bloom_connect.base import ConnectError

_S: dict = {}


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _state() -> dict:
    if _S:
        return _S
    t = datetime.now(timezone.utc)
    contacts = {
        "ctc_demo_rina": {"id": "ctc_demo_rina", "first_name": "Rina", "last_name": "Delos Santos", "phone_number": "+639171230001",
                          "email": "rina.delossantos@pacificsemi.example", "channel": "whatsapp", "tags": ["customer"],
                          "is_bot_active": True, "human_alerted": False},
        "ctc_demo_kasem": {"id": "ctc_demo_kasem", "first_name": "Kasem", "last_name": "Boonmee", "phone_number": "+66812340002",
                           "email": "kasem@siamtest.example", "channel": "whatsapp", "tags": ["lead"],
                           "is_bot_active": True, "human_alerted": True},
        "ctc_demo_wei": {"id": "ctc_demo_wei", "first_name": "Wei", "last_name": "Tan", "phone_number": "+6581230003",
                         "email": "wei.tan@probeworks.example", "channel": "whatsapp", "tags": [], "is_bot_active": True,
                         "human_alerted": False},
    }
    msgs = {
        "ctc_demo_rina": [("inbound", "Hi, can you confirm the delivery date for the probe cards?", None, 190),
                          ("outbound", "Hello Rina, the shipment is booked for Friday. I will send the tracking link.", "ai", 188),
                          ("inbound", "Great, thank you.", None, 180)],
        "ctc_demo_kasem": [("inbound", "We need a quote for 20 cantilever cards, urgent.", None, 55),
                           ("outbound", "I am passing this to our sales team right away.", "ai", 54)],
        "ctc_demo_wei": [("inbound", "Do you service Teradyne UltraFlex testers in Singapore?", None, 1500)],
    }
    messages: dict[str, list] = {}
    for cid, rows in msgs.items():
        messages[cid] = [{"id": _id("msg"), "contact_id": cid, "body": b, "direction": d, "type": "message", "source": s,
                          "channel": "whatsapp", "status": "received" if d == "inbound" else "delivered", "author": None,
                          "created_at": _iso(t - timedelta(minutes=m))} for d, b, s, m in rows]
        contacts[cid]["last_message_at"] = messages[cid][-1]["created_at"]
    stages = [{"id": "stage-1", "name": "New", "position": 0}, {"id": "stage-2", "name": "Qualified", "position": 1},
              {"id": "stage-3", "name": "Proposal", "position": 2}, {"id": "stage-4", "name": "Won", "position": 3, "outcome": "won"},
              {"id": "stage-5", "name": "Lost", "position": 4, "outcome": "lost"}]
    _S.update({
        "contacts": contacts, "messages": messages, "notes_by_ext": {},
        "pipelines": [{"id": "default", "name": "Main pipeline", "stages": stages}],
        "deals": {"deal_demo_1": {"id": "deal_demo_1", "title": "Probe card replacement, Pacific Semi", "stage": "stage-3",
                                  "value": 1850000, "contact_id": "ctc_demo_rina", "pipeline_id": "default"}},
        "tasks": {"tsk_demo_1": {"id": "tsk_demo_1", "title": "Call Kasem about the urgent quote", "description": None,
                                 "priority": "high", "due_date": _iso(t + timedelta(hours=4)), "contact_id": "ctc_demo_kasem",
                                 "completed": False}},
        "appointments": {"apt_demo_1": {"id": "apt_demo_1", "contact_id": "ctc_demo_wei", "start_time": _iso(t + timedelta(days=2)),
                                        "end_time": _iso(t + timedelta(days=2, minutes=30)), "status": "Confirmed",
                                        "description": "Service coverage call"}},
        "credits": {"balance": 1837.5, "monthly_credits": 2000, "ledger": [(t - timedelta(days=d), 12.5 + d) for d in range(0, 9)]},
        "webhooks": {},
    })
    return _S


def reset():
    """Test helper: forget everything and reseed on next use."""
    _S.clear()


class MockConnect:
    mode = "mock"

    async def ping(self) -> dict:
        return {"ok": True, "balance": _state()["credits"]["balance"]}

    # contacts
    async def list_contacts(self, *, limit=50, cursor=None, q=None) -> dict:
        rows = list(_state()["contacts"].values())
        if q:
            ql = q.lower()
            rows = [c for c in rows if ql in f"{c['first_name']} {c['last_name']} {c.get('phone_number') or ''} {c.get('email') or ''}".lower()]
        start = int(cursor or 0)
        page = rows[start:start + limit]
        return {"items": [self._view(c) for c in page], "next_cursor": str(start + limit) if start + limit < len(rows) else None}

    @staticmethod
    def _view(c: dict) -> dict:
        return {**c, "name": f"{c['first_name']} {c['last_name']}".strip()}

    @staticmethod
    def _digits(v):
        return "".join(ch for ch in (v or "") if ch.isdigit())

    async def find_contact(self, *, phone=None, email=None) -> dict | None:
        for c in _state()["contacts"].values():
            if phone and self._digits(c.get("phone_number")) == self._digits(phone):
                return self._view(c)
            if email and (c.get("email") or "").lower() == email.lower():
                return self._view(c)
        return None

    async def get_contact(self, contact_id) -> dict | None:
        c = _state()["contacts"].get(contact_id)
        return self._view(c) if c else None

    async def create_contact(self, *, phone, first_name, last_name="", email=None, custom=None) -> dict:
        if not phone and not email:
            raise ConnectError("A phone number is required", 400)
        found = await self.find_contact(phone=phone, email=None if phone else email)
        if found:
            return {"contact_id": found["id"], "duplicate": True}
        cid = _id("ctc")
        _state()["contacts"][cid] = {"id": cid, "first_name": first_name, "last_name": last_name, "phone_number": phone,
                                     "email": email, "channel": "whatsapp" if phone else "email", "tags": [],
                                     "is_bot_active": True, "human_alerted": False, "last_message_at": None, **(custom or {})}
        _state()["messages"][cid] = []
        return {"contact_id": cid, "duplicate": False}

    async def update_contact(self, contact_id, fields) -> dict:
        c = _state()["contacts"].get(contact_id)
        if not c:
            raise ConnectError("Contact not found", 404)
        c.update({k: v for k, v in fields.items() if k in ("first_name", "last_name", "email", "phone_number", "tags")})
        return {"success": True}

    # messages
    async def send_message(self, contact_id, body, *, human_reply=True) -> dict:
        if contact_id not in _state()["contacts"]:
            raise ConnectError("Contact not found", 404)
        m = {"id": _id("msg"), "contact_id": contact_id, "body": body, "direction": "outbound", "type": "message",
             "source": "api", "channel": _state()["contacts"][contact_id].get("channel") or "whatsapp", "status": "queued",
             "author": None, "created_at": _iso(datetime.now(timezone.utc))}
        _state()["messages"].setdefault(contact_id, []).append(m)
        _state()["contacts"][contact_id]["last_message_at"] = m["created_at"]
        return {"message_id": m["id"], "channel": m["channel"]}

    async def list_messages(self, contact_id, *, limit=50) -> list[dict]:
        if contact_id not in _state()["contacts"]:
            raise ConnectError("Contact not found", 404)
        return list(_state()["messages"].get(contact_id, []))[-limit:]

    async def recent_sessions(self, *, hours=24) -> list[dict]:
        cut = _iso(datetime.now(timezone.utc) - timedelta(hours=hours))
        return [{"session_id": f"ses_{cid}", "contact_id": cid, "status": "ChatSessionOpened", "started_at": rows[0]["created_at"]}
                for cid, rows in _state()["messages"].items() if rows and rows[-1]["created_at"] >= cut]

    async def add_note(self, contact_id, body, *, author=None, external_id=None) -> dict:
        s = _state()
        if contact_id not in s["contacts"]:
            raise ConnectError("Contact not found", 404)
        if external_id and (contact_id, external_id) in s["notes_by_ext"]:
            return {"id": s["notes_by_ext"][(contact_id, external_id)], "duplicate": True}
        m = {"id": _id("note"), "contact_id": contact_id, "body": body, "direction": "outbound", "type": "note",
             "source": None, "channel": None, "status": None, "author": author, "created_at": _iso(datetime.now(timezone.utc))}
        s["messages"].setdefault(contact_id, []).append(m)
        if external_id:
            s["notes_by_ext"][(contact_id, external_id)] = m["id"]
        return {"id": m["id"], "duplicate": False}

    # deals
    async def list_pipelines(self) -> list[dict]:
        return _state()["pipelines"]

    async def list_deals(self, *, contact_id=None, limit=100) -> list[dict]:
        return [d for d in _state()["deals"].values() if not contact_id or d.get("contact_id") == contact_id][:limit]

    async def create_deal(self, *, title, stage, value=0, contact_id=None) -> dict:
        stages = {s["id"] for p in _state()["pipelines"] for s in p["stages"]}
        if stage not in stages:
            raise ConnectError("stage must be one of the pipeline's stage ids", 400)
        did = _id("deal")
        _state()["deals"][did] = {"id": did, "title": title, "stage": stage, "value": value, "contact_id": contact_id,
                                  "pipeline_id": "default"}
        return {"deal_id": did}

    async def update_deal(self, deal_id, fields) -> dict:
        d = _state()["deals"].get(deal_id)
        if not d:
            raise ConnectError("Deal not found", 404)
        d.update({k: v for k, v in fields.items() if k in ("title", "stage", "value")})
        return {"success": True}

    async def move_deal(self, deal_id, stage, position=0) -> dict:
        d = _state()["deals"].get(deal_id)
        if not d:
            raise ConnectError("Deal not found", 404)
        d["stage"] = stage
        return {"success": True, "deal_id": deal_id, "stage": stage, "position": position}

    # tasks
    async def list_tasks(self, *, status=None, contact_id=None, limit=100) -> list[dict]:
        rows = list(_state()["tasks"].values())
        if status == "open":
            rows = [t for t in rows if not t["completed"]]
        if status == "completed":
            rows = [t for t in rows if t["completed"]]
        return [t for t in rows if not contact_id or t.get("contact_id") == contact_id][:limit]

    async def create_task(self, *, title, priority="medium", due_date=None, contact_id=None, description=None) -> dict:
        tid = _id("tsk")
        _state()["tasks"][tid] = {"id": tid, "title": title, "description": description, "priority": priority,
                                  "due_date": due_date, "contact_id": contact_id, "completed": False}
        return {"task_id": tid}

    async def complete_task(self, task_id, notes=None) -> dict:
        t = _state()["tasks"].get(task_id)
        if not t:
            raise ConnectError("Task not found", 404)
        t["completed"] = True
        return {"success": True}

    # appointments
    async def list_appointments(self, *, contact_id=None, limit=50) -> list[dict]:
        return [a for a in _state()["appointments"].values() if not contact_id or a["contact_id"] == contact_id][:limit]

    async def create_appointment(self, *, contact_id, start_time, end_time, description=None) -> dict:
        aid = _id("apt")
        _state()["appointments"][aid] = {"id": aid, "contact_id": contact_id, "start_time": start_time, "end_time": end_time,
                                         "status": "Confirmed", "description": description}
        return {"appointment_id": aid}

    # analytics
    async def credits(self) -> dict:
        c = _state()["credits"]
        return {"balance": c["balance"], "monthly_credits": c["monthly_credits"], "used_this_month": None,
                "low_credit_threshold": 100}

    async def credit_ledger(self, *, start, end) -> dict:
        rows = [{"date": d.date().isoformat(), "credits_spent": round(v, 1)} for d, v in _state()["credits"]["ledger"]
                if start <= d.date().isoformat() <= end]
        return {"totals": {"credits_spent": round(sum(r["credits_spent"] for r in rows), 1), "credits_recharged": 0},
                "by_date": rows}

    async def ai_cost(self, *, start, end) -> dict:
        n = len(_state()["credits"]["ledger"])
        return {"total_usd": round(n * 0.42, 2), "platform_usd": round(n * 0.42, 2), "byok_usd": 0.0,
                "by_date": [{"date": d.date().isoformat(), "total_usd": 0.42} for d, _ in _state()["credits"]["ledger"]
                            if start <= d.date().isoformat() <= end]}

    # webhooks
    async def list_webhooks(self) -> list[dict]:
        return [{k: v for k, v in w.items() if k != "signing_secret"} for w in _state()["webhooks"].values()]

    async def create_webhook(self, *, url, events, name) -> dict:
        wid = str(len(_state()["webhooks"]))
        w = {"id": wid, "name": name, "url": url, "subscribed_to": events, "signing_enabled": True, "enabled": True,
             "signing_secret": "whsec_" + secrets.token_hex(24)}
        _state()["webhooks"][wid] = w
        return {"id": wid, "name": name, "signing_secret": w["signing_secret"]}

    async def delete_webhook(self, webhook_id) -> None:
        _state()["webhooks"].pop(str(webhook_id), None)

    async def test_webhook(self, webhook_id, event=None) -> dict:
        return {"success": True, "webhook_id": str(webhook_id), "delivered": str(webhook_id) in _state()["webhooks"]}
