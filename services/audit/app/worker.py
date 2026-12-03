"""Processo worker do audit-service: consome TODOS os eventos (binding "#").

Executado com:  python -m app.worker
"""

from app.config import settings
from app.consumers.handlers import on_any_event
from logistock_common.db import Database
from logistock_common.messaging import consumer_task
from logistock_common.worker import run_worker

db = Database(settings)

# Sem outbox (não publica) e sem eventos_processados (event_id já é a PK).
TASKS = [
    consumer_task(
        settings,
        db,
        queue_name="audit.events",
        handlers={},
        bindings=["#"],
        fallback=on_any_event,
        processed_model=None,
    ),
]


if __name__ == "__main__":
    run_worker(settings, TASKS)
