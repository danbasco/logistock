"""Handlers de eventos do order-service: avançam a máquina de estados do pedido."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import pedidos
from logistock_common.events import EventEnvelope
from logistock_common.metrics import SAGA_DURATION


async def _transicionar(
    session: AsyncSession, event: EventEnvelope, destino: str, **extras
) -> None:
    criado_em = await pedidos.transicionar(
        session, uuid.UUID(event.payload["pedido_id"]), destino, **extras
    )
    if criado_em and destino in ("CONFIRMADO", "CANCELADO"):
        # tempo PENDENTE -> desfecho: o "tempo médio medido" da Seção 3.8 do artigo
        SAGA_DURATION.labels(destino).observe((datetime.now(UTC) - criado_em).total_seconds())


async def on_estoque_rejeitado(session: AsyncSession, event: EventEnvelope) -> None:
    await _transicionar(
        session, event, "CANCELADO", motivo_cancelamento=event.payload.get("motivo")
    )


async def on_remessa_criada(session: AsyncSession, event: EventEnvelope) -> None:
    await _transicionar(
        session, event, "CONFIRMADO", remessa_id=uuid.UUID(event.payload["remessa_id"])
    )


async def on_remessa_despachada(session: AsyncSession, event: EventEnvelope) -> None:
    await _transicionar(session, event, "ENVIADO")


async def on_remessa_falhou(session: AsyncSession, event: EventEnvelope) -> None:
    await _transicionar(
        session, event, "CANCELADO", motivo_cancelamento=event.payload.get("motivo")
    )


HANDLERS = {
    "estoque.rejeitado": on_estoque_rejeitado,
    "remessa.criada": on_remessa_criada,
    "remessa.despachada": on_remessa_despachada,
    "remessa.falhou": on_remessa_falhou,
}
