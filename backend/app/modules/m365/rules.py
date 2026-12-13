"""Rule for Teams notifications (P26D). PLACEHOLDER until JB Elite chooses which Teams channels get what."""

from app.rules import seed

DEFAULT_TEAMS = {
    "enabled": False,                      # master switch for alerts to chats and channels (approval cards always go to linked approvers)
    "chat_alert_tiers": ["urgent", "admin"],  # notification tiers sent to a linked person's own Teams chat
    "channels": {                          # per module: an incoming webhook (Workflows) URL of the Teams channel, never shared in the app
        "sales": {"enabled": False, "webhook_url": "", "tiers": ["urgent", "admin"]},
        "finance": {"enabled": False, "webhook_url": "", "tiers": ["urgent", "admin"]},
        "service": {"enabled": False, "webhook_url": "", "tiers": ["urgent", "admin"]},
        "logistics": {"enabled": False, "webhook_url": "", "tiers": ["urgent", "admin"]},
        "hr": {"enabled": False, "webhook_url": "", "tiers": ["urgent", "admin"]},
        "approvals": {"enabled": False, "webhook_url": "", "tiers": ["urgent", "admin", "standard"]},
    },
}


async def seed_rules(db):
    await seed(db, "teams_notifications", DEFAULT_TEAMS, category="integrations", label="Teams notifications",
               description="P26D: which notification tiers go to a linked person's own Teams chat and to a Teams channel per "
                           "module (channel = its incoming webhook URL). Off until set.", placeholder=True)
