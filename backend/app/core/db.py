from motor.motor_asyncio import AsyncIOMotorClient

from app.core import config

client = AsyncIOMotorClient(config.MONGO_URL, tz_aware=True)
db = client[config.DB_NAME]


def get_db():
    return db


async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("at", expireAfterSeconds=86400)
    await db.login_attempts.create_index([("email", 1), ("at", -1)])
