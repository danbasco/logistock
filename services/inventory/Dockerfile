# syntax=docker/dockerfile:1.7
# Imagem do inventory-service. Contexto de build = raiz do repositório
# (necessário para copiar o pacote compartilhado common/).

########## estágio 1: dependências ##########
FROM python:3.14-slim AS deps

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /src
# Copia só os requirements primeiro: a camada de pip fica em cache enquanto
# as dependências não mudarem, mesmo que o código mude.
COPY common/requirements.txt common/requirements.txt
COPY services/inventory/requirements.txt services/inventory/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r services/inventory/requirements.txt

COPY common/ common/
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-deps ./common

########## estágio 2: runtime ##########
FROM python:3.14-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    SERVICE_NAME=inventory-service

RUN useradd --create-home --uid 10001 app
COPY --from=deps /opt/venv /opt/venv

COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
# sed remove CRLF caso o arquivo tenha sido salvo no Windows
RUN sed -i 's/\r$//' /usr/local/bin/entrypoint.sh && chmod +x /usr/local/bin/entrypoint.sh

WORKDIR /app
COPY --chown=app:app services/inventory/ /app/
USER app

EXPOSE 8000 9000
ENTRYPOINT ["entrypoint.sh"]
# UVICORN_WORKERS controla os processos por contêiner (paralelismo além do GIL).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-1} --proxy-headers --forwarded-allow-ips '*' --timeout-graceful-shutdown 10 --no-access-log"]
