import uuid

from sqlalchemy import select

from app.consumers.handlers import on_estoque_reservado
from app.models import OutboxEvent
from app.services.rotas import calcular_rota
from logistock_common.events import new_event


async def reservar(sessionmaker, pedido_id):
    evento = new_event(
        "estoque.reservado",
        {"pedido_id": pedido_id, "armazem_id": 1, "itens": [{"sku": "SKU-0001", "quantidade": 1}]},
        producer="teste",
    )
    async with sessionmaker() as session, session.begin():
        await on_estoque_reservado(session, evento)


async def outbox(sessionmaker):
    async with sessionmaker() as session:
        return [e.routing_key for e in await session.scalars(select(OutboxEvent))]


def test_rota_deterministica():
    assert calcular_rota("abc") == calcular_rota("abc")
    assert calcular_rota("abc")["paradas"] == 300


async def test_estoque_reservado_cria_uma_remessa(client, sessionmaker):
    pedido_id = str(uuid.uuid4())
    await reservar(sessionmaker, pedido_id)
    await reservar(sessionmaker, pedido_id)  # repetido: UNIQUE(pedido_id) segura
    lista = (await client.get("/remessas", params={"pedido_id": pedido_id})).json()
    assert len(lista) == 1 and lista[0]["status"] == "CRIADA"
    assert await outbox(sessionmaker) == ["remessa.criada"]


async def test_despachar(client, sessionmaker):
    await reservar(sessionmaker, str(uuid.uuid4()))
    remessa_id = (await client.get("/remessas")).json()[0]["id"]
    despachada = await client.post(f"/remessas/{remessa_id}/despachar")
    assert despachada.status_code == 200
    assert despachada.json()["status"] == "DESPACHADA"
    assert despachada.json()["codigo_rastreio"].startswith("LS")
    assert (await client.post(f"/remessas/{remessa_id}/despachar")).status_code == 409
    assert await outbox(sessionmaker) == ["remessa.criada", "remessa.despachada"]


async def test_remessa_inexistente_404(client):
    assert (await client.get(f"/remessas/{uuid.uuid4()}")).status_code == 404
