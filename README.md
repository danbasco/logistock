# LogiStock

Sistema distribuído de gerenciamento de estoque e logística em Python: microsserviços FastAPI,
RabbitMQ, PostgreSQL, Redis, NGINX, Prometheus e Grafana em Docker Compose.

## Subir

```powershell
Copy-Item .env.example .env        # troque as senhas
docker compose up -d --build --wait
python scripts\seed.py             # armazém + SKU-0001..0005 com estoque
```

Fluxo: `POST /pedidos` (header `Idempotency-Key`) → reserva atômica no estoque → remessa →
pedido `CONFIRMADO` (~1 s) → `POST /remessas/{id}/despachar` → pedido `ENVIADO` e baixa no estoque.

| Serviço | URL |
|---|---|
| Gateway (API) | http://localhost:8080 (Swagger em `/produtos/docs`, `/estoque/docs`, `/pedidos/docs`, `/remessas/docs`, `/auditoria/docs`) |
| RabbitMQ | http://localhost:15672 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |
| Locust | `docker compose --profile loadtest up -d locust` → http://localhost:8089 |

## Desenvolvimento

```powershell
py -3.14 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest tests                        # ponta a ponta + consistência (stack no ar)
ruff check . ; ruff format --check .
```