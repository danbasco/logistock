import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from logistock_common.db import Base


class SaldoEstoque(Base):
    """Saldo de um SKU em um armazém. disponivel = quantidade - reservado."""

    __tablename__ = "saldo_estoque"

    sku: Mapped[str] = mapped_column(String(40), primary_key=True)
    armazem_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    quantidade: Mapped[int] = mapped_column(default=0, server_default="0")
    reservado: Mapped[int] = mapped_column(default=0, server_default="0")
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Defesa em profundidade: mesmo com um bug na aplicação, o banco recusa
    # saldo negativo ou reserva maior que o estoque.
    __table_args__ = (
        CheckConstraint("quantidade >= 0", name="quantidade_nao_negativa"),
        CheckConstraint("reservado >= 0", name="reservado_nao_negativo"),
        CheckConstraint("reservado <= quantidade", name="reservado_ate_quantidade"),
    )

    @property
    def disponivel(self) -> int:
        return self.quantidade - self.reservado


class Movimentacao(Base):
    """Histórico imutável: só INSERT, nunca UPDATE/DELETE."""

    __tablename__ = "movimentacoes"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    sku: Mapped[str] = mapped_column(String(40))
    armazem_id: Mapped[int]
    # ENTRADA | SAIDA | TRANSF_SAIDA | TRANSF_ENTRADA | BAIXA_PEDIDO
    tipo: Mapped[str] = mapped_column(String(20))
    quantidade: Mapped[int]
    pedido_id: Mapped[uuid.UUID | None]
    observacao: Mapped[str | None] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("quantidade > 0", name="quantidade_positiva"),
        Index("ix_movimentacoes_sku_armazem", "sku", "armazem_id", "criado_em"),
    )


class Reserva(Base):
    __tablename__ = "reservas"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    pedido_id: Mapped[uuid.UUID | None] = mapped_column(index=True)  # None = reserva avulsa
    sku: Mapped[str] = mapped_column(String(40))
    armazem_id: Mapped[int]
    quantidade: Mapped[int]
    status: Mapped[str] = mapped_column(String(12), default="ATIVA")  # ATIVA|BAIXADA|LIBERADA
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("pedido_id", "sku", "armazem_id", name="reserva_unica_por_item"),
        CheckConstraint("quantidade > 0", name="quantidade_positiva"),
    )
