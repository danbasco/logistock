"""Popula dados de exemplo pelo gateway: armazém, produtos SKU-0001..N e estoque inicial.

Uso:  python scripts/seed.py --produtos 5 --quantidade 100000
Idempotente para armazém e produtos (409 = já existe); a ENTRADA de estoque soma.
"""

import argparse

import httpx


def criar(client: httpx.Client, rota: str, corpo: dict) -> dict | None:
    resposta = client.post(rota, json=corpo)
    if resposta.status_code == 409:
        return None
    resposta.raise_for_status()
    return resposta.json()


def main(base_url: str, n_produtos: int, quantidade: int) -> None:
    with httpx.Client(base_url=base_url, timeout=10) as client:
        criar(
            client,
            "/armazens",
            {
                "codigo": "CD-SSA",
                "nome": "CD Salvador",
                "cidade": "Salvador",
                "uf": "BA",
                "latitude": -12.97,
                "longitude": -38.50,
            },
        )
        armazem_id = next(
            a["id"] for a in client.get("/armazens").json() if a["codigo"] == "CD-SSA"
        )
        for i in range(1, n_produtos + 1):
            sku = f"SKU-{i:04d}"
            criar(client, "/produtos", {"sku": sku, "nome": f"Produto {i}", "categoria": "Geral"})
            criar(
                client,
                "/estoque/movimentacoes",
                {"tipo": "ENTRADA", "sku": sku, "armazem_id": armazem_id, "quantidade": quantidade},
            )
        print(f"armazém {armazem_id}: {n_produtos} produtos com +{quantidade} unidades cada")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--produtos", type=int, default=5)
    parser.add_argument("--quantidade", type=int, default=1000)
    args = parser.parse_args()
    main(args.url, args.produtos, args.quantidade)
