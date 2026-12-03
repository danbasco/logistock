"""Rotas REST do order-service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError

from app.deps import IdempotencyDep, ProductDep, SessionDep
from app.schemas.pedido import PedidoAceito, PedidoCreate, PedidoPage, PedidoRead
from app.services import pedidos
from logistock_common.idempotency import PROCESSING

pedidos_router = APIRouter(prefix="/pedidos", tags=["pedidos"])


@pedidos_router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=PedidoAceito)
async def criar_pedido(
    body: PedidoCreate,
    response: Response,
    session: SessionDep,
    idem: IdempotencyDep,
    produtos: ProductDep,
    idempotency_key: Annotated[uuid.UUID, Header(description="UUID único por pedido")],
):
    """Aceita o pedido (202) e inicia a saga. Mesma Idempotency-Key -> mesma resposta."""
    chave = str(idempotency_key)
    anterior = await idem.lookup(chave)
    if isinstance(anterior, dict):
        response.headers["Location"] = f"/pedidos/{anterior['pedido_id']}"
        return anterior
    if anterior == PROCESSING or not await idem.reserve(chave):
        raise HTTPException(409, "requisição com esta Idempotency-Key em andamento")

    try:
        inexistentes = [i.sku for i in body.itens if await produtos.existe(i.sku) is False]
        if inexistentes:
            raise HTTPException(422, f"SKUs não cadastrados: {', '.join(inexistentes)}")
        try:
            pedido = await pedidos.criar_pedido(session, body, idempotency_key)
            await session.commit()
        except IntegrityError:  # chave repetida com o Redis fora: a UNIQUE garante
            await session.rollback()
            pedido = await pedidos.obter_por_chave(session, idempotency_key)
    except Exception:
        await idem.release(chave)
        raise

    resposta = {"pedido_id": str(pedido.id), "status": pedido.status}
    await idem.save(chave, resposta)
    response.headers["Location"] = f"/pedidos/{pedido.id}"
    return resposta


@pedidos_router.get("", response_model=PedidoPage)
async def listar_pedidos(
    session: SessionDep,
    status_pedido: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    itens, total = await pedidos.listar_pedidos(
        session, status=status_pedido, limit=limit, offset=offset
    )
    return PedidoPage(
        items=[PedidoRead.model_validate(p) for p in itens],
        total=total,
        limit=limit,
        offset=offset,
    )


@pedidos_router.get("/{pedido_id}", response_model=PedidoRead)
async def obter_pedido(pedido_id: uuid.UUID, session: SessionDep):
    try:
        return await pedidos.obter_pedido(session, pedido_id)
    except pedidos.PedidoNaoEncontrado as exc:
        raise HTTPException(404, f"pedido {pedido_id} não encontrado") from exc


routers = [pedidos_router]
