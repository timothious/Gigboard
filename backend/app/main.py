import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core import ratelimit
from app.core.config import get_config
from app.core.db import engine
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, request_id_var
from app.core.migrations import migration_head
from app.jobs import create_scheduler
from app.modules.activity.router import router as activity_router
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.deps import current_auth
from app.modules.auth.router import protected as auth_protected
from app.modules.auth.router import public as auth_public
from app.modules.calendar.router import router as calendar_router
from app.modules.clients.router import router as clients_router
from app.modules.files.router import router as files_router
from app.modules.finance.router import router as finance_router
from app.modules.integrations import sync as integration_sync
from app.modules.integrations.router import public as integrations_public
from app.modules.integrations.router import router as integrations_router
from app.modules.leads.router import router as leads_router
from app.modules.projects.router import router as projects_router
from app.modules.proposals.router import router as proposals_router
from app.modules.reference.router import router as reference_router
from app.modules.reminders.router import router as reminders_router
from app.modules.search.router import router as search_router
from app.modules.settings.router import router as settings_router
from app.modules.system.router import router as system_router
from app.modules.tasks.router import router as tasks_router
from app.modules.time.router import router as time_router

log = logging.getLogger("app.request")
API_PREFIX = "/api/v1"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await integration_sync.reset_stuck()
    scheduler = create_scheduler()
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    cfg = get_config()
    configure_logging()
    app = FastAPI(
        title="Gigboard API",
        lifespan=lifespan,
        docs_url="/api/docs" if cfg.debug else None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json" if cfg.debug else None,
    )
    register_error_handlers(app)

    if cfg.allowed_origin:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[cfg.allowed_origin],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["Content-Type", "X-CSRF-Token", "If-Match"],
            expose_headers=["ETag", "Location"],
        )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id_var.set(request.headers.get("X-Request-ID") or uuid.uuid4().hex)
        started = time.perf_counter()
        client = request.client.host if request.client else "unknown"
        path = request.url.path
        if path.startswith(API_PREFIX) and not ratelimit.allow(client, request.method, path):
            response: Response = JSONResponse(
                {"error": {"code": "rate_limited", "message": "Too many requests. Wait a minute.",
                           "request_id": request_id_var.get(), "details": []}},
                status_code=429, headers={"Retry-After": str(ratelimit.WINDOW_SECONDS)},
            )  # fmt: skip
        else:
            response = await call_next(request)
        response.headers["X-Request-ID"] = request_id_var.get() or ""
        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value
        if not cfg.debug:  # Swagger UI needs CDN assets that this policy would block
            response.headers["Content-Security-Policy"] = "default-src 'self'"
        log.info(
            "%s %s -> %d (%.0f ms)",
            request.method, request.url.path, response.status_code,
            (time.perf_counter() - started) * 1000,
        )  # fmt: skip
        return response

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Liveness: the process is up."""
        return {"status": "ok"}

    @app.get("/ready")
    async def ready(response: Response) -> dict[str, str]:
        """Readiness: the database is reachable and migrated to the latest revision."""
        try:
            async with engine.connect() as conn:
                row = (await conn.execute(text("SELECT version_num FROM alembic_version"))).first()
            if row is None or row[0] != migration_head():
                raise RuntimeError("migrations pending")
        except Exception:
            response.status_code = 503
            return {"status": "not_ready"}
        return {"status": "ready"}

    app.include_router(auth_public, prefix=API_PREFIX)
    app.include_router(integrations_public, prefix=API_PREFIX)  # the OAuth redirect has no login cookie
    protected = [
        auth_protected, settings_router, reference_router, activity_router, files_router,
        clients_router, leads_router, proposals_router, projects_router, tasks_router, time_router,
        calendar_router, search_router, finance_router, analytics_router, integrations_router, system_router,
        reminders_router,
    ]  # fmt: skip
    for router in protected:
        app.include_router(router, prefix=API_PREFIX, dependencies=[Depends(current_auth)])
    return app


app = create_app()
