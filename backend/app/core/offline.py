"""P20 offline first: one place that decides WHEN a field-day write happened.

A phone that was offline queues what the person did and sends it later with `captured_at` (ISO 8601, device time).
`when()` turns that into the business time the record keeps, under the `offline_sync` rule (PLACEHOLDER):

- age up to `max_age_hours` keeps the captured time;
- older still keeps its time too, but is flagged `offline_late` and goes to a reviewer (never rejected);
- a time ahead of the server by more than `max_future_skew_min` is clamped to the receive time and flagged `clock_skew`;
- a write counts as "offline" when it is more than `OFFLINE_AFTER_S` old.

Records keep the business time in their normal time field and, when offline or flagged, `offline` = `Occurred.stamp()`
= {captured_at, received_at, age_s, flags}. A write that no longer fits current state (a conflict) is still kept,
flagged, with a review item, and answered 200 with `conflict`. Core never imports modules: the review goes through
the AI review queue (`ai_reviews`, action `offline_review`) via a late import of the gateway."""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from app.core.ids import now
from app.rules import get, seed, validator

log = logging.getLogger("core.offline")

OFFLINE_AFTER_S = 120
DEFAULT_RULE = {"max_age_hours": 72, "max_future_skew_min": 10}

# who reviews a late or conflicted write: the module's approver role (attendance: HR)
REVIEW_ROLE = {"hr": "hr_officer", "comms": "sales_manager", "field": "sales_manager", "sales": "sales_manager",
               "service": "service_manager", "expenses": "finance_manager", "activity": "sales_manager"}
FLAG_TEXT = {"offline_late": "It reached the server more than {h} hours after it happened.",
             "clock_skew": "The phone's clock was ahead of the real time, so the time it arrived was kept.",
             "conflict": "It no longer fit what was on record, so it was kept as a note."}


@validator("offline_sync")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("offline_sync must be an object")
    for k, lo in (("max_age_hours", 1), ("max_future_skew_min", 0)):
        v = value.get(k, DEFAULT_RULE[k])
        if not isinstance(v, (int, float)) or isinstance(v, bool) or v < lo:
            raise ValueError(f"{k} must be a number of at least {lo}")


async def seed_rules(db_):
    await seed(db_, "offline_sync", DEFAULT_RULE, category="platform", label="Offline sync",
               description="How long a field action done offline keeps its own time (max_age_hours), and how far a phone "
                           "clock may run ahead of the server (max_future_skew_min). Older writes still go through, "
                           "flagged for a reviewer; nothing is rejected for age (P20).", placeholder=True)


async def rule() -> dict:
    return {**DEFAULT_RULE, **(await get("offline_sync", {}) or {})}


@dataclass
class Occurred:
    at: datetime                 # the business time to store
    received_at: datetime
    offline: bool                # true when the write is older than OFFLINE_AFTER_S
    age_s: int
    flags: list[str] = field(default_factory=list)
    captured_at: datetime | None = None   # what the device sent (aware UTC)
    max_age_hours: int = 72

    def stamp(self, *extra_flags: str) -> dict | None:
        """The `offline` object stored on a record and returned by its API; None for an ordinary online write."""
        flags = [*self.flags, *[f for f in extra_flags if f and f not in self.flags]]
        if not (self.offline or flags):
            return None
        return {"captured_at": self.captured_at or self.at, "received_at": self.received_at, "age_s": self.age_s,
                "flags": flags}

    def sets(self, prefix: str = "", *extra_flags: str) -> dict:
        """`{"<prefix>offline": stamp}` ready for a Mongo $set; empty for an online write."""
        st = self.stamp(*extra_flags)
        return {f"{prefix}offline": st} if st else {}


def _parse(raw: Any) -> datetime | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        d = raw
    else:
        try:
            d = datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(422, "captured_at must be an ISO 8601 date and time, for example 2026-12-09T08:30:00+08:00")
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def when(captured_at: Any, kind: str = "") -> Occurred:
    """Business time of a write. `captured_at` is a datetime, an ISO string or None (now). Never raises for age;
    only unreadable input raises 422. `kind` names the write (clock_in, story, ...) for callers and logs."""
    received = now()
    cap = _parse(captured_at)
    if cap is None:
        return Occurred(at=received, received_at=received, offline=False, age_s=0)
    cfg = await rule()
    age = int((received - cap).total_seconds())
    if age < -cfg["max_future_skew_min"] * 60:  # a phone clock ahead of the real time: use the receive time
        return Occurred(at=received, received_at=received, offline=False, age_s=age, flags=["clock_skew"],
                        captured_at=cap, max_age_hours=cfg["max_age_hours"])
    age = max(age, 0)
    is_off = age > OFFLINE_AFTER_S
    flags = ["offline_late"] if is_off and age > cfg["max_age_hours"] * 3600 else []
    return Occurred(at=cap if is_off else received, received_at=received, offline=is_off, age_s=age, flags=flags,
                    captured_at=cap, max_age_hours=cfg["max_age_hours"])


async def review(occ: Occurred | None, user: dict, *, module: str, entity: str, entity_id: str, summary: str,
                 link: str | None = None, company_id: str | None = None, conflict: str | None = None,
                 route_to_role: str | None = None, note: str | None = None) -> str | None:
    """Queue a reviewer item for a late (`offline_late`) or conflicted write, or one that was applied but changes
    something a reviewer must see (`note`, e.g. a clock-in on time only thanks to its offline time). Reuses the review
    queue (`ai_reviews`, action `offline_review`, shown as a person's check, not an AI proposal). `conflict` and `note`
    are written for the reviewer. Does nothing when there is nothing to look at. Never raises."""
    flags = list(occ.flags) if occ else []
    if conflict:
        flags.append("conflict")
    if not (note or any(f in ("offline_late", "conflict") for f in flags)):
        return None
    try:
        from app.ai import gateway  # late import: the gateway imports core
        h = occ.max_age_hours if occ else DEFAULT_RULE["max_age_hours"]
        # the specific reason first; the generic "no longer fit" line only when there is no specific one
        reasons = [x for x in (conflict, note) if x]
        reasons += [FLAG_TEXT[f].format(h=h) for f in flags if f in FLAG_TEXT and not (f == "conflict" and conflict)]
        res = await gateway.decide(
            "offline_review", confidence=None, require_review="It was done offline and a person checks it.",
            route_to_role=route_to_role or REVIEW_ROLE.get(module, "sales_manager"), company_id=company_id,
            summary=summary, reasons=reasons,
            proposed={"entity": entity, "entity_id": entity_id, "flags": flags},
            context={"entity": entity, "entity_id": entity_id, "module": module, "user_id": user["_id"],
                     "user_name": user.get("name"), "flags": flags, "conflict": conflict, "note": note, "link": link,
                     "captured_at": occ.captured_at if occ else None, "received_at": occ.received_at if occ else None})
        return res.get("review_id")
    except Exception:  # the record is already kept; a failed queue item must not lose it
        log.exception("offline review failed: %s %s", entity, entity_id)
        return None
