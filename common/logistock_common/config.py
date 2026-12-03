from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração comum. Cada serviço herda e acrescenta seus campos.

    Precedência: variável de ambiente > arquivo .env (no diretório atual) > default.
    Os defaults apontam para a infraestrutura do docker compose exposta no host,
    o que permite rodar um serviço fora do contêiner durante o desenvolvimento.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "logistock"
    environment: str = "dev"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout_seconds: float = 5.0

    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 5
    idempotency_ttl_seconds: int = 86_400

    rabbitmq_url: str = "amqp://logistock:logistock@localhost:5672/"
    events_exchange: str = "logistock.events"
    dlx_exchange: str = "logistock.dlx"
    consumer_prefetch: int = 20
    consumer_max_retries: int = 5
    outbox_poll_interval_seconds: float = 0.5
    outbox_batch_size: int = 100

    http_timeout_seconds: float = 2.0
    worker_metrics_port: int = 9000


@lru_cache
def get_settings() -> Settings:
    return Settings()
