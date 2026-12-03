PRODUTO = {"sku": "sku-0001", "nome": "Teclado mecânico", "categoria": "Periféricos"}


async def test_cria_e_busca_produto(client):
    criado = await client.post("/produtos", json=PRODUTO)
    assert criado.status_code == 201
    assert criado.json()["sku"] == "SKU-0001"  # normalizado para maiúsculas
    assert criado.json()["categoria"] == "Periféricos"

    lido = await client.get("/produtos/SKU-0001")
    assert lido.status_code == 200
    assert lido.json()["nome"] == "Teclado mecânico"


async def test_sku_duplicado_retorna_409(client):
    assert (await client.post("/produtos", json=PRODUTO)).status_code == 201
    assert (await client.post("/produtos", json=PRODUTO)).status_code == 409


async def test_sku_invalido_retorna_422(client):
    resposta = await client.post("/produtos", json={**PRODUTO, "sku": "x"})
    assert resposta.status_code == 422


async def test_produto_inexistente_retorna_404(client):
    assert (await client.get("/produtos/NAO-EXISTE")).status_code == 404


async def test_lista_paginada_e_filtrada(client):
    for i in range(3):
        await client.post("/produtos", json={**PRODUTO, "sku": f"SKU-000{i}"})
    await client.post("/produtos", json={"sku": "SKU-0100", "nome": "Cabo", "categoria": "Cabos"})

    pagina = (await client.get("/produtos", params={"limit": 2})).json()
    assert pagina["total"] == 4 and len(pagina["items"]) == 2

    cabos = (await client.get("/produtos", params={"categoria": "Cabos"})).json()
    assert [p["sku"] for p in cabos["items"]] == ["SKU-0100"]


async def test_armazem(client):
    body = {"codigo": "CD-SSA", "nome": "CD Salvador", "uf": "BA"}
    criado = await client.post("/armazens", json=body)
    assert criado.status_code == 201
    assert (await client.post("/armazens", json=body)).status_code == 409
    assert (await client.get(f"/armazens/{criado.json()['id']}")).json()["codigo"] == "CD-SSA"
