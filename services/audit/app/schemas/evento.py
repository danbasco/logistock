import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class EventoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: uuid.UUID
    event_type: str
    producer: str
    correlation_id: str | None
    pedido_id: uuid.UUID | None
    occurred_at: datetime
    recebido_em: datetime
    payload: dict[str, Any]
