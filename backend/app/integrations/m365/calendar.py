"""Outlook calendar events (P26D). Mock keeps events in `mock_calendar`; Graph uses /users/{upn}/events with the
Calendars.ReadWrite application permission (admin consent), restricted to the staff group with an application access
policy. UNPROVEN until it runs on a tenant."""

from urllib.parse import quote

from app.core.db import db
from app.core.ids import new_id, now
from app.integrations import m365


class MockCalendar:
    name = "mock"

    async def create(self, upn: str, event: dict) -> str:
        eid = new_id("evt")
        await db.mock_calendar.insert_one({"_id": eid, "upn": upn, **event, "created_at": now()})
        return eid

    async def update(self, upn: str, event_id: str, event: dict) -> bool:
        res = await db.mock_calendar.update_one({"_id": event_id, "upn": upn}, {"$set": {**event, "updated_at": now()}})
        return res.matched_count == 1

    async def delete(self, upn: str, event_id: str) -> None:
        await db.mock_calendar.delete_one({"_id": event_id, "upn": upn})


class GraphCalendar:
    name = "graph"

    async def create(self, upn: str, event: dict) -> str:
        from app.integrations.m365.graph import _call, user_path
        return (await _call("POST", f"/users/{user_path(upn)}/events", json=event))["id"]

    async def update(self, upn: str, event_id: str, event: dict) -> bool:
        from app.integrations.m365.graph import GraphError, _call, user_path
        try:
            await _call("PATCH", f"/users/{user_path(upn)}/events/{quote(event_id, safe='')}", json=event)
            return True
        except GraphError as e:
            if "(404)" in str(e):  # the person deleted it in Outlook: the caller makes a fresh one
                return False
            raise

    async def delete(self, upn: str, event_id: str) -> None:
        from app.integrations.m365.graph import GraphError, _call, user_path
        try:
            await _call("DELETE", f"/users/{user_path(upn)}/events/{quote(event_id, safe='')}")
        except GraphError as e:
            if "(404)" not in str(e):
                raise


def calendar():
    return GraphCalendar() if m365.mode() == "graph" else MockCalendar()
