"""Ponto de entrada HTTP do inventory-service (uvicorn app.main:app)."""

from app.api.routes import routers
from app.config import settings
from logistock_common.app import create_app
from logistock_common.cache import redis_shutdown, redis_startup

app = create_app(
    settings,
    docs_prefix="/estoque",
    routers=routers,
    on_startup=[redis_startup],  # app.state.cache / app.state.idempotency
    on_shutdown=[redis_shutdown],
)
