"""INT-03: keep imported data in sync with JB Elite's current systems, by API or on a schedule.

Each source implements `fetch(entity, since)` and returns rows shaped like the import
templates; the sync job pushes them through the same validator and upserts them. No real
source exists until client input 4 (access + sample data per system).
"""

from datetime import datetime
from typing import Protocol

SOURCES: dict[str, "SyncSource"] = {}


class SyncSource(Protocol):
    name: str
    entities: list[str]

    async def fetch(self, entity: str, since: datetime | None) -> list[dict]: ...
