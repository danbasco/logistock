import asyncio
import uuid

from sqlalchemy import select

from app.consumers.handlers import on_pedido_criado
from app.models import OutboxEvent
from app.services import estoque
from logistock_common.events import new_event


async def dar_entrada(client, sku="SKU-0001", armazem_id=1, quantidade=10):
    body = {"tipo": "ENTRADA", "sku": sku, "armazem_id": armazem_id, "quantidade": quantidade}
    resposta = await client.post("/estoque/movimentacoes", json=body)
    assert resposta.status_code == 201, resposta.text


async def test_entrada_e_consulta(client):
    await dar_entrada(client, quantidade=10)
    await dar_entrada(client, quantidade=5)  # upsert soma
    saldo = (await client.get("/estoque/SKU-0001")).json()
    assert saldo["total_disponivel"] == 15
    assert saldo["armazens"] == [
        {"armazem_id": 1, "quantidade": 15, "reservado": 0, "disponivel": 15}
    ]


async def test_saida_maior_que_disponivel_retorna_409(client):
    await dar_entrada(client, quantidade=3)
    body = {"tipo": "SAIDA", "sku": "SKU-0001", "armazem_id": 1, "quantidade": 5}
    resposta = await client.post("/estoque/movimentacoes", json=body)
    assert resposta.status_code == 409
    assert resposta.json()["detail"]["itens_faltantes"][0]["disponivel"] == 3


async def test_transferencia(client):
    await dar_entrada(client, armazem_id=1, quantidade=10)
    body = {
        "tipo": "TRANSFERENCIA",
        "sku": "SKU-0001",
        "armazem_id": 1,
        "armazem_destino_id": 2,
        "quantidade": 4,
    }
    assert (await client.post("/estoque/movimentacoes", json=body)).status_code == 201
    saldo = (await client.get("/estoque/SKU-0001")).json()
    assert [a["quantidade"] for a in saldo["armazens"]] == [6, 4]


async def test_reservas_concorrentes_nunca_passam_do_estoque(client):
    """Seção 3.6 em miniatura: 50 reservas simultâneas disputando 10 unidades."""
    await dar_entrada(client, quantidade=10)
    body = {"sku": "SKU-0001", "armazem_id": 1, "quantidade": 1}
    respostas = await asyncio.gather(
        *(client.post("/estoque/reservas", json=body) for _ in range(50))
    )
    codigos = [r.status_code for r in respostas]
    assert codigos.count(201) == 10
    assert codigos.count(409) == 40
    saldo = (await client.get("/estoque/SKU-0001")).json()["armazens"][0]
    assert saldo == {"armazem_id": 1, "quantidade": 10, "reservado": 10, "disponivel": 0}


async def test_pedido_criado_reserva_tudo_ou_nada(client, sessionmaker):
    await dar_entrada(client, sku="SKU-0001", quantidade=5)
    await dar_entrada(client, sku="SKU-0002", quantidade=1)
    pedido_id = str(uuid.uuid4())
    evento = new_event(
        "pedido.criado",
        {
            "pedido_id": pedido_id,
            "armazem_id": 1,
            "itens": [{"sku": "SKU-0001", "quantidade": 2}, {"sku": "SKU-0002", "quantidade": 3}],
        },
        producer="teste",
    )

    async with sessionmaker() as session, session.begin():
        await on_pedido_criado(session, evento)

    async with sessionmaker() as session:
        outbox = (await session.scalars(select(OutboxEvent))).all()
        saldo_1 = (await estoque.consultar_saldo(session, "SKU-0001"))[0]
    assert [e.routing_key for e in outbox] == ["estoque.rejeitado"]
    assert outbox[0].envelope["payload"]["itens_faltantes"][0]["sku"] == "SKU-0002"
    assert saldo_1.reservado == 0  # a reserva parcial do SKU-0001 foi desfeita


async def test_pedido_criado_com_saldo_publica_reservado(client, sessionmaker):
    await dar_entrada(client, quantidade=5)
    evento = new_event(
        "pedido.criado",
        {
            "pedido_id": str(uuid.uuid4()),
            "armazem_id": 1,
            "itens": [{"sku": "SKU-0001", "quantidade": 2}],
        },
        producer="teste",
    )
    async with sessionmaker() as session, session.begin():
        await on_pedido_criado(session, evento)
    async with sessionmaker() as session:
        outbox = (await session.scalars(select(OutboxEvent))).all()
        saldo = (await estoque.consultar_saldo(session, "SKU-0001"))[0]
    assert [e.routing_key for e in outbox] == ["estoque.reservado"]
    assert outbox[0].envelope["correlation_id"] == evento.correlation_id
    assert (saldo.reservado, saldo.disponivel) == (2, 3)


async def test_compensacao_e_baixa_sao_idempotentes(client, sessionmaker):
    await dar_entrada(client, quantidade=10)
    pedido_id = uuid.uuid4()
    async with sessionmaker() as session, session.begin():
        await estoque.reservar_pedido(session, pedido_id, 1, [{"sku": "SKU-0001", "quantidade": 4}])

    for _ in range(2):  # remessa.falhou repetido: libera uma vez só
        async with sessionmaker() as session, session.begin():
            await estoque.liberar_pedido(session, pedido_id)
    async with sessionmaker() as session:
        saldo = (await estoque.consultar_saldo(session, "SKU-0001"))[0]
    assert (saldo.quantidade, saldo.reservado) == (10, 0)

    outro = uuid.uuid4()
    async with sessionmaker() as session, session.begin():
        await estoque.reservar_pedido(session, outro, 1, [{"sku": "SKU-0001", "quantidade": 3}])
    for _ in range(2):  # remessa.despachada repetido: baixa uma vez só
        async with sessionmaker() as session, session.begin():
            await estoque.baixar_pedido(session, outro)
    async with sessionmaker() as session:
        saldo = (await estoque.consultar_saldo(session, "SKU-0001"))[0]
    assert (saldo.quantidade, saldo.reservado) == (7, 0)
