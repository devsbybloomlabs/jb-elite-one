from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.core import config
from app.core.db import client, db
from app.modules.dashboard.router import router as dashboard_router
from app.seed import seed_all
from version import RELEASE


@asynccontextmanager
async def lifespan(app: FastAPI):
    await seed_all(db)
    yield
    client.close()


def create_app() -> FastAPI:
    app = FastAPI(title="JB Elite One", lifespan=lifespan)
    api = APIRouter(prefix="/api")

    @api.get("/health")
    async def health():
        return {"status": "ok", "release": RELEASE}

    api.include_router(dashboard_router)
    app.include_router(api)
    app.add_middleware(
        CORSMiddleware,
        allow_credentials=True,
        allow_origins=config.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app
