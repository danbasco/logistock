#!/bin/sh
# Entrypoint comum a todas as imagens Python do LogiStock.
set -e

# 1) Vários workers do Uvicorn => métricas Prometheus em modo multiprocesso.
#    O diretório precisa estar vazio a cada início do contêiner.
if [ "${UVICORN_WORKERS:-1}" -gt 1 ]; then
    export PROMETHEUS_MULTIPROC_DIR="${PROMETHEUS_MULTIPROC_DIR:-/tmp/prometheus}"
    rm -rf "$PROMETHEUS_MULTIPROC_DIR"
    mkdir -p "$PROMETHEUS_MULTIPROC_DIR"
fi

# 2) Migrações. Só os contêineres de API rodam (RUN_MIGRATIONS=true).
#    O env.py do Alembic usa pg_advisory_lock, então várias réplicas
#    subindo juntas não aplicam a mesma migração duas vezes.
if [ "${RUN_MIGRATIONS:-false}" = "true" ]; then
    echo "[entrypoint] alembic upgrade head"
    alembic upgrade head
fi

exec "$@"
