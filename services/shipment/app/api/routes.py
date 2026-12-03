"""Rotas REST do shipment-service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.deps import SessionDep
from app.schemas.remessa import RemessaRead
from app.services import remessas

remessas_router = APIRouter(prefix="/remessas", tags=["remessas"])


@remessas_router.get("", response_model=list[RemessaRead])
async def listar_remessas(
    session: SessionDep,
    pedido_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
):
    return await remessas.listar_remessas(session, pedido_id, limit)


@remessas_router.get("/{remessa_id}", response_model=RemessaRead)
async def obter_remessa(remessa_id: uuid.UUID, session: SessionDep):
    try:
        return await remessas.obter_remessa(session, remessa_id)
    except remessas.RemessaNaoEncontrada as exc:
        raise HTTPException(404, f"remessa {remessa_id} não encontrada") from exc


@remessas_router.post("/{remessa_id}/despachar", response_model=RemessaRead)
async def despachar_remessa(remessa_id: uuid.UUID, session: SessionDep):
    """CRIADA -> DESPACHADA. Publica remessa.despachada (baixa no estoque, pedido ENVIADO)."""
    try:
        remessa = await remessas.despachar(session, remessa_id)
    except remessas.RemessaNaoEncontrada as exc:
        raise HTTPException(404, f"remessa {remessa_id} não encontrada") from exc
    except remessas.TransicaoInvalida as exc:
        raise HTTPException(409, str(exc)) from exc
    await session.commit()
    return remessa


routers = [remessas_router]
