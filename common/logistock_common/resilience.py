"""Circuit breaker assíncrono (Nygard, 2018).

FECHADO --(failure_threshold falhas seguidas)--> ABERTO
ABERTO  --(passou reset_timeout)--> SEMI-ABERTO (deixa chamadas de teste passarem)
SEMI-ABERTO --sucesso--> FECHADO  |  --falha--> ABERTO
"""

import time
from collections.abc import Awaitable, Callable
from typing import ParamSpec, TypeVar

from prometheus_client import Gauge

from logistock_common.logging import get_logger

log = get_logger(__name__)
P = ParamSpec("P")
T = TypeVar("T")

CIRCUIT_STATE = Gauge(
    "circuit_breaker_state",
    "Estado do circuit breaker (0=fechado, 1=semi-aberto, 2=aberto)",
    ["name"],
    multiprocess_mode="max",
)


class CircuitOpenError(RuntimeError):
    """O circuito está aberto: a chamada nem foi tentada (fail fast)."""


class CircuitBreaker:
    CLOSED, HALF_OPEN, OPEN = 0, 1, 2

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 5,
        reset_timeout: float = 10.0,
        expected_exceptions: tuple[type[BaseException], ...] = (Exception,),
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self.expected_exceptions = expected_exceptions
        self.failures = 0
        self.opened_at = 0.0
        self._set_state(self.CLOSED)

    def _set_state(self, state: int) -> None:
        self.state = state
        CIRCUIT_STATE.labels(self.name).set(state)

    async def call(self, func: Callable[P, Awaitable[T]], *args: P.args, **kwargs: P.kwargs) -> T:
        if self.state != self.CLOSED:
            # SEMI-ABERTO deixa passar UMA chamada de teste; as concorrentes falham na hora
            if self.state == self.HALF_OPEN or (
                time.monotonic() - self.opened_at < self.reset_timeout
            ):
                raise CircuitOpenError(self.name)
            self._set_state(self.HALF_OPEN)
            log.info("circuit_half_open", circuit=self.name)
        try:
            result = await func(*args, **kwargs)
        except self.expected_exceptions:
            self._on_failure()
            raise
        except BaseException:
            if self.state == self.HALF_OPEN:  # teste cancelado: libera um novo teste
                self._set_state(self.OPEN)
            raise
        self._on_success()
        return result

    def _on_success(self) -> None:
        if self.state != self.CLOSED:
            log.info("circuit_closed", circuit=self.name)
        self.failures = 0
        self._set_state(self.CLOSED)

    def _on_failure(self) -> None:
        self.failures += 1
        if self.state == self.HALF_OPEN or self.failures >= self.failure_threshold:
            self.opened_at = time.monotonic()
            if self.state != self.OPEN:
                log.warning("circuit_open", circuit=self.name, failures=self.failures)
            self._set_state(self.OPEN)
