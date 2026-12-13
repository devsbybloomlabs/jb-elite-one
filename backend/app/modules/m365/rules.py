"""Rule for Teams notifications (P26D). PLACEHOLDER until JB Elite chooses which Teams channels get what."""

from app.rules import seed, validator

CHANNEL_MODULES = {"sales", "finance", "service", "logistics", "hr", "approvals"}


def webhook_setting(module: str) -> str:
    return f"TEAMS_CHANNEL_{module.upper()}_WEBHOOK"


@validator("teams_notifications")
def _validate(value):
    if not isinstance(value, dict):
        raise ValueError("teams_notifications must be an object")
    for mod, ch in (value.get("channels") or {}).items():
        if mod not in CHANNEL_MODULES or not isinstance(ch, dict):
            raise ValueError(f"Unknown channel: {mod}")
        if ch.get("webhook_url"):
            raise ValueError("Save a channel's address on the Teams card in Control Room > Integrations, not in this rule")

DEFAULT_TEAMS = {
    "enabled": False,                      # master switch for alerts to chats and channels (approval cards always go to linked approvers)
    "chat_alert_tiers": ["urgent", "admin"],  # notification tiers sent to a linked person's own Teams chat
    "channels": {                          # per module: on/off and tiers. The channel's webhook (Workflows) address is a secret saved on the Teams card in Control Room > Integrations (TEAMS_CHANNEL_<MODULE>_WEBHOOK), never in this rule (P27, SEC3-6)
        "sales": {"enabled": False, "tiers": ["urgent", "admin"]},
        "finance": {"enabled": False, "tiers": ["urgent", "admin"]},
        "service": {"enabled": False, "tiers": ["urgent", "admin"]},
        "logistics": {"enabled": False, "tiers": ["urgent", "admin"]},
        "hr": {"enabled": False, "tiers": ["urgent", "admin"]},
        "approvals": {"enabled": False, "tiers": ["urgent", "admin", "standard"]},
    },
}


async def seed_rules(db):
    await seed(db, "teams_notifications", DEFAULT_TEAMS, category="integrations", label="Teams notifications",
               description="P26D: which notification tiers go to a linked person's own Teams chat and to a Teams channel per "
                           "module (channel = its incoming webhook URL). Off until set.", placeholder=True)
    await _move_webhooks(db)


async def _move_webhooks(db):
    """P27 (SEC3-6): an address an earlier version kept in this rule moves to the secret settings and is blanked."""
    from app.core import settings_store
    doc = await db.rules.find_one({"_id": "teams_notifications"})
    chans = ((doc or {}).get("value") or {}).get("channels") or {}
    moved = False
    for mod, ch in chans.items():
        url = (ch or {}).get("webhook_url")
        if url:
            try:
                await settings_store.save(webhook_setting(mod), url)
            except (ValueError, KeyError):
                pass
            ch.pop("webhook_url", None)
            moved = True
    if moved:
        await db.rules.update_one({"_id": "teams_notifications"}, {"$set": {"value.channels": chans}})
