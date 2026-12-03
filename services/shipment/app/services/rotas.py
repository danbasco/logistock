"""Cálculo de rota: tarefa CPU-bound executada num ProcessPoolExecutor.

Precisa ser função de módulo com argumentos simples (picklable): no Python 3.14
o Linux cria os processos filhos com "forkserver".
"""

import math
import random


def calcular_rota(pedido_id: str, n_pontos: int = 300) -> dict:
    """Vizinho mais próximo sobre pontos sintéticos de entrega (determinístico por pedido)."""
    rnd = random.Random(pedido_id)  # noqa: S311 - simulação, não criptografia
    # pontos na região metropolitana de Salvador
    pontos = [(rnd.uniform(-13.0, -12.8), rnd.uniform(-38.6, -38.3)) for _ in range(n_pontos)]
    atual, restantes, distancia = pontos[0], pontos[1:], 0.0
    while restantes:
        proximo = min(restantes, key=lambda p: math.dist(atual, p))
        distancia += math.dist(atual, proximo) * 111  # graus -> km (aproximação)
        restantes.remove(proximo)
        atual = proximo
    return {"paradas": n_pontos, "distancia_km": round(distancia, 2)}
