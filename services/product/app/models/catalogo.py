from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from logistock_common.db import Base


class Categoria(Base):
    __tablename__ = "categorias"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(80), unique=True)


class Produto(Base):
    __tablename__ = "produtos"

    sku: Mapped[str] = mapped_column(String(40), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    descricao: Mapped[str | None] = mapped_column(Text)
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("categorias.id"))
    unidade: Mapped[str] = mapped_column(String(10), default="UN", server_default="UN")
    peso_kg: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    ativo: Mapped[bool] = mapped_column(default=True, server_default="true")
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # lazy="joined": carrega a categoria no mesmo SELECT. Em código assíncrono,
    # acesso "preguiçoso" a relacionamentos gera MissingGreenlet.
    categoria: Mapped[Categoria | None] = relationship(lazy="joined")

    __table_args__ = (CheckConstraint("peso_kg >= 0", name="peso_nao_negativo"),)

    @property
    def categoria_nome(self) -> str | None:
        return self.categoria.nome if self.categoria else None


class Armazem(Base):
    __tablename__ = "armazens"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    nome: Mapped[str] = mapped_column(String(120))
    cidade: Mapped[str | None] = mapped_column(String(80))
    uf: Mapped[str | None] = mapped_column(String(2))
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
