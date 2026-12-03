import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from logistock_common.db import Base


class EventoAuditoria(Base):
    """Trilha imutável de todos os eventos. event_id como PK torna o insert idempotente."""

    __tablename__ = "eventos_auditoria"

    event_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(60))
    producer: Mapped[str] = mapped_column(String(60))
    correlation_id: Mapped[str | None] = mapped_column(String(64), index=True)
    pedido_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    recebido_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)

    __table_args__ = (Index("ix_eventos_auditoria_tipo_data", "event_type", "occurred_at"),)
