"""Métricas Prometheus e middleware de observabilidade.

Com UVICORN_WORKERS > 1 o entrypoint define PROMETHEUS_MULTIPROC_DIR e o /metrics
agrega as métricas de todos os processos worker do Uvicorn.
"""

import os
import time
import uuid

import structlog
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
    multiprocess,
)
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

HTTP_REQUESTS = Counter("http_requests_total", "Requisições HTTP", ["method", "route", "status"])
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Latência das requisições HTTP",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5, 10),
)
EVENTS_CONSUMED = Counter(
    "events_consumed_total", "Eventos consumidos", ["routing_key", "result"]
)  # result: ok | duplicate | retry | dead_letter
EVENTS_PUBLISHED = Counter("events_published_total", "Eventos publicados", ["routing_key"])
SAGA_DURATION = Histogram(
    "saga_duration_seconds",
    "Tempo entre pedido.criado e o desfecho (CONFIRMADO/CANCELADO)",
    ["outcome"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)

CORRELATION_HEADER = "x-correlation-id"
IGNORED_PATHS = {"/metrics", "/health", "/ready"}


async def metrics_endpoint(_: Request) -> Response:
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        data = generate_latest(registry)
    else:
        data = generate_latest()
    return Response(data, media_type=CONTENT_TYPE_LATEST)


class ObservabilityMiddleware:
    """Middleware ASGI puro (mais leve que BaseHTTPMiddleware).

    - lê ou gera o X-Correlation-ID, coloca nos logs e devolve na resposta;
    - mede latência e conta requisições pela rota *template* (/estoque/{sku}),
      nunca pelo path real, para não explodir a cardinalidade no Prometheus.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        correlation_id = headers.get(CORRELATION_HEADER.encode(), b"").decode() or str(uuid.uuid4())
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
        scope.setdefault("state", {})["correlation_id"] = correlation_id

        status_code = 500
        start = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message.setdefault("headers", [])
                message["headers"] = [
                    *message["headers"],
                    (CORRELATION_HEADER.encode(), correlation_id.encode()),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if scope.get("path") not in IGNORED_PATHS:
                route = getattr(scope.get("route"), "path", "__unmatched__")
                HTTP_REQUESTS.labels(scope["method"], route, str(status_code)).inc()
                HTTP_LATENCY.labels(scope["method"], route).observe(time.perf_counter() - start)
            structlog.contextvars.unbind_contextvars("correlation_id")
