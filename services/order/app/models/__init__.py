"""Modelos SQLAlchemy do order-service.

IMPORTANTE: importe aqui TODOS os modelos para o Alembic (autogenerate) enxergá-los.
"""

from app.models.infra import EventoProcessado, OutboxEvent
from app.models.pedido import ItemPedido, Pedido
from logistock_common.db import Base

__all__ = ["Base", "EventoProcessado", "ItemPedido", "OutboxEvent", "Pedido"]
