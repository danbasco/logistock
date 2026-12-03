import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from logistock_common.db import Base


class Pedido(Base):
    """Pedido de saída. status: PENDENTE | CONFIRMADO | CANCELADO | ENVIADO."""

    __tablename__ = "pedidos"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # UNIQUE: garantia de idempotência mesmo com o Redis fora
    idempotency_key: Mapped[uuid.UUID] = mapped_column(unique=True)
    cliente_id: Mapped[str] = mapped_column(String(60))
    armazem_id: Mapped[int]
    status: Mapped[str] = mapped_column(String(12), default="PENDENTE", index=True)
    motivo_cancelamento: Mapped[str | None] = mapped_column(Text)
    remessa_id: Mapped[uuid.UUID | None]
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    itens: Mapped[list["ItemPedido"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="ItemPedido.id"
    )


class ItemPedido(Base):
    __tablename__ = "itens_pedido"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    pedido_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pedidos.id", ondelete="CASCADE"), index=True
    )
    sku: Mapped[str] = mapped_column(String(40))
    quantidade: Mapped[int]

    __table_args__ = (CheckConstraint("quantidade > 0", name="quantidade_positiva"),)
