from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.core import audit, config, jobs
from app.core.db import client, db, ensure_indexes
from app.core.headers import security_headers
from app.modules import indexes as _module_indexes  # noqa: F401  (registers the module indexes)
from app.modules.admin.router import router as admin_router
from app.modules.admin.users import router as admin_users_router
from app.modules.admin.integrations import router as admin_integrations_router
from app.modules.ai.router import router as ai_router
from app.modules.ai.agent import router as ai_agent_router
from app.modules.mcp.router import router as mcp_router
from app.modules.approvals.router import router as approvals_router
from app.modules.auth.router import router as auth_router
from app.modules.auth.passkeys import router as passkeys_router
from app.modules.m365.sso import router as m365_sso_router
from app.modules.m365.router import router as m365_router
from app.modules.comms.router import router as comms_router
from app.modules.support.router import router as support_router
from app.modules.field.router import router as field_router
from app.modules.finance.router import router as finance_router
from app.modules.hr.router import router as hr_router
from app.modules.expenses.router import router as expenses_router
from app.modules.kpi.router import router as kpi_router
from app.modules.service.router import router as service_router
from app.modules.intel.router import router as intel_router
from app.modules.marketing.router import router as marketing_router
from app.modules.connect.router import router as connect_router
from app.modules.portal.router import router as portal_router
from app.modules.public.router import router as public_router
from app.modules.devices.router import router as devices_router
from app.modules.location.router import router as location_router
from app.modules.help.router import router as help_router
from app.modules.search.router import router as search_router
from app.modules.activity.router import router as activity_router
from app.modules.activity.team import router as activity_team_router
from app.modules.events.router import router as events_router
from app.modules.comms.tasks import router as tasks_router
from app.modules.activity.sync import router as sync_router
from app.modules.geo.router import router as geofence_router
from app.modules.itinerary.router import router as itinerary_router
from app.modules.admin.custom import router as custom_router
from app.modules.devices import reminders as _visit_reminders  # noqa: F401  registers the job
from app.modules.hr import clockin_reminder as _clockin_reminder  # noqa: F401  registers the job
from app.modules.purchasing.supplier_intel import router as supplier_intel_router
from app.modules.logistics.tracking import router as tracking_router
from app.modules.meta.router import router as meta_router
from app.modules.notifications.router import router as notifications_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.today.router import router as today_router
from app.modules.today.studio import router as studio_router
from app.modules.export.router import router as export_router
from app.modules.files.router import router as files_router
from app.modules.fx.router import router as fx_router
from app.modules.imports.router import router as imports_router
from app.modules.inventory.router import router as inventory_router
from app.modules.logistics.router import router as logistics_router
from app.modules.purchasing.receiving import router as receiving_router
from app.modules.purchasing.router import router as purchasing_router
from app.modules.sales.customers import router as customers_router
from app.modules.sales.pipeline import router as pipeline_router
from app.modules.sales.quotations import router as quotations_router
from app.seed import seed_all
from version import RELEASE


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.core import settings_store
    await settings_store.start()  # keys saved in Integrations must be visible to the startup check
    from app.core.startup_checks import enforce
    enforce()  # PLT-08: no dev secrets outside DEMO_LOGIN environments
    await ensure_indexes()
    await seed_all(db)
    jobs.start()
    yield
    jobs.stop()
    await settings_store.stop()
    client.close()


def create_app() -> FastAPI:
    from app.core.startup_checks import app_env
    # P25 (SEC-B2-18): the API map is for local dev and demos, not a hosted server
    docs = config.DEMO_LOGIN and app_env() not in ("staging", "production", "prod")
    app = FastAPI(title="JB Elite One", lifespan=lifespan, docs_url="/docs" if docs else None,
                  redoc_url="/redoc" if docs else None, openapi_url="/openapi.json" if docs else None)
    api = APIRouter(prefix="/api")

    @api.get("/health")
    async def health():
        try:  # the database must answer, or the app is not healthy
            await db.command("ping", maxTimeMS=2000)
        except Exception:
            from fastapi.responses import JSONResponse
            return JSONResponse({"status": "degraded", "database": "unreachable", "release": RELEASE}, status_code=503)
        return {"status": "ok", "release": RELEASE}

    api.include_router(auth_router)
    api.include_router(passkeys_router)  # P22 passkeys and step-up
    api.include_router(m365_sso_router)  # P26D sign in with Microsoft
    api.include_router(m365_router)
    api.include_router(meta_router)
    api.include_router(admin_router)
    api.include_router(admin_users_router)
    api.include_router(admin_integrations_router)
    api.include_router(dashboard_router)
    api.include_router(today_router)
    api.include_router(studio_router)
    api.include_router(fx_router)
    api.include_router(notifications_router)
    api.include_router(approvals_router)
    api.include_router(ai_router)
    api.include_router(ai_agent_router)
    api.include_router(mcp_router)  # P26C MCP server, tokens and admin
    api.include_router(export_router)
    api.include_router(imports_router)
    api.include_router(files_router)
    for r in (customers_router, pipeline_router, quotations_router, inventory_router, purchasing_router, receiving_router,
              logistics_router, comms_router, support_router, field_router, finance_router, hr_router, expenses_router,
              kpi_router, service_router, intel_router, supplier_intel_router, tracking_router, portal_router, marketing_router, connect_router,
              public_router, devices_router, location_router, help_router, search_router, activity_router, tasks_router, events_router, sync_router, geofence_router, custom_router,
              itinerary_router, activity_team_router):
        api.include_router(r)
    app.include_router(api)
    from app.core import idempotency
    app.middleware("http")(idempotency.middleware)  # inside the audit middleware, so replays are audited too
    app.middleware("http")(audit.request_middleware)
    app.middleware("http")(security_headers)
    app.add_middleware(
        CORSMiddleware,
        allow_credentials=False,  # bearer tokens only; no cookies, so other origins never ride a session
        allow_origins=config.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "Idempotent-Replay"],  # downloads keep the server's filename
    )
    return app
