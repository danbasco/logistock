"""Regras do audit-service. Recebem a sessão e NÃO fazem commit."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EventoAuditoria
from logistock_common.events import EventEnvelope


async def registrar(session: AsyncSession, event: EventEnvelope) -> None:
    pedido_id = event.payload.get("pedido_id")
    await session.execute(
        pg_insert(EventoAuditoria)
        .values(
            event_id=event.event_id,
            event_type=event.event_type,
            producer=event.producer,
            correlation_id=event.correlation_id,
            occurred_at=event.occurred_at,
            payload=event.payload,
            pedido_id=uuid.UUID(pedido_id) if pedido_id else None,
        )
        .on_conflict_do_nothing()  # evento repetido: já está na trilha
    )


async def listar_eventos(
    session: AsyncSession,
    *,
    event_type: str | None,
    correlation_id: str | None,
    desde: datetime | None,
    limit: int,
) -> list[EventoAuditoria]:
    stmt = select(EventoAuditoria).order_by(EventoAuditoria.occurred_at).limit(limit)
    if event_type:
        stmt = stmt.where(EventoAuditoria.event_type == event_type)
    if correlation_id:
        stmt = stmt.where(EventoAuditoria.correlation_id == correlation_id)
    if desde:
        stmt = stmt.where(EventoAuditoria.occurred_at >= desde)
    return list(await session.scalars(stmt))


async def linha_do_tempo(session: AsyncSession, pedido_id: uuid.UUID) -> list[EventoAuditoria]:
    stmt = (
        select(EventoAuditoria)
        .where(EventoAuditoria.pedido_id == pedido_id)
        .order_by(EventoAuditoria.occurred_at)
    )
    return list(await session.scalars(stmt))
