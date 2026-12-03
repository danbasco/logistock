"""Ponto de entrada HTTP do shipment-service (uvicorn app.main:app)."""

from app.api.routes import routers
from app.config import settings
from logistock_common.app import create_app

app = create_app(settings, docs_prefix="/remessas", routers=routers)
