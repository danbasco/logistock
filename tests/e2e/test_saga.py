"""Saga completa pelo gateway: order -> inventory -> shipment -> order, + audit."""

import uuid

from tests.conftest import esperar


def criar_pedido(api, sku, quantidade, chave=None, correlation_id=None):
    headers = {"Idempotency-Key": str(chave or uuid.uuid4())}
    if correlation_id:
        headers["X-Correlation-ID"] = correlation_id
    corpo = {
        "cliente_id": "cli-e2e",
        "armazem_id": 1,
        "itens": [{"sku": sku, "quantidade": quantidade}],
    }
    resposta = api.post("/pedidos", json=corpo, headers=headers)
    assert resposta.status_code == 202, resposta.text
    return resposta.json()["pedido_id"]


def esperar_status(api, pedido_id, status):
    return esperar(lambda: (p := api.get(f"/pedidos/{pedido_id}").json())["status"] == status and p)


def esperar_saldo(api, sku, **esperado):
    # GET /estoque tem cache de 5 s: mudanças feitas pelo worker aparecem com atraso
    def confere():
        saldo = api.get(f"/estoque/{sku}").json()["armazens"][0]
        return all(saldo[k] == v for k, v in esperado.items()) and saldo

    return esperar(confere)


def test_pedido_com_saldo_e_confirmado(api, novo_sku):
    sku = novo_sku(10)
    pedido = esperar_status(api, criar_pedido(api, sku, 3), "CONFIRMADO")
    assert pedido["remessa_id"] is not None
    esperar_saldo(api, sku, quantidade=10, reservado=3, disponivel=7)


def test_pedido_sem_saldo_e_cancelado(api, novo_sku):
    sku = novo_sku(1)
    pedido = esperar_status(api, criar_pedido(api, sku, 5), "CANCELADO")
    assert pedido["motivo_cancelamento"] == "ESTOQUE_INSUFICIENTE"
    esperar_saldo(api, sku, reservado=0, disponivel=1)


def test_despacho_envia_pedido_e_baixa_estoque(api, novo_sku):
    sku = novo_sku(10)
    pedido_id = criar_pedido(api, sku, 4)
    esperar_status(api, pedido_id, "CONFIRMADO")
    remessa = api.get("/remessas", params={"pedido_id": pedido_id}).json()[0]

    despacho = api.post(f"/remessas/{remessa['id']}/despachar")
    assert despacho.status_code == 200 and despacho.json()["codigo_rastreio"]

    esperar_status(api, pedido_id, "ENVIADO")
    esperar_saldo(api, sku, quantidade=6, reservado=0, disponivel=6)
    movimentos = api.get("/estoque/movimentacoes", params={"sku": sku}).json()
    assert {m["tipo"] for m in movimentos} == {"ENTRADA", "BAIXA_PEDIDO"}


def test_idempotency_key_nao_duplica_pedido(api, novo_sku):
    sku = novo_sku(10)
    chave = uuid.uuid4()
    assert criar_pedido(api, sku, 1, chave) == criar_pedido(api, sku, 1, chave)
    esperar_saldo(api, sku, reservado=1)  # uma única reserva


def test_sku_nao_cadastrado_retorna_422(api):
    corpo = {"cliente_id": "c", "armazem_id": 1, "itens": [{"sku": "NAO-EXISTE", "quantidade": 1}]}
    resposta = api.post("/pedidos", json=corpo, headers={"Idempotency-Key": str(uuid.uuid4())})
    assert resposta.status_code == 422


def test_auditoria_registra_a_saga_com_o_mesmo_correlation_id(api, novo_sku):
    correlation_id = f"e2e-{uuid.uuid4().hex[:8]}"
    pedido_id = criar_pedido(api, novo_sku(5), 1, correlation_id=correlation_id)
    esperar_status(api, pedido_id, "CONFIRMADO")

    def linha_completa():
        resposta = api.get(f"/auditoria/pedidos/{pedido_id}")
        eventos = resposta.json() if resposta.status_code == 200 else []
        return len(eventos) >= 3 and eventos

    eventos = esperar(linha_completa)
    assert [e["event_type"] for e in eventos] == [
        "pedido.criado",
        "estoque.reservado",
        "remessa.criada",
    ]
    assert {e["correlation_id"] for e in eventos} == {correlation_id}
