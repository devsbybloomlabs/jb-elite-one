from motor.motor_asyncio import AsyncIOMotorClient

from app.core import config

client = AsyncIOMotorClient(config.MONGO_URL, tz_aware=True)
db = client[config.DB_NAME]


def get_db():
    return db
