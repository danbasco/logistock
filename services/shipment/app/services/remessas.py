"""Regras de negócio de remessas. Recebem a sessão e NÃO fazem commit."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxEvent, Remessa
from logistock_common.events import new_event
from logistock_common.outbox import add_event

PRODUCER = "shipment-service"
TRANSPORTADORAS = ("Correios", "Jadlog", "Loggi", "Total Express")


class RemessaNaoEncontrada(Exception):
    pass


class TransicaoInvalida(Exception):
    pass


def escolher_transportadora(pedido_id: uuid.UUID) -> str:
    """Distribuição determinística entre as transportadoras."""
    return TRANSPORTADORAS[pedido_id.int % len(TRANSPORTADORAS)]


async def criar_remessa(
    session: AsyncSession, pedido_id: uuid.UUID, armazem_id: int, rota: dict
) -> Remessa | None:
    """Cria a remessa CRIADA e agenda remessa.criada. None se o pedido já tinha remessa."""
    distancia = Decimal(str(rota["distancia_km"]))
    previsao = date.today() + timedelta(days=2 + int(distancia // 500))
    remessa_id = (
        await session.execute(
            pg_insert(Remessa)
            .values(
                id=uuid.uuid4(),
                pedido_id=pedido_id,
                armazem_id=armazem_id,
                transportadora=escolher_transportadora(pedido_id),
                status="CRIADA",
                rota=rota,
                distancia_km=distancia,
                previsao_entrega=previsao,
            )
            .on_conflict_do_nothing(index_elements=[Remessa.pedido_id])
            .returning(Remessa.id)
        )
    ).scalar()
    if remessa_id is None:
        return None
    remessa = await session.get(Remessa, remessa_id)
    add_event(
        session,
        OutboxEvent,
        new_event(
            "remessa.criada",
            {
                "remessa_id": str(remessa.id),
                "pedido_id": str(pedido_id),
                "transportadora": remessa.transportadora,
                "previsao_entrega": previsao.isoformat(),
            },
            producer=PRODUCER,
        ),
    )
    return remessa


def registrar_falha(session: AsyncSession, pedido_id: uuid.UUID, motivo: str) -> None:
    """Compensação: inventory libera a reserva e order cancela o pedido."""
    add_event(
        session,
        OutboxEvent,
        new_event(
            "remessa.falhou", {"pedido_id": str(pedido_id), "motivo": motivo}, producer=PRODUCER
        ),
    )


async def despachar(session: AsyncSession, remessa_id: uuid.UUID) -> Remessa:
    """CRIADA -> DESPACHADA (UPDATE condicional) e agenda remessa.despachada."""
    codigo = f"LS{uuid.uuid4().hex[:11].upper()}BR"
    alterou = (
        await session.execute(
            update(Remessa)
            .where(Remessa.id == remessa_id, Remessa.status == "CRIADA")
            .values(status="DESPACHADA", codigo_rastreio=codigo)
            .execution_options(synchronize_session=False)
        )
    ).rowcount
    remessa = await obter_remessa(session, remessa_id)
    if not alterou:
        raise TransicaoInvalida(f"remessa {remessa_id} está {remessa.status}")
    await session.refresh(remessa)
    add_event(
        session,
        OutboxEvent,
        new_event(
            "remessa.despachada",
            {
                "remessa_id": str(remessa.id),
                "pedido_id": str(remessa.pedido_id),
                "codigo_rastreio": codigo,
            },
            producer=PRODUCER,
        ),
    )
    return remessa


async def obter_remessa(session: AsyncSession, remessa_id: uuid.UUID) -> Remessa:
    remessa = await session.get(Remessa, remessa_id)
    if remessa is None:
        raise RemessaNaoEncontrada(str(remessa_id))
    return remessa


async def listar_remessas(
    session: AsyncSession, pedido_id: uuid.UUID | None, limit: int
) -> list[Remessa]:
    stmt = select(Remessa).order_by(Remessa.criado_em.desc()).limit(limit)
    if pedido_id:
        stmt = stmt.where(Remessa.pedido_id == pedido_id)
    return list(await session.scalars(stmt))
