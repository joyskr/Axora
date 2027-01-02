from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.responses import JSONResponse

from .catalog.routes import router as catalog_router
from .commerce.balance import router as balance_router
from .commerce.subscriptions import router as subscriptions_router
from .config import Settings
from .db import EXPECTED_REVISION, build_engine
from .errors import install_errors
from .generation.history import router as history_router
from .identity.browser_sessions import BrowserSessions
from .identity.organizations import router
from .identity.rbac import RbacService
from .identity.rbac_routes import router as rbac_router
from .identity.registration import RegistrationService
from .identity.registration_routes import router as registration_router
from .identity.session_routes import router as session_router
from .media.routes import router as media_router
from .projects.routes import router as project_router
from .workspace.routes import router as workspace_router


def create_app(
    settings: Settings | None = None,
    *,
    registration: RegistrationService | None = None,
    browser_sessions: BrowserSessions | None = None,
    rbac: RbacService | None = None,
) -> FastAPI:
    config = settings if settings is not None else Settings()  # type: ignore[call-arg]
    engine = build_engine(config)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            engine.dispose()

    # Frozen repository OpenAPI is authoritative, not partially implemented docs.
    app = FastAPI(
        title="Axora business core",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.registration = registration
    app.state.browser_sessions = browser_sessions
    app.state.rbac = rbac
    install_errors(app)
    app.include_router(router)
    app.include_router(registration_router)
    app.include_router(session_router)
    app.include_router(rbac_router)
    app.include_router(project_router)
    app.include_router(media_router)
    app.include_router(workspace_router)
    app.include_router(catalog_router)
    app.include_router(history_router)
    app.include_router(balance_router)
    app.include_router(subscriptions_router)

    # Operational probes only; not customer API v1 operations.
    @app.get("/healthz", include_in_schema=False)
    def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readiness() -> JSONResponse:
        try:
            with engine.connect() as conn:
                version = int(conn.execute(text("SHOW server_version_num")).scalar_one())
                revision = conn.execute(
                    text("SELECT version_num FROM public.alembic_version")
                ).scalar_one()
            ready = 170000 <= version < 180000 and revision == EXPECTED_REVISION
        except SQLAlchemyError:
            ready = False
        return JSONResponse(
            {"status": "ready" if ready else "not_ready"},
            status_code=200 if ready else 503,
            headers={"Cache-Control": "no-store"},
        )

    return app
