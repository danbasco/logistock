"""Cliente Redis tolerante a falhas + hooks de startup/shutdown para o create_app()."""

import json
from typing import Any

from fastapi import FastAPI
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError

from logistock_common.config import Settings
from logistock_common.idempotency import IdempotencyStore
from logistock_common.logging import get_logger
from logistock_common.resilience import CircuitBreaker, CircuitOpenError

log = get_logger(__name__)


def create_redis(settings: Settings) -> Redis:
    # Timeouts curtos e sem retentativa: com o Redis fora, a requisição deve
    # cair rápido no PostgreSQL em vez de esperar.
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_timeout=0.5,
        socket_connect_timeout=0.5,
        retry=Retry(NoBackoff(), retries=0),
    )


class GuardedRedis:
    """get/set/delete do Redis passando por um circuit breaker.

    Sem ele, com o Redis fora cada chamada tenta resolver o DNS de "redis"; as
    consultas presas lotam o thread pool do asyncio (o mesmo que o asyncpg usa para
    abrir conexões) e a API inteira trava. Com o circuito aberto a falha é imediata.
    """

    def __init__(self, redis: Redis, breaker: CircuitBreaker) -> None:
        self.redis = redis
        self.breaker = breaker

    async def _call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        try:
            return await self.breaker.call(getattr(self.redis, method), *args, **kwargs)
        except CircuitOpenError as exc:  # para os clientes, é só mais um erro do Redis
            raise RedisConnectionError("circuito do Redis aberto") from exc

    async def get(self, *args: Any, **kwargs: Any) -> Any:
        return await self._call("get", *args, **kwargs)

    async def set(self, *args: Any, **kwargs: Any) -> Any:
        return await self._call("set", *args, **kwargs)

    async def delete(self, *args: Any, **kwargs: Any) -> Any:
        return await self._call("delete", *args, **kwargs)


class CacheClient:
    """Cache JSON. Qualquer erro do Redis vira 'cache miss' (modo degradado)."""

    def __init__(self, redis: Redis | GuardedRedis, ttl_seconds: int) -> None:
        self.redis = redis
        self.ttl = ttl_seconds

    async def get_json(self, key: str) -> Any | None:
        try:
            value = await self.redis.get(key)
        except RedisError:
            log.warning("cache_indisponivel", op="get", key=key)
            return None
        return None if value is None else json.loads(value)

    async def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        try:
            await self.redis.set(key, json.dumps(value, default=str), ex=ttl or self.ttl)
        except RedisError:
            log.warning("cache_indisponivel", op="set", key=key)

    async def delete(self, *keys: str) -> None:
        if not keys:
            return
        try:
            await self.redis.delete(*keys)
        except RedisError:
            log.warning("cache_indisponivel", op="delete", keys=keys)


async def redis_startup(app: FastAPI) -> None:
    """Hook para create_app(on_startup=[redis_startup]).

    Disponibiliza app.state.redis, app.state.cache e app.state.idempotency.
    """
    settings: Settings = app.state.settings
    app.state.redis = create_redis(settings)
    guarded = GuardedRedis(
        app.state.redis,
        CircuitBreaker(
            "redis", failure_threshold=3, reset_timeout=5, expected_exceptions=(RedisError,)
        ),
    )
    app.state.cache = CacheClient(guarded, settings.cache_ttl_seconds)
    app.state.idempotency = IdempotencyStore(guarded, settings.idempotency_ttl_seconds)


async def redis_shutdown(app: FastAPI) -> None:
    await app.state.redis.aclose()
