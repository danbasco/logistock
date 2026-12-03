"""Chamada síncrona ao product-service com timeout + circuit breaker + cache."""

import httpx

from logistock_common.cache import CacheClient
from logistock_common.resilience import CircuitBreaker, CircuitOpenError


class ProductClient:
    def __init__(self, base_url: str, timeout: float, cache: CacheClient) -> None:
        self.cache = cache
        self.http = httpx.AsyncClient(base_url=base_url, timeout=timeout)
        self.breaker = CircuitBreaker(
            "product-service",
            failure_threshold=5,
            reset_timeout=10,
            expected_exceptions=(httpx.TransportError, httpx.HTTPStatusError),
        )

    async def _get(self, sku: str) -> httpx.Response:
        resposta = await self.http.get(f"/produtos/{sku}")
        if resposta.status_code >= 500:
            resposta.raise_for_status()  # 5xx conta como falha no breaker
        return resposta

    async def existe(self, sku: str) -> bool | None:
        """True/False; None = não deu para verificar (modo degradado: o pedido segue e
        o inventory rejeita SKU sem saldo de qualquer forma)."""
        if (em_cache := await self.cache.get_json(f"produto:{sku}")) is not None:
            return em_cache
        try:
            resposta = await self.breaker.call(self._get, sku)
        except (CircuitOpenError, httpx.TransportError, httpx.HTTPStatusError):
            return None
        existe = resposta.status_code == 200
        await self.cache.set_json(f"produto:{sku}", existe, ttl=60)
        return existe

    async def close(self) -> None:
        await self.http.aclose()
