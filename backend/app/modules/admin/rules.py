"""P14D rule defaults. PLACEHOLDER until JB Elite's IT contact says how often it wants checks and who is alerted."""

from app.rules import seed

DEFAULT_MONITORING = {
    "enabled": True,
    "interval_minutes": 15,       # a connection is re-checked when its last check is older than this
    "alert_after_failures": 2,    # consecutive failed checks of a LIVE integration before super admins are alerted
}


async def seed_rules(db):
    await seed(db, "integration_monitoring", DEFAULT_MONITORING, category="platform", label="Integration monitoring",
               description="How often connections are health-checked and when a failing live one alerts super admins (P14D)",
               placeholder=True)
