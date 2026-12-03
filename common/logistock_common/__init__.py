"""Pacote compartilhado do LogiStock.

Módulos prontos:
    config       -> Settings base (pydantic-settings)
    logging      -> logs JSON (structlog) com correlation_id
    metrics      -> métricas Prometheus + middleware ASGI
    db           -> engine/sessão SQLAlchemy assíncrona e Base declarativa
    app          -> fábrica create_app() usada por todos os serviços
    worker       -> run_worker() usado pelos processos consumidores

Módulos a implementar (especificação em docs/GUIA.md, Fase 2):
    events       -> envelope padrão dos eventos
    messaging    -> publisher/consumer aio-pika + retry + DLQ
    outbox       -> transactional outbox + relay (FOR UPDATE SKIP LOCKED)
    idempotency  -> Idempotency-Key (Redis) e tabela eventos_processados
    cache        -> cliente Redis com fallback quando o Redis cai
    resilience   -> timeout, retry (tenacity) e circuit breaker
"""
