"""P9 mobile rule defaults. PLACEHOLDER until JB Elite confirms what should buzz a phone and how long location history
is kept (MOB-04, MOB-06). Every value is editable in super admin."""

from app.rules import seed

DEFAULT_PUSH = {  # MOB-04: notifications about these records also go to the phone, whatever their tier
    "entities": ["approval", "ticket", "work_order", "visit", "pm_schedule", "sales_order", "shipment",
                 "expense_claim", "cash_advance"],
    "visit_reminder_minutes": 60,
}
DEFAULT_LOCATION = {  # MOB-06
    "retention_days": 30,
    "min_interval_s": 60,         # the app sends at most one point a minute
    "max_batch": 200,
    "after_hours_grace_min": 30,  # points up to this long after the shift still count (driving back)
    "roles": ["service_engineer", "service_manager", "sales_rep", "sales_manager"],
}


async def seed_rules(db):
    await seed(db, "mobile_push", DEFAULT_PUSH, category="mobile", label="Mobile push",
               description="Which notifications also go to phones, and when visit reminders fire (MOB-04)",
               placeholder=True)
    await seed(db, "location_tracking", DEFAULT_LOCATION, category="mobile", label="Background location",
               description="Who may share background location, how often, and how long it is kept (MOB-06)",
               placeholder=True)
