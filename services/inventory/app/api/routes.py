"""Rotas REST do inventory-service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.deps import CacheDep, SessionDep
from app.schemas.estoque import (
    MovimentacaoCreate,
    MovimentacaoRead,
    ReservaCreate,
    ReservaRead,
    SaldoArmazem,
    SaldoRead,
)
from app.services import estoque

estoque_router = APIRouter(prefix="/estoque", tags=["estoque"])


def cache_key(sku: str) -> str:
    return f"estoque:{sku.upper()}"


def conflito(exc: estoque.EstoqueInsuficiente) -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        {"mensagem": "estoque insuficiente", "itens_faltantes": exc.faltantes},
    )


# ATENÇÃO à ordem: rotas fixas (/movimentacoes, /reservas) ANTES de /{sku},
# senão "movimentacoes" seria interpretado como um SKU.


@estoque_router.post("/movimentacoes", status_code=status.HTTP_201_CREATED)
async def registrar_movimentacao(
    body: MovimentacaoCreate, session: SessionDep, cache: CacheDep
) -> dict:
    try:
        await estoque.movimentar(session, body)
    except estoque.EstoqueInsuficiente as exc:
        raise conflito(exc) from exc
    await session.commit()
    await cache.delete(cache_key(body.sku))  # invalida DEPOIS do commit
    return {"status": "registrada"}


@estoque_router.get("/movimentacoes", response_model=list[MovimentacaoRead])
async def listar_movimentacoes(
    session: SessionDep,
    sku: str | None = None,
    armazem_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    return await estoque.listar_movimentacoes(session, sku, armazem_id, limit)


@estoque_router.post("/reservas", response_model=ReservaRead, status_code=201)
async def criar_reserva(body: ReservaCreate, session: SessionDep, cache: CacheDep):
    try:
        reserva = await estoque.reservar_avulsa(session, body)
    except estoque.EstoqueInsuficiente as exc:
        raise conflito(exc) from exc
    await session.commit()
    await cache.delete(cache_key(body.sku))
    return reserva


@estoque_router.delete("/reservas/{reserva_id}", status_code=204)
async def liberar_reserva(reserva_id: uuid.UUID, session: SessionDep, cache: CacheDep):
    try:
        reserva = await estoque.liberar_reserva(session, reserva_id)
    except estoque.ReservaNaoEncontrada as exc:
        raise HTTPException(404, "reserva ativa não encontrada") from exc
    await session.commit()
    await cache.delete(cache_key(reserva.sku))
    return Response(status_code=204)


@estoque_router.get("/{sku}", response_model=SaldoRead)
async def consultar_saldo(sku: str, session: SessionDep, cache: CacheDep):
    """Leitura com cache (TTL curto). Redis fora -> lê direto do PostgreSQL."""
    if (em_cache := await cache.get_json(cache_key(sku))) is not None:
        return em_cache
    try:
        saldos = await estoque.consultar_saldo(session, sku.upper())
    except estoque.SaldoNaoEncontrado as exc:
        raise HTTPException(404, f"SKU {sku} sem saldo cadastrado") from exc
    resposta = SaldoRead(
        sku=sku.upper(),
        total_disponivel=sum(s.disponivel for s in saldos),
        armazens=[SaldoArmazem.model_validate(s) for s in saldos],
    )
    await cache.set_json(cache_key(sku), resposta.model_dump(mode="json"))
    return resposta


routers = [estoque_router]
