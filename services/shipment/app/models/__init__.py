"""Modelos SQLAlchemy do shipment-service.

IMPORTANTE: importe aqui TODOS os modelos para o Alembic (autogenerate) enxergá-los.
"""

from app.models.infra import EventoProcessado, OutboxEvent
from app.models.remessa import Remessa
from logistock_common.db import Base

__all__ = ["Base", "EventoProcessado", "OutboxEvent", "Remessa"]
