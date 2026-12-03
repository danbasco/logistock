import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

SKU_PATTERN = r"^[A-Z0-9-]{3,40}$"


class ItemPedidoIn(BaseModel):
    sku: str = Field(pattern=SKU_PATTERN, examples=["SKU-0001"])
    quantidade: int = Field(gt=0, le=10_000, examples=[2])

    @field_validator("sku", mode="before")
    @classmethod
    def normalizar_sku(cls, valor: str) -> str:
        return valor.strip().upper() if isinstance(valor, str) else valor


class PedidoCreate(BaseModel):
    cliente_id: str = Field(min_length=1, max_length=60, examples=["cli-1"])
    armazem_id: int = Field(gt=0, examples=[1])
    itens: list[ItemPedidoIn] = Field(min_length=1, max_length=100)


class PedidoAceito(BaseModel):
    pedido_id: uuid.UUID
    status: str


class ItemPedidoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sku: str
    quantidade: int


class PedidoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cliente_id: str
    armazem_id: int
    status: str
    motivo_cancelamento: str | None
    remessa_id: uuid.UUID | None
    criado_em: datetime
    atualizado_em: datetime
    itens: list[ItemPedidoRead]


class PedidoPage(BaseModel):
    items: list[PedidoRead]
    total: int
    limit: int
    offset: int
