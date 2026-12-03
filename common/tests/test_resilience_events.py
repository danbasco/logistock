import pytest

from logistock_common.events import EventEnvelope, new_event
from logistock_common.resilience import CircuitBreaker, CircuitOpenError


async def falha():
    raise ConnectionError("serviço fora")


async def ok():
    return "ok"


async def test_circuito_abre_depois_do_limite():
    cb = CircuitBreaker("teste", failure_threshold=3, reset_timeout=60)
    for _ in range(3):
        with pytest.raises(ConnectionError):
            await cb.call(falha)
    assert cb.state == CircuitBreaker.OPEN
    with pytest.raises(CircuitOpenError):  # nem tenta chamar
        await cb.call(ok)


async def test_circuito_fecha_apos_sucesso_no_semi_aberto():
    cb = CircuitBreaker("teste2", failure_threshold=1, reset_timeout=0)
    with pytest.raises(ConnectionError):
        await cb.call(falha)
    assert cb.state == CircuitBreaker.OPEN
    assert await cb.call(ok) == "ok"  # reset_timeout=0 -> semi-aberto -> sucesso
    assert cb.state == CircuitBreaker.CLOSED


def test_envelope_ida_e_volta():
    evento = new_event("pedido.criado", {"pedido_id": "abc"}, producer="teste")
    copia = EventEnvelope.model_validate_json(evento.model_dump_json())
    assert copia == evento
    assert copia.event_type == "pedido.criado"


async def test_semi_aberto_deixa_passar_so_um_teste():
    import asyncio

    cb = CircuitBreaker("teste3", failure_threshold=1, reset_timeout=0)
    with pytest.raises(ConnectionError):
        await cb.call(falha)
    liberar = asyncio.Event()

    async def lenta():
        await liberar.wait()
        return "ok"

    teste = asyncio.create_task(cb.call(lenta))
    await asyncio.sleep(0)  # a chamada de teste entra no semi-aberto
    with pytest.raises(CircuitOpenError):  # a concorrente é rejeitada
        await cb.call(ok)
    liberar.set()
    assert await teste == "ok" and cb.state == CircuitBreaker.CLOSED
