"""Idempotência.

- Consumidores de eventos: tabela eventos_processados no PostgreSQL (garantia forte,
  gravada na MESMA transação do efeito do evento).
- HTTP (Idempotency-Key): Redis como via rápida. Se o Redis cair, os métodos devolvem
  valores "neutros" e a garantia passa a ser uma UNIQUE no banco do serviço.
"""

import json
import uuid
from datetime import datetime
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from logistock_common.logging import get_logger

log = get_logger(__name__)


class ProcessedEventMixin:
    """Use assim: class EventoProcessado(ProcessedEventMixin, Base): __tablename__ = ..."""

    event_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    consumidor: Mapped[str] = mapped_column(String(60), primary_key=True)
    processado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


async def mark_processed(
    session: AsyncSession, model: type, event_id: uuid.UUID, consumer: str
) -> bool:
    """Registra o evento como processado. Retorna False se ele JÁ tinha sido processado."""
    stmt = (
        pg_insert(model)
        .values(event_id=event_id, consumidor=consumer)
        .on_conflict_do_nothing()
        .returning(model.event_id)
    )
    return (await session.execute(stmt)).first() is not None


PROCESSING = "__processing__"


class IdempotencyStore:
    """Idempotency-Key HTTP no Redis (SET NX + TTL)."""

    def __init__(self, redis: Redis, ttl_seconds: int, prefix: str = "idem") -> None:
        self.redis = redis
        self.ttl = ttl_seconds
        self.prefix = prefix

    def _key(self, key: str) -> str:
        return f"{self.prefix}:{key}"

    async def lookup(self, key: str) -> dict[str, Any] | str | None:
        """Resposta já salva (dict), PROCESSING (em andamento) ou None (nova / Redis fora)."""
        try:
            value = await self.redis.get(self._key(key))
        except RedisError:
            log.warning("idempotency_redis_indisponivel", op="lookup")
            return None
        if value is None or value == PROCESSING:
            return value
        return json.loads(value)

    async def reserve(self, key: str) -> bool:
        """True se esta requisição ganhou a chave (ou se o Redis está fora: fail-open)."""
        try:
            return bool(await self.redis.set(self._key(key), PROCESSING, nx=True, ex=self.ttl))
        except RedisError:
            log.warning("idempotency_redis_indisponivel", op="reserve")
            return True

    async def save(self, key: str, response: dict[str, Any]) -> None:
        try:
            await self.redis.set(self._key(key), json.dumps(response, default=str), ex=self.ttl)
        except RedisError:
            log.warning("idempotency_redis_indisponivel", op="save")

    async def release(self, key: str) -> None:
        """Libera a chave quando a requisição falhou, permitindo nova tentativa."""
        try:
            await self.redis.delete(self._key(key))
        except RedisError:
            log.warning("idempotency_redis_indisponivel", op="release")
