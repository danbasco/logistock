"""Processo worker do shipment-service: consumidor de eventos + relay do outbox.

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

TASKS = [
    consumer_task(
        settings,
        db,
        queue_name="shipment.events",
        handlers=HANDLERS,
        processed_model=EventoProcessado,
    ),
    outbox_relay_task(settings, db, Publisher(settings), OutboxEvent),
]


if __name__ == "__main__":
    run_worker(settings, TASKS)
