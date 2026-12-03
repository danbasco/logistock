"""Base dos processos *worker* (consumidores de eventos + relay do outbox)."""

import asyncio
import signal
from collections.abc import Awaitable, Callable, Sequence

from prometheus_client import start_http_server

from logistock_common.config import Settings
from logistock_common.logging import configure_logging, get_logger

WorkerTask = Callable[[asyncio.Event], Awaitable[None]]


def run_worker(settings: Settings, tasks: Sequence[WorkerTask]) -> None:
    """Executa as corrotinas `tasks` até receber SIGTERM/SIGINT (docker stop).

    Cada task recebe um asyncio.Event de parada e deve terminar quando ele for setado.
    Expõe /metrics na porta `worker_metrics_port` para o Prometheus.
    """
    configure_logging(settings.service_name, settings.log_level)
    log = get_logger(__name__)
    start_http_server(settings.worker_metrics_port)

    async def main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, stop.set)
            except NotImplementedError:  # Windows, fora do contêiner
                pass
        log.info("worker_started", tasks=[getattr(t, "__name__", repr(t)) for t in tasks])
        if tasks:
            await asyncio.gather(*(task(stop) for task in tasks))
        else:
            await stop.wait()
        log.info("worker_stopped")

    asyncio.run(main())
