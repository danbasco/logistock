import uuid

from app.consumers.handlers import on_any_event
from logistock_common.events import new_event


async def publicar(sessionmaker, evento):
    async with sessionmaker() as session, session.begin():
        await on_any_event(session, evento)


async def test_registra_e_monta_linha_do_tempo(client, sessionmaker):
    pedido_id = str(uuid.uuid4())
    criado = new_event(
        "pedido.criado", {"pedido_id": pedido_id}, producer="order-service", correlation_id="c-1"
    )
    reservado = new_event(
        "estoque.reservado",
        {"pedido_id": pedido_id},
        producer="inventory-service",
        correlation_id="c-1",
    )
    for evento in (criado, reservado, criado):  # o repetido é ignorado
        await publicar(sessionmaker, evento)

    linha = (await client.get(f"/auditoria/pedidos/{pedido_id}")).json()
    assert [e["event_type"] for e in linha] == ["pedido.criado", "estoque.reservado"]

    por_correlacao = await client.get("/auditoria/eventos", params={"correlation_id": "c-1"})
    assert len(por_correlacao.json()) == 2


async def test_pedido_sem_eventos_404(client):
    assert (await client.get(f"/auditoria/pedidos/{uuid.uuid4()}")).status_code == 404
