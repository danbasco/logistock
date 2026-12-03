"""Seção 3.6 do artigo: N reservas concorrentes disputando E unidades de um SKU.

Rode com 1 e com 3 réplicas:  docker compose up -d --scale inventory-service=3
"""

import asyncio
import os

import httpx

from tests.conftest import GATEWAY_URL

N = int(os.getenv("CONSISTENCIA_N", "500"))
E = int(os.getenv("CONSISTENCIA_E", "100"))


async def disparar(sku: str) -> list[httpx.Response]:
    limites = httpx.Limits(max_connections=200)
    async with httpx.AsyncClient(base_url=GATEWAY_URL, limits=limites, timeout=60) as client:
        corpo = {"sku": sku, "armazem_id": 1, "quantidade": 1}
        return await asyncio.gather(
            *(client.post("/estoque/reservas", json=corpo) for _ in range(N))
        )


def test_reservas_concorrentes_nunca_negativam(api, novo_sku):
    sku = novo_sku(E)
    respostas = asyncio.run(disparar(sku))

    aceitas = sum(r.status_code == 201 for r in respostas)
    rejeitadas = sum(r.status_code == 409 for r in respostas)
    replicas = {r.headers.get("x-upstream") for r in respostas}
    saldo = api.get(f"/estoque/{sku}").json()["armazens"][0]
    print(
        f"\nN={N} E={E} aceitas={aceitas} rejeitadas={rejeitadas} "
        f"replicas={len(replicas)} saldo={saldo}"
    )

    assert aceitas == E
    assert rejeitadas == N - E
    assert saldo["disponivel"] == 0 and saldo["reservado"] == E
