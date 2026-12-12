"""P23 rule `sop_day` (PLACEHOLDER until JB Elite confirms): how the app follows the client's Squadzip SOP JBE-ADM-008
(itinerary, clock in, tasks, templates, pipeline, stories, clock out).

- `itinerary_first`: "nudge" asks people with no submitted itinerary to plan their day before clocking in (they may
  clock in anyway; the attendance row keeps whether the plan was in); "off" never asks.
- `days_ahead`: how far ahead an itinerary can be planned.
- `clock_out_photo_roles`: roles that take a live selfie to clock out (the SOP asks it of everyone who clocks in with one).
- `eod_check`: clock-out first shows what is left for the day (soft: Clock out stays available; the gaps are kept).
- `eod_items`: which checks the end-of-day list shows."""

from app.rules import seed, validator

EOD_ITEMS = ("itinerary", "tasks", "stories", "reports", "deals")
DEFAULT_SOP_DAY = {
    "itinerary_first": "nudge",
    "days_ahead": 60,
    "clock_out_photo_roles": ["sales_rep", "sales_manager", "service_engineer", "service_manager"],
    "eod_check": True,
    "eod_items": list(EOD_ITEMS),
}


@validator("sop_day")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("sop_day must be an object")
    if value.get("itinerary_first", "nudge") not in ("nudge", "off"):
        raise ValueError("itinerary_first must be nudge or off")
    days = value.get("days_ahead", 60)
    if not isinstance(days, int) or isinstance(days, bool) or not 0 <= days <= 366:
        raise ValueError("days_ahead must be a whole number from 0 to 366")
    roles = value.get("clock_out_photo_roles", [])
    if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
        raise ValueError("clock_out_photo_roles must be a list of role ids")
    if not isinstance(value.get("eod_check", True), bool):
        raise ValueError("eod_check must be true or false")
    items = value.get("eod_items", list(EOD_ITEMS))
    if not isinstance(items, list) or any(i not in EOD_ITEMS for i in items):
        raise ValueError(f"eod_items may only list {', '.join(EOD_ITEMS)}")


async def sop_rule() -> dict:
    from app.rules import get
    return {**DEFAULT_SOP_DAY, **(await get("sop_day", {}) or {})}


async def seed_rules(db_):
    await seed(db_, "sop_day", DEFAULT_SOP_DAY, category="hr", label="SOP day (JBE-ADM-008)",
               description="How the app follows the staff day in JB Elite's Squadzip SOP: plan the itinerary before "
                           "clocking in (nudge or off), how far ahead to plan, who takes a selfie to clock out, and the "
                           "end-of-day check before clock-out (P23).", placeholder=True)
