"""Handlers de eventos do shipment-service."""

import asyncio
import uuid
from concurrent.futures import ProcessPoolExecutor
from functools import cache

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services import remessas
from app.services.rotas import calcular_rota
from logistock_common.events import EventEnvelope
from logistock_common.logging import get_logger

log = get_logger(__name__)


@cache
def pool() -> ProcessPoolExecutor:
    # criado sob demanda: com "forkserver" os filhos reimportam este módulo,
    # e criar o pool no import geraria pools aninhados
    return ProcessPoolExecutor(max_workers=settings.route_pool_workers)


async def on_estoque_reservado(session: AsyncSession, event: EventEnvelope) -> None:
    pedido_id = uuid.UUID(event.payload["pedido_id"])
    loop = asyncio.get_running_loop()
    try:
        # CPU-bound fora do event loop (paralelismo real, sem o GIL)
        rota = await loop.run_in_executor(pool(), calcular_rota, str(pedido_id))
    except Exception as exc:  # falha permanente -> compensação da saga
        log.exception("calculo_rota_falhou")
        remessas.registrar_falha(session, pedido_id, f"ROTA_INDISPONIVEL: {exc}")
        return
    await remessas.criar_remessa(session, pedido_id, int(event.payload["armazem_id"]), rota)


HANDLERS = {"estoque.reservado": on_estoque_reservado}
