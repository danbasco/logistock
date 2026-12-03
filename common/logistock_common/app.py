"""Fábrica de aplicações FastAPI padronizada para todos os serviços."""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse

from logistock_common.config import Settings
from logistock_common.db import Database
from logistock_common.logging import configure_logging, get_logger
from logistock_common.metrics import ObservabilityMiddleware, metrics_endpoint

Hook = Callable[[FastAPI], Awaitable[None]]


def create_app(
    settings: Settings,
    *,
    docs_prefix: str,
    routers: Sequence[APIRouter] = (),
    on_startup: Sequence[Hook] = (),
    on_shutdown: Sequence[Hook] = (),
) -> FastAPI:
    """Cria a app com /health, /ready, /metrics e logs JSON.

    Cada APIRouter já declara o próprio prefixo (ex.: APIRouter(prefix="/estoque")).
    O Swagger fica em `{docs_prefix}/docs` (ex.: /estoque/docs) para que todos os
    serviços sejam acessados pelo mesmo NGINX sem colisão de rotas.
    `app.state.db` guarda o Database; hooks de startup podem pendurar Redis,
    publisher etc. em `app.state`.
    """
    configure_logging(settings.service_name, settings.log_level)
    log = get_logger(__name__)
    db = Database(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings
        app.state.db = db
        for hook in on_startup:
            await hook(app)
        log.info("startup")
        yield
        for hook in on_shutdown:
            await hook(app)
        await db.dispose()
        log.info("shutdown")

    app = FastAPI(
        title=f"LogiStock - {settings.service_name}",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=f"{docs_prefix}/docs",
        redoc_url=None,
        openapi_url=f"{docs_prefix}/openapi.json",
    )
    app.add_middleware(ObservabilityMiddleware)

    @app.get("/health", include_in_schema=False)
    async def health() -> dict[str, str]:
        """Liveness: o processo responde. Usado pelo healthcheck do Docker."""
        return {"status": "ok", "service": settings.service_name}

    @app.get("/ready", include_in_schema=False)
    async def ready() -> JSONResponse:
        """Readiness: PostgreSQL acessível."""
        try:
            await db.ping()
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"status": "unavailable", "detail": str(exc)}, status_code=503)
        return JSONResponse({"status": "ready"})

    app.add_route("/metrics", metrics_endpoint, include_in_schema=False)

    for router in routers:
        app.include_router(router)
    return app
