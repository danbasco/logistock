"""Modelos SQLAlchemy do audit-service.

IMPORTANTE: importe aqui TODOS os modelos para o Alembic (autogenerate) enxergá-los.
"""

from app.models.evento import EventoAuditoria
from logistock_common.db import Base

__all__ = ["Base", "EventoAuditoria"]
