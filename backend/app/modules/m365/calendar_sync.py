"""Itinerary entries and Fieldwork visits in the person's Outlook calendar (P26D).

A person opts in under Account > Settings (`m365_links.calendar_sync`) and an admin switches the feature on
(`OUTLOOK_SYNC_ENABLED`). `sync_user` makes the calendar match the plan for the next days: it creates an event for each
planned entry or visit, updates one whose details changed, and deletes one whose entry was cancelled, skipped, done
earlier than it, moved out of range or deleted. Event ids are kept in `m365_events`. The itinerary announces changes
through `signals` ("itinerary.changed"); a job reconciles everyone every 10 minutes (standalone Fieldwork visits).
Failures are kept on the link (`sync_error`) and never reach the request that changed the plan."""

import hashlib
import json
import logging
from datetime import datetime, timedelta

from app.core import jobs, signals
from app.core.dates import TZ, local_today
from app.core.db import db, register_indexes
from app.core.ids import now
from app.core.settings_store import get_setting
from app.integrations.m365.calendar import calendar

log = logging.getLogger("m365.calendar")
DAYS_BACK, DAYS_AHEAD, DEFAULT_MINUTES = 1, 30, 60
LIVE = ("planned",)


def enabled() -> bool:
    return get_setting("OUTLOOK_SYNC_ENABLED", "off") == "on"


@register_indexes
async def _indexes():
    await db.m365_events.create_index([("user_id", 1), ("src", 1)], unique=True)


def _at(day: str, hhmm: str | None) -> datetime:
    hh, mm = (hhmm or "09:00").split(":")
    return datetime.fromisoformat(day).replace(hour=int(hh), minute=int(mm), tzinfo=TZ)


def _event(subject: str, start: datetime, end: datetime, location: str | None, body: str | None, link: str) -> dict:
    u = lambda d: d.astimezone(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    return {"subject": subject, "start": {"dateTime": u(start), "timeZone": "UTC"}, "end": {"dateTime": u(end), "timeZone": "UTC"},
            "location": {"displayName": location or ""},
            "body": {"contentType": "text", "content": f"{body or ''}\n\nOpen in JB Elite One: {link}".strip()},
            "categories": ["JB Elite One"], "reminderMinutesBeforeStart": 15}


def _entry_event(e: dict) -> dict:
    start = _at(e["date"], e.get("start"))
    end = _at(e["date"], e["end"]) if e.get("end") else start + timedelta(minutes=DEFAULT_MINUTES)
    if end <= start:
        end = start + timedelta(minutes=DEFAULT_MINUTES)
    return _event(e["title"], start, end, e.get("location"), e.get("description"), "/itinerary")


def _visit_event(v: dict) -> dict:
    start = v["planned_at"].astimezone(TZ)
    return _event(f"Visit {v['customer_name']}", start, start + timedelta(minutes=DEFAULT_MINUTES), v["customer_name"],
                  v.get("purpose"), "/fieldwork")


async def wanted(user_id: str) -> dict[str, dict]:
    """src key -> event, for everything of this person's plan that belongs in the calendar now."""
    today = local_today()
    lo, hi = (today - timedelta(days=DAYS_BACK)).isoformat(), (today + timedelta(days=DAYS_AHEAD)).isoformat()
    out: dict[str, dict] = {}
    async for e in db.itinerary.find({"user_id": user_id, "date": {"$gte": lo, "$lte": hi}, "status": {"$in": list(LIVE)}}):
        out[f"itinerary:{e['_id']}"] = _entry_event(e)
    lo_dt = datetime.fromisoformat(lo).replace(tzinfo=TZ)
    hi_dt = datetime.fromisoformat(hi).replace(tzinfo=TZ) + timedelta(days=1)
    async for v in db.visits.find({"rep.id": user_id, "status": "planned", "planned_at": {"$gte": lo_dt, "$lt": hi_dt},
                                   "source.type": {"$ne": "itinerary"}}):
        out[f"visit:{v['_id']}"] = _visit_event(v)
    return out


def _hash(event: dict) -> str:
    return hashlib.sha1(json.dumps(event, sort_keys=True).encode()).hexdigest()


async def sync_user(user_id: str) -> dict:
    """Make the calendar match the plan. Returns counts. Safe to call any time; does nothing when off or not opted in."""
    link = await db.m365_links.find_one({"_id": user_id})
    if not enabled() or not link or not link.get("calendar_sync"):
        return {"skipped": True}
    upn, cal = link.get("upn"), calendar()
    want = await wanted(user_id)
    have = {m["src"]: m async for m in db.m365_events.find({"user_id": user_id})}
    n = {"created": 0, "updated": 0, "deleted": 0}
    try:
        for src, m in have.items():
            if src not in want:
                await cal.delete(upn, m["event_id"])
                await db.m365_events.delete_one({"_id": m["_id"]})
                n["deleted"] += 1
        for src, ev in want.items():
            h, m = _hash(ev), have.get(src)
            if m and m["hash"] == h:
                continue
            if m and await cal.update(upn, m["event_id"], ev):
                await db.m365_events.update_one({"_id": m["_id"]}, {"$set": {"hash": h, "synced_at": now()}})
                n["updated"] += 1
                continue
            eid = await cal.create(upn, ev)
            await db.m365_events.update_one({"user_id": user_id, "src": src},
                                            {"$set": {"event_id": eid, "hash": h, "synced_at": now()}}, upsert=True)
            n["created"] += 1
        await db.m365_links.update_one({"_id": user_id}, {"$set": {"synced_at": now(), "sync_error": None}})
    except Exception as e:  # a calendar problem is shown on the person's settings, not thrown at the request
        log.warning("calendar sync failed for %s: %s", user_id, e)
        await db.m365_links.update_one({"_id": user_id}, {"$set": {"sync_error": str(e)[:200], "sync_error_at": now()}})
        n["error"] = str(e)[:200]
    return n


async def remove_all(user_id: str) -> int:
    """Opt-out or unlink: take every event we made out of the calendar."""
    link = await db.m365_links.find_one({"_id": user_id})
    rows = [m async for m in db.m365_events.find({"user_id": user_id})]
    for m in rows:
        try:
            if link:
                await calendar().delete(link.get("upn"), m["event_id"])
        except Exception:
            log.warning("could not remove calendar event %s", m["event_id"])
    await db.m365_events.delete_many({"user_id": user_id})
    return len(rows)


@signals.on("itinerary.changed")
async def _on_itinerary(user_id: str, **_):
    await sync_user(user_id)


async def sync_everyone() -> dict:
    if not enabled():
        return {"skipped": True}
    total = {"users": 0}
    async for link in db.m365_links.find({"calendar_sync": True}, {"_id": 1}):
        r = await sync_user(link["_id"])
        total["users"] += 1
        for k in ("created", "updated", "deleted"):
            total[k] = total.get(k, 0) + r.get(k, 0)
    return total


jobs.register("m365_calendar_sync", sync_everyone, description="Outlook calendars: keep itinerary and visits in step", ttl=540,
              minute="*/10")
