import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SKU_PATTERN = r"^[A-Z0-9-]{3,40}$"


class _ComSku(BaseModel):
    sku: str = Field(pattern=SKU_PATTERN, examples=["SKU-0001"])

    @field_validator("sku", mode="before")
    @classmethod
    def normalizar_sku(cls, valor: str) -> str:
        return valor.strip().upper() if isinstance(valor, str) else valor


# ------------------------------------------------------------------ saldo
class SaldoArmazem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    armazem_id: int
    quantidade: int
    reservado: int
    disponivel: int  # property do modelo SaldoEstoque


class SaldoRead(BaseModel):
    sku: str
    total_disponivel: int
    armazens: list[SaldoArmazem]


# ------------------------------------------------------------------ movimentações
class MovimentacaoCreate(_ComSku):
    tipo: Literal["ENTRADA", "SAIDA", "TRANSFERENCIA"]
    armazem_id: int = Field(gt=0, examples=[1])
    quantidade: int = Field(gt=0, examples=[100])
    armazem_destino_id: int | None = Field(default=None, gt=0)
    observacao: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validar_transferencia(self) -> Self:
        if self.tipo == "TRANSFERENCIA":
            if self.armazem_destino_id is None:
                raise ValueError("TRANSFERENCIA exige armazem_destino_id")
            if self.armazem_destino_id == self.armazem_id:
                raise ValueError("armazém de destino deve ser diferente da origem")
        elif self.armazem_destino_id is not None:
            raise ValueError("armazem_destino_id só é usado em TRANSFERENCIA")
        return self


class MovimentacaoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    armazem_id: int
    tipo: str
    quantidade: int
    pedido_id: uuid.UUID | None
    observacao: str | None
    criado_em: datetime


# ------------------------------------------------------------------ reservas
class ReservaCreate(_ComSku):
    armazem_id: int = Field(gt=0, examples=[1])
    quantidade: int = Field(gt=0, examples=[1])


class ReservaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pedido_id: uuid.UUID | None
    sku: str
    armazem_id: int
    quantidade: int
    status: str
    criado_em: datetime
