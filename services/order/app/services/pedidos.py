"""Regras de negócio de pedidos. Recebem a sessão e NÃO fazem commit."""

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ItemPedido, OutboxEvent, Pedido
from app.schemas.pedido import PedidoCreate
from logistock_common.events import new_event
from logistock_common.messaging import TransientError
from logistock_common.outbox import add_event

PRODUCER = "order-service"
# destino -> estados de origem permitidos
TRANSICOES = {
    "CONFIRMADO": {"PENDENTE"},
    "CANCELADO": {"PENDENTE"},
    "ENVIADO": {"CONFIRMADO"},
}
FINAIS = {"CANCELADO", "ENVIADO"}


class PedidoNaoEncontrado(Exception):
    pass


class EventoForaDeOrdem(TransientError):
    """Ex.: remessa.despachada chegou antes de remessa.criada -> o retry resolve."""


async def criar_pedido(
    session: AsyncSession, dados: PedidoCreate, idempotency_key: uuid.UUID
) -> Pedido:
    """Grava o pedido PENDENTE e agenda pedido.criado na MESMA transação (outbox)."""
    pedido = Pedido(
        id=uuid.uuid4(),
        idempotency_key=idempotency_key,
        cliente_id=dados.cliente_id,
        armazem_id=dados.armazem_id,
        status="PENDENTE",
        itens=[ItemPedido(sku=i.sku, quantidade=i.quantidade) for i in dados.itens],
    )
    session.add(pedido)
    add_event(
        session,
        OutboxEvent,
        new_event(
            "pedido.criado",
            {
                "pedido_id": str(pedido.id),
                "armazem_id": dados.armazem_id,
                "itens": [i.model_dump() for i in dados.itens],
            },
            producer=PRODUCER,
        ),
    )
    await session.flush()  # IntegrityError aqui = Idempotency-Key repetida
    return pedido


async def obter_pedido(session: AsyncSession, pedido_id: uuid.UUID) -> Pedido:
    pedido = await session.get(Pedido, pedido_id)
    if pedido is None:
        raise PedidoNaoEncontrado(str(pedido_id))
    return pedido


async def obter_por_chave(session: AsyncSession, idempotency_key: uuid.UUID) -> Pedido:
    stmt = select(Pedido).where(Pedido.idempotency_key == idempotency_key)
    return (await session.scalars(stmt)).one()


async def listar_pedidos(
    session: AsyncSession, *, status: str | None, limit: int, offset: int
) -> tuple[list[Pedido], int]:
    filtro = select(Pedido)
    if status:
        filtro = filtro.where(Pedido.status == status.upper())
    total = await session.scalar(select(func.count()).select_from(filtro.subquery()))
    stmt = filtro.order_by(Pedido.criado_em.desc()).limit(limit).offset(offset)
    return list(await session.scalars(stmt)), total or 0


async def transicionar(
    session: AsyncSession, pedido_id: uuid.UUID, destino: str, **extras
) -> datetime | None:
    """Máquina de estados com UPDATE condicional (mesmo padrão do Código 1).

    Retorna criado_em se transicionou; None se o evento era repetido ou irrelevante
    (pedido já no destino ou em estado final). Estado anterior inesperado -> retry.
    """
    linha = (
        await session.execute(
            update(Pedido)
            .where(Pedido.id == pedido_id, Pedido.status.in_(TRANSICOES[destino]))
            .values(status=destino, atualizado_em=func.now(), **extras)
            .returning(Pedido.criado_em)
            .execution_options(synchronize_session=False)
        )
    ).first()
    if linha:
        return linha.criado_em
    atual = await session.scalar(select(Pedido.status).where(Pedido.id == pedido_id))
    if atual is None or atual == destino or atual in FINAIS:
        return None
    raise EventoForaDeOrdem(f"pedido {pedido_id} em {atual}, evento pede {destino}")
