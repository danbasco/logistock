import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from logistock_common.db import Base


class Remessa(Base):
    """status: CRIADA | DESPACHADA"""

    __tablename__ = "remessas"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # UNIQUE: uma remessa por pedido, mesmo com estoque.reservado duplicado
    pedido_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    armazem_id: Mapped[int]
    transportadora: Mapped[str] = mapped_column(String(60))
    codigo_rastreio: Mapped[str | None] = mapped_column(String(40), unique=True)
    status: Mapped[str] = mapped_column(String(12), default="CRIADA")
    rota: Mapped[dict[str, Any]] = mapped_column(JSONB)
    distancia_km: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    previsao_entrega: Mapped[date]
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
