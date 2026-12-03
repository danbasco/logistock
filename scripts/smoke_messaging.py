"""Teste de fumaça da saga no inventory-service, sem o order-service.

Publica um pedido.criado "à mão" + uma mensagem inválida e escuta a resposta
(estoque.reservado ou estoque.rejeitado). A inválida deve aparecer em inventory.events.dlq.

Uso (com o compose rodando e o .venv ativo):
    python scripts/smoke_messaging.py --sku SKU-0001 --quantidade 2
"""

import argparse
import asyncio
import json
import os
import uuid

import aio_pika

from logistock_common.events import new_event

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://logistock:troque-rabbit@localhost:5672/")
EXCHANGE = "logistock.events"


async def main(sku: str, quantidade: int, armazem_id: int) -> None:
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    async with connection:
        channel = await connection.channel()
        exchange = await channel.declare_exchange(
            EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True
        )

        # fila temporária para "ouvir" as respostas do inventory
        respostas = await channel.declare_queue(exclusive=True, auto_delete=True)
        await respostas.bind(exchange, routing_key="estoque.*")

        evento = new_event(
            "pedido.criado",
            {
                "pedido_id": str(uuid.uuid4()),
                "armazem_id": armazem_id,
                "itens": [{"sku": sku, "quantidade": quantidade}],
            },
            producer="smoke-test",
            correlation_id=f"smoke-{uuid.uuid4().hex[:8]}",
        )
        await exchange.publish(
            aio_pika.Message(evento.model_dump_json().encode(), content_type="application/json"),
            routing_key="pedido.criado",
        )
        print(f"-> publicado pedido.criado (correlation_id={evento.correlation_id})")

        await exchange.publish(aio_pika.Message(b"isto nao e json"), routing_key="pedido.criado")
        print("-> publicada mensagem INVÁLIDA (deve ir para inventory.events.dlq)")

        try:
            async with asyncio.timeout(15):
                async with respostas.iterator() as fila:
                    async for mensagem in fila:
                        async with mensagem.process():
                            corpo = json.loads(mensagem.body)
                            if corpo.get("correlation_id") == evento.correlation_id:
                                print(f"<- {corpo['event_type']}: {json.dumps(corpo['payload'])}")
                                return
        except TimeoutError:
            print("!! nenhuma resposta em 15 s: o inventory-worker está rodando?")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sku", default="SKU-0001")
    parser.add_argument("--quantidade", type=int, default=1)
    parser.add_argument("--armazem", type=int, default=1)
    args = parser.parse_args()
    asyncio.run(main(args.sku, args.quantidade, args.armazem))
