from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SKU_PATTERN = r"^[A-Z0-9-]{3,40}$"


class ProdutoCreate(BaseModel):
    sku: str = Field(pattern=SKU_PATTERN, examples=["SKU-0001"])
    nome: str = Field(min_length=2, max_length=200, examples=["Teclado mecânico"])
    descricao: str | None = None
    categoria: str | None = Field(default=None, max_length=80, examples=["Periféricos"])
    unidade: str = Field(default="UN", max_length=10)
    peso_kg: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)

    @field_validator("sku", mode="before")
    @classmethod
    def normalizar_sku(cls, valor: str) -> str:
        return valor.strip().upper() if isinstance(valor, str) else valor


class ProdutoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sku: str
    nome: str
    descricao: str | None
    # lido da property Produto.categoria_nome, exposto como "categoria"
    categoria: str | None = Field(validation_alias="categoria_nome")
    unidade: str
    peso_kg: Decimal | None
    ativo: bool
    criado_em: datetime


class ProdutoPage(BaseModel):
    items: list[ProdutoRead]
    total: int
    limit: int
    offset: int
