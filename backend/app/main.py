from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.core import audit, config, jobs
from app.core.db import client, db, ensure_indexes
from app.core.headers import security_headers
from app.modules.admin.router import router as admin_router
from app.modules.admin.users import router as admin_users_router
from app.modules.ai.router import router as ai_router
from app.modules.approvals.router import router as approvals_router
from app.modules.auth.router import router as auth_router
from app.modules.meta.router import router as meta_router
from app.modules.notifications.router import router as notifications_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.export.router import router as export_router
from app.modules.files.router import router as files_router
from app.modules.fx.router import router as fx_router
from app.modules.imports.router import router as imports_router
from app.seed import seed_all
from version import RELEASE


@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_indexes()
    await seed_all(db)
    jobs.start()
    yield
    jobs.stop()
    client.close()


def create_app() -> FastAPI:
    app = FastAPI(title="JB Elite One", lifespan=lifespan)
    api = APIRouter(prefix="/api")

    @api.get("/health")
    async def health():
        return {"status": "ok", "release": RELEASE}

    api.include_router(auth_router)
    api.include_router(meta_router)
    api.include_router(admin_router)
    api.include_router(admin_users_router)
    api.include_router(dashboard_router)
    api.include_router(fx_router)
    api.include_router(notifications_router)
    api.include_router(approvals_router)
    api.include_router(ai_router)
    api.include_router(export_router)
    api.include_router(imports_router)
    api.include_router(files_router)
    app.include_router(api)
    app.middleware("http")(audit.request_middleware)
    app.middleware("http")(security_headers)
    app.add_middleware(
        CORSMiddleware,
        allow_credentials=True,
        allow_origins=config.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    return app
