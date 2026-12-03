"""Handlers de eventos do inventory-service.

Assinatura: async def handler(session, event) -> None
- já roda DENTRO de uma transação aberta pelo consumer_task (não faça commit);
- o evento já foi marcado em eventos_processados (duplicatas não chegam aqui);
- novos eventos vão para o outbox com add_event (mesma transação).
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxEvent
from app.services import estoque
from logistock_common.events import EventEnvelope, new_event
from logistock_common.outbox import add_event

PRODUCER = "inventory-service"


def publicar(session: AsyncSession, event_type: str, payload: dict, origem: EventEnvelope):
    add_event(
        session,
        OutboxEvent,
        new_event(event_type, payload, producer=PRODUCER, correlation_id=origem.correlation_id),
    )


async def on_pedido_criado(session: AsyncSession, event: EventEnvelope) -> None:
    p = event.payload
    try:
        await estoque.reservar_pedido(
            session, uuid.UUID(p["pedido_id"]), int(p["armazem_id"]), p["itens"]
        )
    except estoque.EstoqueInsuficiente as exc:
        # Compensação: não há o que desfazer aqui; o order-service cancela o pedido.
        publicar(
            session,
            "estoque.rejeitado",
            {
                "pedido_id": p["pedido_id"],
                "motivo": "ESTOQUE_INSUFICIENTE",
                "itens_faltantes": exc.faltantes,
            },
            event,
        )
        return
    publicar(
        session,
        "estoque.reservado",
        {"pedido_id": p["pedido_id"], "armazem_id": p["armazem_id"], "itens": p["itens"]},
        event,
    )


async def on_remessa_despachada(session: AsyncSession, event: EventEnvelope) -> None:
    pedido_id = event.payload["pedido_id"]
    if await estoque.baixar_pedido(session, uuid.UUID(pedido_id)):
        publicar(session, "estoque.baixado", {"pedido_id": pedido_id}, event)


async def on_remessa_falhou(session: AsyncSession, event: EventEnvelope) -> None:
    pedido_id = event.payload["pedido_id"]
    if await estoque.liberar_pedido(session, uuid.UUID(pedido_id)):
        publicar(session, "estoque.liberado", {"pedido_id": pedido_id}, event)


# routing key -> handler. As chaves também viram os bindings da fila.
HANDLERS = {
    "pedido.criado": on_pedido_criado,
    "remessa.despachada": on_remessa_despachada,
    "remessa.falhou": on_remessa_falhou,
}
