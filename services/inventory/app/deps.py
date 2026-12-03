"""Dependências FastAPI do serviço."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from logistock_common.cache import CacheClient


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Uma sessão por requisição. Ao sair sem commit, o SQLAlchemy faz rollback."""
    async with request.app.state.db.sessionmaker() as session:
        yield session


def get_cache(request: Request) -> CacheClient:
    return request.app.state.cache  # criado pelo hook redis_startup


SessionDep = Annotated[AsyncSession, Depends(get_session)]
CacheDep = Annotated[CacheClient, Depends(get_cache)]
