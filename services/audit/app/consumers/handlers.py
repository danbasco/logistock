"""Handler único do audit-service: registra qualquer evento (binding "#")."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import auditoria
from logistock_common.events import EventEnvelope


async def on_any_event(session: AsyncSession, event: EventEnvelope) -> None:
    await auditoria.registrar(session, event)
