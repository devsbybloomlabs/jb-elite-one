from motor.motor_asyncio import AsyncIOMotorClient

from app.core import config

client = AsyncIOMotorClient(config.MONGO_URL, tz_aware=True)
db = client[config.DB_NAME]


def get_db():
    return db


_module_indexes = []


def register_indexes(fn):
    """Modules register their own index function (core never imports modules); run after the core ones."""
    _module_indexes.append(fn)
    return fn


async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("at", expireAfterSeconds=86400)
    await db.quotas.create_index("expires_at", expireAfterSeconds=0)  # P28 per-person quotas (core/quota.py)
    await db.login_attempts.create_index([("email", 1), ("at", -1)])
    await db.login_attempts.create_index([("ip", 1), ("at", -1)])  # P24 per-address throttle
    await db.password_resets.create_index("token_hash", unique=True)  # P24 forgot password
    await db.password_resets.create_index("created_at", expireAfterSeconds=7 * 86400)
    # P22 step-up and passkeys: used step-up tokens and passkey challenges drop out once they would have expired
    await db.stepup_used.create_index("expires_at", expireAfterSeconds=0)
    await db.webauthn_challenges.create_index("expires_at", expireAfterSeconds=0)
    await db.passkeys.create_index("credential_id", unique=True)
    await db.passkeys.create_index([("user_id", 1), ("rp_id", 1)])
    await db.audit_log.create_index([("at", -1)])
    await db.audit_log.create_index([("entity", 1), ("entity_id", 1), ("at", -1)])
    await db.audit_log.create_index([("actor.id", 1), ("at", -1)])
    await db.fx_rates.create_index([("currency", 1), ("date", -1)])
    await db.job_runs.create_index([("job", 1), ("started_at", -1)])
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("created_at", -1)])
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("tier", 1)])  # PLT-09 unread-count poll
    await db.approvals.create_index([("status", 1), ("created_at", 1)])
    await db.approvals.create_index([("requester.id", 1), ("created_at", -1)])
    await db.rules_history.create_index([("key", 1), ("replaced_at", -1)])
    await db.ai_reviews.create_index([("status", 1), ("assigned_to", 1), ("created_at", -1)])
    await db.import_batches.create_index([("created_at", -1)])
    for fn in _module_indexes:
        await fn()
