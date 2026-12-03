"""RabbitMQ com aio-pika: topologia, publisher com confirmação e consumidor confiável."""

import asyncio
import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, datetime

import aio_pika
import structlog
from aio_pika import DeliveryMode, ExchangeType
from aio_pika.abc import (
    AbstractChannel,
    AbstractExchange,
    AbstractIncomingMessage,
    AbstractQueue,
    AbstractRobustConnection,
)
from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
    wait_fixed,
)

from logistock_common.config import Settings
from logistock_common.db import Database
from logistock_common.events import EventEnvelope
from logistock_common.idempotency import mark_processed
from logistock_common.logging import get_logger
from logistock_common.metrics import EVENTS_CONSUMED, EVENTS_PUBLISHED

log = get_logger(__name__)

Handler = Callable[[AsyncSession, EventEnvelope], Awaitable[None]]
WorkerTask = Callable[[asyncio.Event], Awaitable[None]]


class TransientError(Exception):
    """Levante nos handlers para pedir nova tentativa (ex.: evento fora de ordem)."""


# SQLSTATE de serialização e deadlock: vale a pena tentar de novo.
_RETRYABLE_SQLSTATES = {"40001", "40P01"}


def is_transient(exc: BaseException) -> bool:
    if isinstance(exc, TransientError | OperationalError | InterfaceError):
        return True
    if isinstance(exc, ConnectionError | TimeoutError | OSError):
        return True
    if isinstance(exc, DBAPIError):
        code = getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)
        return code in _RETRYABLE_SQLSTATES
    return False


# --------------------------------------------------------------------------- conexão
async def connect(settings: Settings, attempts: int = 30) -> AbstractRobustConnection:
    """connect_robust reconecta sozinho depois que o broker volta. Aqui só esperamos
    o broker na PRIMEIRA conexão (útil quando o worker sobe antes do RabbitMQ)."""
    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(attempts), wait=wait_fixed(2), reraise=True
    ):
        with attempt:
            return await aio_pika.connect_robust(
                settings.rabbitmq_url,
                client_properties={"connection_name": settings.service_name},
            )
    raise RuntimeError("inalcançável")


async def declare_exchanges(
    channel: AbstractChannel, settings: Settings
) -> tuple[AbstractExchange, AbstractExchange]:
    events = await channel.declare_exchange(
        settings.events_exchange, ExchangeType.TOPIC, durable=True
    )
    dlx = await channel.declare_exchange(settings.dlx_exchange, ExchangeType.DIRECT, durable=True)
    return events, dlx


async def declare_queue(
    channel: AbstractChannel, settings: Settings, queue_name: str, bindings: Sequence[str]
) -> AbstractQueue:
    """Fila durável + DLQ. Mensagem rejeitada (requeue=False) vai para <fila>.dlq."""
    events, dlx = await declare_exchanges(channel, settings)
    dlq = await channel.declare_queue(f"{queue_name}.dlq", durable=True)
    await dlq.bind(dlx, routing_key=queue_name)
    queue = await channel.declare_queue(
        queue_name,
        durable=True,
        arguments={
            "x-dead-letter-exchange": settings.dlx_exchange,
            "x-dead-letter-routing-key": queue_name,
        },
    )
    for routing_key in bindings:
        await queue.bind(events, routing_key=routing_key)
    return queue


