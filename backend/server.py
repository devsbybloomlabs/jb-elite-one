import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from starlette.middleware.cors import CORSMiddleware

from seed import seed_if_empty
from version import RELEASE

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]


@asynccontextmanager
async def lifespan(app: FastAPI):
    await seed_if_empty(db)
    yield
    client.close()


app = FastAPI(title="JB Elite CEO Dashboard", lifespan=lifespan)
api = APIRouter(prefix="/api")


@api.get("/health")
async def health():
    return {"status": "ok", "release": RELEASE}


@api.get("/dashboard")
async def dashboard():
    doc = await db.dashboard.find_one({"_id": "ceo-dashboard"}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Dashboard data not seeded")
    return doc


app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
