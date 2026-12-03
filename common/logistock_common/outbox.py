"""Transactional outbox: o evento é gravado na mesma transação da mudança de estado
e publicado depois por uma task do worker (relay)."""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, Index, String, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from logistock_common.config import Settings
from logistock_common.db import Database
from logistock_common.events import EventEnvelope
from logistock_common.logging import get_logger
from logistock_common.messaging import Publisher, WorkerTask

log = get_logger(__name__)


class OutboxMixin:
    """Use assim: class OutboxEvent(OutboxMixin, Base): __tablename__ = "outbox" """

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)  # = event_id
    routing_key: Mapped[str] = mapped_column(String(80))
    envelope: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # clock_timestamp() (e não now()) para ordenar eventos da mesma transação
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    publicado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @declared_attr.directive
    def __table_args__(cls) -> tuple:
        # índice parcial: o relay só procura linhas ainda não publicadas
        return (
            Index(
                f"ix_{cls.__tablename__}_pendentes",
                "criado_em",
                postgresql_where=text("publicado_em IS NULL"),
            ),
        )


def add_event(session: AsyncSession, model: type, envelope: EventEnvelope) -> None:
    """Agenda o evento. NÃO faz commit: quem chamou decide (estado + evento juntos)."""
    session.add(
        model(
            id=envelope.event_id,
            routing_key=envelope.event_type,
            envelope=envelope.model_dump(mode="json"),
        )
    )


def outbox_relay_task(
    settings: Settings, db: Database, publisher: Publisher, model: type
) -> WorkerTask:
    """Task do worker que publica o outbox. Pode rodar em várias réplicas:
    FOR UPDATE SKIP LOCKED impede que duas peguem a mesma linha."""

    async def outbox_relay(stop: asyncio.Event) -> None:
        while not stop.is_set():
            enviados = 0
            try:
                async with db.sessionmaker() as session, session.begin():
                    rows = (
                        (
                            await session.execute(
                                select(model)
                                .where(model.publicado_em.is_(None))
                                .order_by(model.criado_em)
                                .limit(settings.outbox_batch_size)
                                .with_for_update(skip_locked=True)
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for row in rows:
                        await publisher.publish(row.envelope)
                        row.publicado_em = datetime.now(UTC)
                    enviados = len(rows)
            except Exception:
                # Broker ou banco fora: as linhas continuam pendentes (rollback)
                # e serão reenviadas. Possíveis duplicatas são descartadas pelos
                # consumidores idempotentes.
                log.warning("outbox_relay_falhou", exc_info=True)
            if enviados:
                log.debug("outbox_publicado", quantidade=enviados)
            if enviados < settings.outbox_batch_size:
                try:
                    await asyncio.wait_for(
                        stop.wait(), timeout=settings.outbox_poll_interval_seconds
                    )
                except TimeoutError:
                    pass
        await publisher.close()

    return outbox_relay
