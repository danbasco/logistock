"""Regras de negócio de estoque. Recebem a sessão e NÃO fazem commit."""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Movimentacao, Reserva, SaldoEstoque
from app.schemas.estoque import MovimentacaoCreate, ReservaCreate


# ------------------------------------------------------------------ erros de domínio
class EstoqueInsuficiente(Exception):
    def __init__(self, faltantes: list[dict]) -> None:
        self.faltantes = faltantes  # [{"sku", "solicitado", "disponivel"}]
        super().__init__(f"estoque insuficiente: {faltantes}")


class SaldoNaoEncontrado(Exception):
    pass


class ReservaNaoEncontrada(Exception):
    pass


# ------------------------------------------------------------------ primitivas atômicas
async def reservar(session: AsyncSession, sku: str, armazem_id: int, qtd: int) -> bool:
    """Código 1 do artigo. UPDATE condicional único: o bloqueio de linha do PostgreSQL
    serializa reservas concorrentes do mesmo SKU e o saldo nunca fica negativo."""
    disponivel = SaldoEstoque.quantidade - SaldoEstoque.reservado
    stmt = (
        update(SaldoEstoque)
        .where(
            SaldoEstoque.sku == sku,
            SaldoEstoque.armazem_id == armazem_id,
            disponivel >= qtd,
        )
        .values(reservado=SaldoEstoque.reservado + qtd)
        # sem isto o ORM tenta avaliar o WHERE em Python nos objetos da sessão
        .execution_options(synchronize_session=False)
    )
    resultado = await session.execute(stmt)
    return resultado.rowcount == 1  # False: estoque insuficiente


async def _disponivel(session: AsyncSession, sku: str, armazem_id: int) -> int:
    saldo = await session.get(SaldoEstoque, (sku, armazem_id))
    return saldo.disponivel if saldo else 0


async def entrada(
    session: AsyncSession,
    sku: str,
    armazem_id: int,
    qtd: int,
    *,
    tipo: str = "ENTRADA",
    observacao: str | None = None,
) -> None:
    """Upsert: cria o saldo na primeira entrada ou soma à quantidade existente."""
    stmt = pg_insert(SaldoEstoque).values(sku=sku, armazem_id=armazem_id, quantidade=qtd)
    stmt = stmt.on_conflict_do_update(
        index_elements=[SaldoEstoque.sku, SaldoEstoque.armazem_id],
        set_={
            "quantidade": SaldoEstoque.__table__.c.quantidade + stmt.excluded.quantidade,
            "atualizado_em": func.now(),
        },
    )
    await session.execute(stmt)
    session.add(
        Movimentacao(
            sku=sku, armazem_id=armazem_id, tipo=tipo, quantidade=qtd, observacao=observacao
        )
    )


async def saida(
    session: AsyncSession,
    sku: str,
    armazem_id: int,
    qtd: int,
    *,
    tipo: str = "SAIDA",
    observacao: str | None = None,
) -> None:
    """Saída manual: só retira o que está DISPONÍVEL (não consome reservas)."""
    stmt = (
        update(SaldoEstoque)
        .where(
            SaldoEstoque.sku == sku,
            SaldoEstoque.armazem_id == armazem_id,
            SaldoEstoque.quantidade - SaldoEstoque.reservado >= qtd,
        )
        .values(quantidade=SaldoEstoque.quantidade - qtd)
        .execution_options(synchronize_session=False)
    )
    if (await session.execute(stmt)).rowcount != 1:
        disponivel = await _disponivel(session, sku, armazem_id)
        raise EstoqueInsuficiente([{"sku": sku, "solicitado": qtd, "disponivel": disponivel}])
    session.add(
        Movimentacao(
            sku=sku, armazem_id=armazem_id, tipo=tipo, quantidade=qtd, observacao=observacao
        )
    )


async def movimentar(session: AsyncSession, dados: MovimentacaoCreate) -> None:
    if dados.tipo == "ENTRADA":
        await entrada(
            session, dados.sku, dados.armazem_id, dados.quantidade, observacao=dados.observacao
        )
    elif dados.tipo == "SAIDA":
        await saida(
            session, dados.sku, dados.armazem_id, dados.quantidade, observacao=dados.observacao
        )
    else:  # TRANSFERENCIA
        destino = dados.armazem_destino_id
        assert destino is not None  # garantido pelo schema
        # Trava as duas linhas SEMPRE na mesma ordem (menor armazém primeiro).
        # Transferências opostas simultâneas (A->B e B->A) não entram em deadlock.
        await session.execute(
            select(SaldoEstoque.sku)
            .where(
                SaldoEstoque.sku == dados.sku,
                SaldoEstoque.armazem_id.in_([dados.armazem_id, destino]),
            )
            .order_by(SaldoEstoque.armazem_id)
            .with_for_update()
        )
        await saida(
            session,
            dados.sku,
            dados.armazem_id,
            dados.quantidade,
            tipo="TRANSF_SAIDA",
            observacao=dados.observacao,
        )
        await entrada(
            session,
            dados.sku,
            destino,
            dados.quantidade,
            tipo="TRANSF_ENTRADA",
            observacao=dados.observacao,
        )


async def consultar_saldo(session: AsyncSession, sku: str) -> list[SaldoEstoque]:
    saldos = list(
        await session.scalars(
            select(SaldoEstoque).where(SaldoEstoque.sku == sku).order_by(SaldoEstoque.armazem_id)
        )
    )
    if not saldos:
        raise SaldoNaoEncontrado(sku)
    return saldos