# --------------------------------------------------------------------------- publisher
class Publisher:
    """Publica envelopes no exchange de eventos. Conecta na primeira publicação.

    O canal usa publisher confirms: publish() só retorna depois que o broker
    confirmou a gravação da mensagem (persistente) - requisito do outbox.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._connection: AbstractRobustConnection | None = None
        self._exchange: AbstractExchange | None = None
        self._lock = asyncio.Lock()

    async def _ensure(self) -> AbstractExchange:
        async with self._lock:
            if self._exchange is None:
                self._connection = await connect(self.settings)
                channel = await self._connection.channel(publisher_confirms=True)
                self._exchange, _ = await declare_exchanges(channel, self.settings)
            return self._exchange

    async def publish(self, envelope: Mapping) -> None:
        exchange = await self._ensure()
        message = aio_pika.Message(
            body=json.dumps(envelope, default=str).encode(),
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
            message_id=str(envelope["event_id"]),
            correlation_id=envelope.get("correlation_id"),
            type=envelope["event_type"],
            timestamp=datetime.now(UTC),
        )
        await exchange.publish(message, routing_key=envelope["event_type"])
        EVENTS_PUBLISHED.labels(envelope["event_type"]).inc()

    async def close(self) -> None:
        if self._connection is not None:
            await self._connection.close()


# --------------------------------------------------------------------------- consumidor
def consumer_task(
    settings: Settings,
    db: Database,
    *,
    queue_name: str,
    handlers: Mapping[str, Handler],
    processed_model: type | None,
    bindings: Sequence[str] | None = None,
    fallback: Handler | None = None,
) -> WorkerTask:
    """Cria a task de consumo para run_worker().

    Para cada mensagem:
      1. valida o envelope (inválido -> DLQ, sem retry);
      2. abre UMA transação: mark_processed (duplicado -> ack) + handler(session, evento);
      3. falha transitória -> retry com recuo exponencial; esgotou -> DLQ;
      4. ack só DEPOIS do commit.
    """
    routing_keys = list(bindings) if bindings is not None else list(handlers)

    async def process(message: AbstractIncomingMessage) -> None:
        routing_key = message.routing_key or "?"
        try:
            event = EventEnvelope.model_validate_json(message.body)
        except ValidationError:
            log.error("evento_invalido", queue=queue_name, routing_key=routing_key)
            EVENTS_CONSUMED.labels(routing_key, "dead_letter").inc()
            await message.reject(requeue=False)
            return

        handler = handlers.get(event.event_type, fallback)
        structlog.contextvars.bind_contextvars(
            correlation_id=event.correlation_id,
            event_type=event.event_type,
            event_id=str(event.event_id),
        )
        try:
            if handler is None:
                log.info("evento_ignorado")
                await message.ack()
                EVENTS_CONSUMED.labels(routing_key, "ignored").inc()
                return
            processed = await handle_with_retry(event, handler, routing_key)
            await message.ack()
            result = "ok" if processed else "duplicate"
            EVENTS_CONSUMED.labels(routing_key, result).inc()
            log.info("evento_processado", result=result)
        except Exception:
            log.exception("evento_dead_letter")
            EVENTS_CONSUMED.labels(routing_key, "dead_letter").inc()
            await message.reject(requeue=False)
        finally:
            structlog.contextvars.unbind_contextvars("correlation_id", "event_type", "event_id")

    async def handle_with_retry(event: EventEnvelope, handler: Handler, routing_key: str) -> bool:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(settings.consumer_max_retries),
            wait=wait_exponential_jitter(initial=0.2, max=5),
            retry=retry_if_exception(is_transient),
            before_sleep=lambda _: EVENTS_CONSUMED.labels(routing_key, "retry").inc(),
            reraise=True,
        ):
            with attempt:
                async with db.sessionmaker() as session, session.begin():
                    if processed_model is not None and not await mark_processed(
                        session, processed_model, event.event_id, queue_name
                    ):
                        return False  # já processado: só confirma
                    await handler(session, event)
        return True

    async def run(stop: asyncio.Event) -> None:
        connection = await connect(settings)
        async with connection:
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=settings.consumer_prefetch)
            queue = await declare_queue(channel, settings, queue_name, routing_keys)
            tag = await queue.consume(process)
            log.info("consumidor_iniciado", queue=queue_name, bindings=routing_keys)
            await stop.wait()
            await queue.cancel(tag)

    run.__name__ = f"consumer[{queue_name}]"
    return run
