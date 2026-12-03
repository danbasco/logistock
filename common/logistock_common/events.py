"""Envelope padrão de todos os eventos do LogiStock."""

import uuid
from datetime import UTC, datetime
from typing import Any

import structlog
from pydantic import BaseModel, Field


class EventEnvelope(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    event_type: str  # também é a routing key no RabbitMQ (ex.: "pedido.criado")
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    correlation_id: str | None = None
    producer: str
    payload: dict[str, Any]


def new_event(
    event_type: str,
    payload: dict[str, Any],
    *,
    producer: str,
    correlation_id: str | None = None,
) -> EventEnvelope:
    """Cria um evento. Sem correlation_id explícito, herda o da requisição/evento atual."""
    if correlation_id is None:
        correlation_id = structlog.contextvars.get_contextvars().get("correlation_id")
    return EventEnvelope(
        event_type=event_type,
        payload=payload,
        producer=producer,
        correlation_id=correlation_id,
    )
