"""Fixtures dos testes ponta a ponta: rodam contra o gateway com o compose no ar."""

import os
import time
import uuid
from collections.abc import Callable

import httpx
import pytest

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://localhost:8080")


@pytest.fixture(scope="session")
def api():
    with httpx.Client(base_url=GATEWAY_URL, timeout=15) as client:
        try:
            client.get("/health").raise_for_status()
        except httpx.HTTPError:
            pytest.skip("gateway fora do ar: rode docker compose up -d --wait")
        yield client


@pytest.fixture
def novo_sku(api) -> Callable[[int], str]:
    """Cria um produto exclusivo do teste com `quantidade` unidades no armazém 1."""

    def criar(quantidade: int) -> str:
        sku = f"E2E-{uuid.uuid4().hex[:8].upper()}"
        api.post("/produtos", json={"sku": sku, "nome": "Produto E2E"}).raise_for_status()
        if quantidade:
            api.post(
                "/estoque/movimentacoes",
                json={"tipo": "ENTRADA", "sku": sku, "armazem_id": 1, "quantidade": quantidade},
            ).raise_for_status()
        return sku

    return criar


def esperar(condicao: Callable[[], object], timeout: float = 15, intervalo: float = 0.25):
    """Repete até a condição devolver algo verdadeiro (a saga é eventualmente consistente)."""
    fim = time.monotonic() + timeout
    while time.monotonic() < fim:
        if resultado := condicao():
            return resultado
        time.sleep(intervalo)
    raise AssertionError(f"condição não atingida em {timeout}s")
