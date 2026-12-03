"""Fixtures de teste (pytest + httpx + asgi-lifespan) contra um banco de TESTE.

Antes de rodar:  $env:TEST_DATABASE_URL = "postgresql+asyncpg://<user>:<senha>@localhost:5432/<db>_test"
"""

import os

import httpx
import pytest
from asgi_lifespan import LifespanManager

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
if TEST_DATABASE_URL:
    # precisa vir ANTES de importar a app (as Settings são lidas no import)
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL

from app.main import app  # noqa: E402
from logistock_common.db import Base  # noqa: E402


@pytest.fixture
async def client():
    if not TEST_DATABASE_URL:
        pytest.skip("defina TEST_DATABASE_URL para rodar os testes com banco")
    async with LifespanManager(app) as manager:
        # recria as tabelas a cada teste: isolamento total, sem depender de ordem
        async with app.state.db.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
def sessionmaker(client):
    """Fábrica de sessões do app (para testar services/ e consumers/ diretamente)."""
    return app.state.db.sessionmaker
