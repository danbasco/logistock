"""Ponto de entrada HTTP do order-service (uvicorn app.main:app)."""

from fastapi import FastAPI

from app.api.routes import routers
from app.clients.product import ProductClient
from app.config import settings
from logistock_common.app import create_app
from logistock_common.cache import redis_shutdown, redis_startup


async def product_startup(app: FastAPI) -> None:
    app.state.product = ProductClient(
        settings.product_service_url, settings.http_timeout_seconds, app.state.cache
    )


async def product_shutdown(app: FastAPI) -> None:
    await app.state.product.close()


app = create_app(
    settings,
    docs_prefix="/pedidos",
    routers=routers,
    on_startup=[redis_startup, product_startup],  # product usa o cache do redis_startup
    on_shutdown=[product_shutdown, redis_shutdown],
)
