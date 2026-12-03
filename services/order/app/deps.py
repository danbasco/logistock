"""Dependências FastAPI do serviço."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.product import ProductClient
from logistock_common.idempotency import IdempotencyStore


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Uma sessão por requisição. Ao sair sem commit, o SQLAlchemy faz rollback."""
    async with request.app.state.db.sessionmaker() as session:
        yield session


def get_idempotency(request: Request) -> IdempotencyStore:
    return request.app.state.idempotency  # criado pelo hook redis_startup


def get_product_client(request: Request) -> ProductClient:
    return request.app.state.product


SessionDep = Annotated[AsyncSession, Depends(get_session)]
IdempotencyDep = Annotated[IdempotencyStore, Depends(get_idempotency)]
ProductDep = Annotated[ProductClient, Depends(get_product_client)]
