"""Modelos SQLAlchemy do inventory-service.

IMPORTANTE: importe aqui TODOS os modelos para o Alembic (autogenerate) enxergá-los.
"""

from app.models.estoque import Movimentacao, Reserva, SaldoEstoque
from app.models.infra import EventoProcessado, OutboxEvent
from logistock_common.db import Base

__all__ = ["Base", "EventoProcessado", "Movimentacao", "OutboxEvent", "Reserva", "SaldoEstoque"]