async def listar_movimentacoes(
    session: AsyncSession, sku: str | None, armazem_id: int | None, limit: int
) -> list[Movimentacao]:
    stmt = select(Movimentacao).order_by(Movimentacao.id.desc()).limit(limit)
    if sku:
        stmt = stmt.where(Movimentacao.sku == sku.upper())
    if armazem_id:
        stmt = stmt.where(Movimentacao.armazem_id == armazem_id)
    return list(await session.scalars(stmt))


# ------------------------------------------------------------------ reservas
async def reservar_avulsa(session: AsyncSession, dados: ReservaCreate) -> Reserva:
    """POST /estoque/reservas - usado no teste de consistência (Seção 3.6)."""
    if not await reservar(session, dados.sku, dados.armazem_id, dados.quantidade):
        disponivel = await _disponivel(session, dados.sku, dados.armazem_id)
        raise EstoqueInsuficiente(
            [{"sku": dados.sku, "solicitado": dados.quantidade, "disponivel": disponivel}]
        )
    reserva = Reserva(sku=dados.sku, armazem_id=dados.armazem_id, quantidade=dados.quantidade)
    session.add(reserva)
    await session.flush()
    await session.refresh(reserva)
    return reserva


async def reservar_pedido(
    session: AsyncSession,
    pedido_id: uuid.UUID,
    armazem_id: int,
    itens: Iterable[Mapping],
) -> list[Reserva]:
    """Reserva TODOS os itens do pedido ou NENHUM.

    - soma itens repetidos do mesmo SKU;
    - processa em ordem de SKU (evita deadlock entre pedidos concorrentes);
    - roda dentro de um SAVEPOINT: se faltar qualquer item, desfaz as reservas parciais
      e levanta EstoqueInsuficiente (a transação externa continua válida).
    """
    por_sku: dict[str, int] = defaultdict(int)
    for item in itens:
        por_sku[str(item["sku"]).upper()] += int(item["quantidade"])

    async with session.begin_nested():
        faltantes = []
        for sku in sorted(por_sku):
            if not await reservar(session, sku, armazem_id, por_sku[sku]):
                faltantes.append(
                    {
                        "sku": sku,
                        "solicitado": por_sku[sku],
                        "disponivel": await _disponivel(session, sku, armazem_id),
                    }
                )
        if faltantes:
            raise EstoqueInsuficiente(faltantes)  # -> ROLLBACK TO SAVEPOINT

    reservas = [
        Reserva(pedido_id=pedido_id, sku=sku, armazem_id=armazem_id, quantidade=qtd)
        for sku, qtd in sorted(por_sku.items())
    ]
    session.add_all(reservas)
    await session.flush()
    return reservas


async def _reservas_ativas(session: AsyncSession, **filtro) -> list[Reserva]:
    stmt = (
        select(Reserva)
        .filter_by(status="ATIVA", **filtro)
        .order_by(Reserva.sku, Reserva.armazem_id)
        .with_for_update()
    )
    return list(await session.scalars(stmt))


async def _desfazer_reserva(session: AsyncSession, reserva: Reserva, *, baixar: bool) -> None:
    """baixar=True: o produto saiu (quantidade e reservado diminuem).
    baixar=False: reserva cancelada (só reservado diminui)."""
    valores = {"reservado": SaldoEstoque.reservado - reserva.quantidade}
    if baixar:
        valores["quantidade"] = SaldoEstoque.quantidade - reserva.quantidade
    await session.execute(
        update(SaldoEstoque)
        .where(SaldoEstoque.sku == reserva.sku, SaldoEstoque.armazem_id == reserva.armazem_id)
        .values(**valores)
        .execution_options(synchronize_session=False)
    )
    reserva.status = "BAIXADA" if baixar else "LIBERADA"
    if baixar:
        session.add(
            Movimentacao(
                sku=reserva.sku,
                armazem_id=reserva.armazem_id,
                tipo="BAIXA_PEDIDO",
                quantidade=reserva.quantidade,
                pedido_id=reserva.pedido_id,
            )
        )


async def baixar_pedido(session: AsyncSession, pedido_id: uuid.UUID) -> list[Reserva]:
    """remessa.despachada: converte as reservas ATIVAS do pedido em saída definitiva.
    Idempotente: reservas já BAIXADAS não são encontradas de novo."""
    reservas = await _reservas_ativas(session, pedido_id=pedido_id)
    for reserva in reservas:
        await _desfazer_reserva(session, reserva, baixar=True)
    return reservas


async def liberar_pedido(session: AsyncSession, pedido_id: uuid.UUID) -> list[Reserva]:
    """remessa.falhou: compensação da saga - devolve as unidades reservadas."""
    reservas = await _reservas_ativas(session, pedido_id=pedido_id)
    for reserva in reservas:
        await _desfazer_reserva(session, reserva, baixar=False)
    return reservas


async def liberar_reserva(session: AsyncSession, reserva_id: uuid.UUID) -> Reserva:
    reservas = await _reservas_ativas(session, id=reserva_id)
    if not reservas:
        raise ReservaNaoEncontrada(str(reserva_id))
    await _desfazer_reserva(session, reservas[0], baixar=False)
    return reservas[0]
