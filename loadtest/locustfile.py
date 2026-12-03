"""Cenário de carga do LogiStock (Seção 3.4 do artigo).

Mistura configurável de leitura/escrita: por padrão 80% consultas de saldo e 20%
criação de pedidos. Os SKUs/armazém de teste são criados pelo seed
(ver docs/GUIA.md, Fase 5) e podem ser alterados por variáveis de ambiente.

Rodar sem interface (exemplo 100 usuários, 2 min, CSV para o artigo):
    locust -f loadtest/locustfile.py --host http://localhost:8080 \
           --headless -u 100 -r 20 -t 2m --csv loadtest/results/u100
"""

import os
import random
import uuid

from locust import HttpUser, between, task

SKUS = os.getenv("LOAD_SKUS", "SKU-0001,SKU-0002,SKU-0003,SKU-0004,SKU-0005").split(",")
ARMAZEM_ID = int(os.getenv("LOAD_ARMAZEM_ID", "1"))
WRITE_WEIGHT = int(os.getenv("LOAD_WRITE_WEIGHT", "2"))
READ_WEIGHT = int(os.getenv("LOAD_READ_WEIGHT", "8"))


class LogiStockUser(HttpUser):
    wait_time = between(0.1, 0.5)

    @task(READ_WEIGHT)
    def consultar_saldo(self) -> None:
        sku = random.choice(SKUS)
        self.client.get(f"/estoque/{sku}", name="/estoque/{sku}")

    @task(WRITE_WEIGHT)
    def criar_pedido(self) -> None:
        payload = {
            "cliente_id": f"cli-{random.randint(1, 1000)}",
            "armazem_id": ARMAZEM_ID,
            "itens": [{"sku": random.choice(SKUS), "quantidade": random.randint(1, 3)}],
        }
        with self.client.post(
            "/pedidos",
            json=payload,
            headers={"Idempotency-Key": str(uuid.uuid4())},
            name="/pedidos",
            catch_response=True,
        ) as response:
            if response.status_code == 202:
                response.success()
            else:
                response.failure(f"status {response.status_code}")
