"""Rotas REST do product-service. Só traduz HTTP <-> regras de negócio."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.deps import SessionDep
from app.schemas.armazem import ArmazemCreate, ArmazemRead
from app.schemas.produto import ProdutoCreate, ProdutoPage, ProdutoRead
from app.services import armazens, produtos
from app.services.erros import JaExiste, NaoEncontrado

produtos_router = APIRouter(prefix="/produtos", tags=["produtos"])
armazens_router = APIRouter(prefix="/armazens", tags=["armazens"])


# ------------------------------------------------------------------ produtos
@produtos_router.post("", response_model=ProdutoRead, status_code=status.HTTP_201_CREATED)
async def criar_produto(body: ProdutoCreate, session: SessionDep):
    try:
        produto = await produtos.criar_produto(session, body)
    except JaExiste as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await session.commit()
    return produto


@produtos_router.get("", response_model=ProdutoPage)
async def listar_produtos(
    session: SessionDep,
    categoria: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    itens, total = await produtos.listar_produtos(
        session, categoria=categoria, limit=limit, offset=offset
    )
    return ProdutoPage(
        items=[ProdutoRead.model_validate(p) for p in itens],
        total=total,
        limit=limit,
        offset=offset,
    )


@produtos_router.get("/{sku}", response_model=ProdutoRead)
async def obter_produto(sku: str, session: SessionDep):
    try:
        return await produtos.obter_produto(session, sku)
    except NaoEncontrado as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


# ------------------------------------------------------------------ armazéns
@armazens_router.post("", response_model=ArmazemRead, status_code=status.HTTP_201_CREATED)
async def criar_armazem(body: ArmazemCreate, session: SessionDep):
    try:
        armazem = await armazens.criar_armazem(session, body)
    except JaExiste as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await session.commit()
    return armazem


@armazens_router.get("", response_model=list[ArmazemRead])
async def listar_armazens(session: SessionDep):
    return await armazens.listar_armazens(session)


@armazens_router.get("/{armazem_id}", response_model=ArmazemRead)
async def obter_armazem(armazem_id: int, session: SessionDep):
    try:
        return await armazens.obter_armazem(session, armazem_id)
    except NaoEncontrado as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


routers = [produtos_router, armazens_router]
