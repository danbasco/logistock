"""Processo worker do inventory-service: consumidor de eventos + relay do outbox.

Executado com:  python -m app.worker
"""

from app.config import settings
from app.consumers.handlers import HANDLERS
from app.models import EventoProcessado, OutboxEvent
from logistock_common.db import Database
from logistock_common.messaging import Publisher, consumer_task
from logistock_common.outbox import outbox_relay_task
from logistock_common.worker import run_worker

db = Database(settings)
publisher = Publisher(settings)

TASKS = [
    consumer_task(
        settings,
        db,
        queue_name="inventory.events",
        handlers=HANDLERS,
        processed_model=EventoProcessado,
    ),
    outbox_relay_task(settings, db, publisher, OutboxEvent),
]


if __name__ == "__main__":
    run_worker(settings, TASKS)
