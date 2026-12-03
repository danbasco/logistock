import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class RemessaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pedido_id: uuid.UUID
    armazem_id: int
    transportadora: str
    codigo_rastreio: str | None
    status: str
    rota: dict[str, Any]
    distancia_km: Decimal
    previsao_entrega: date
    criado_em: datetime
    atualizado_em: datetime
