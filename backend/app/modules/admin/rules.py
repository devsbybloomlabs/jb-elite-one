"""P14D rule defaults. PLACEHOLDER until JB Elite's IT contact says how often it wants checks and who is alerted."""

from app.rules import seed, validator

DEFAULT_MONITORING = {
    "enabled": True,
    "interval_minutes": 15,       # a connection is re-checked when its last check is older than this
    "alert_after_failures": 2,    # consecutive failed checks of a LIVE integration before super admins are alerted
}

# P21 H1: the roles that may choose an ambient background (Dot grid, Ghost fibers) in Settings > Appearance.
# PLACEHOLDER until JB Elite says whether anyone besides the super admin (the CEO, say) should have it.
DEFAULT_APPEARANCE_BACKGROUNDS = {"roles": ["super_admin"]}


@validator("appearance_backgrounds")
def _check_backgrounds(value):
    roles = value.get("roles") if isinstance(value, dict) else None
    if not isinstance(roles, list) or not all(isinstance(r, str) and r for r in roles):
        raise ValueError('appearance_backgrounds must look like {"roles": ["super_admin", ...]}')


async def seed_rules(db):
    await seed(db, "integration_monitoring", DEFAULT_MONITORING, category="platform", label="Integration monitoring",
               description="How often connections are health-checked and when a failing live one alerts super admins (P14D)",
               placeholder=True)
    await seed(db, "appearance_backgrounds", DEFAULT_APPEARANCE_BACKGROUNDS, category="platform",
               label="Appearance backgrounds",
               description="Roles that may turn on an ambient background (Dot grid or Ghost fibers) behind their pages, "
                           "on a desktop with Motion and effects at Full (P21 H1)", placeholder=True)
