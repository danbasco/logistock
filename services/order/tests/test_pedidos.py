import uuid

import pytest
from sqlalchemy import select

from app.consumers.handlers import (
    on_estoque_rejeitado,
    on_remessa_criada,
    on_remessa_despachada,
)
from app.models import OutboxEvent
from app.services.pedidos import EventoForaDeOrdem
from logistock_common.events import new_event

PEDIDO = {"cliente_id": "cli-1", "armazem_id": 1, "itens": [{"sku": "sku-0001", "quantidade": 2}]}


async def criar(client, chave=None):
    headers = {"Idempotency-Key": str(chave or uuid.uuid4())}
    return await client.post("/pedidos", json=PEDIDO, headers=headers)


async def evento(sessionmaker, handler, event_type, payload):
    async with sessionmaker() as session, session.begin():
        await handler(session, new_event(event_type, payload, producer="teste"))


async def test_cria_pedido_pendente_e_agenda_evento(client, sessionmaker):
    resposta = await criar(client)
    assert resposta.status_code == 202
    corpo = resposta.json()
    assert corpo["status"] == "PENDENTE"
    assert resposta.headers["location"] == f"/pedidos/{corpo['pedido_id']}"

    pedido = (await client.get(f"/pedidos/{corpo['pedido_id']}")).json()
    assert pedido["itens"] == [{"sku": "SKU-0001", "quantidade": 2}]

    async with sessionmaker() as session:
        outbox = (await session.scalars(select(OutboxEvent))).all()
    assert [e.routing_key for e in outbox] == ["pedido.criado"]
    assert outbox[0].envelope["payload"]["pedido_id"] == corpo["pedido_id"]


async def test_mesma_idempotency_key_devolve_o_mesmo_pedido(client):
    chave = uuid.uuid4()
    primeiro = await criar(client, chave)
    segundo = await criar(client, chave)
    assert primeiro.json()["pedido_id"] == segundo.json()["pedido_id"]
    assert (await client.get("/pedidos")).json()["total"] == 1


async def test_sem_idempotency_key_retorna_422(client):
    assert (await client.post("/pedidos", json=PEDIDO)).status_code == 422


async def test_saga_confirma_e_envia(client, sessionmaker):
    pedido_id = (await criar(client)).json()["pedido_id"]
    remessa = {"pedido_id": pedido_id, "remessa_id": str(uuid.uuid4())}
    await evento(sessionmaker, on_remessa_criada, "remessa.criada", remessa)
    assert (await client.get(f"/pedidos/{pedido_id}")).json()["status"] == "CONFIRMADO"
    await evento(sessionmaker, on_remessa_despachada, "remessa.despachada", remessa)
    assert (await client.get(f"/pedidos/{pedido_id}")).json()["status"] == "ENVIADO"


async def test_estoque_rejeitado_cancela_e_ignora_repeticao(client, sessionmaker):
    pedido_id = (await criar(client)).json()["pedido_id"]
    payload = {"pedido_id": pedido_id, "motivo": "ESTOQUE_INSUFICIENTE"}
    await evento(sessionmaker, on_estoque_rejeitado, "estoque.rejeitado", payload)
    await evento(sessionmaker, on_estoque_rejeitado, "estoque.rejeitado", payload)  # sem erro
    pedido = (await client.get(f"/pedidos/{pedido_id}")).json()
    assert (pedido["status"], pedido["motivo_cancelamento"]) == (
        "CANCELADO",
        "ESTOQUE_INSUFICIENTE",
    )


async def test_evento_fora_de_ordem_pede_retry(client, sessionmaker):
    pedido_id = (await criar(client)).json()["pedido_id"]
    with pytest.raises(EventoForaDeOrdem):  # despachada antes de criada
        await evento(
            sessionmaker, on_remessa_despachada, "remessa.despachada", {"pedido_id": pedido_id}
        )
