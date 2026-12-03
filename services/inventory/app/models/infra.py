"""Tabelas de infraestrutura de eventos (mesmo padrão em todo serviço com eventos)."""

from logistock_common.db import Base
from logistock_common.idempotency import ProcessedEventMixin
from logistock_common.outbox import OutboxMixin


class OutboxEvent(OutboxMixin, Base):
    __tablename__ = "outbox"


class EventoProcessado(ProcessedEventMixin, Base):
    __tablename__ = "eventos_processados"
