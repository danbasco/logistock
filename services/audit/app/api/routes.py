"""Rotas REST do audit-service (somente leitura)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.deps import SessionDep
from app.schemas.evento import EventoRead
from app.services import auditoria

auditoria_router = APIRouter(prefix="/auditoria", tags=["auditoria"])


@auditoria_router.get("/eventos", response_model=list[EventoRead])
async def listar_eventos(
    session: SessionDep,
    event_type: str | None = None,
    correlation_id: str | None = None,
    desde: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
):
    return await auditoria.listar_eventos(
        session, event_type=event_type, correlation_id=correlation_id, desde=desde, limit=limit
    )


@auditoria_router.get("/pedidos/{pedido_id}", response_model=list[EventoRead])
async def linha_do_tempo(pedido_id: uuid.UUID, session: SessionDep):
    """Sequência real dos eventos da saga de um pedido."""
    eventos = await auditoria.linha_do_tempo(session, pedido_id)
    if not eventos:
        raise HTTPException(404, f"nenhum evento para o pedido {pedido_id}")
    return eventos


routers = [auditoria_router]
