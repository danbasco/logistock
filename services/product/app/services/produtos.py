"""Regras de negócio de produtos. Recebe a sessão, NÃO faz commit."""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Categoria, Produto
from app.schemas.produto import ProdutoCreate
from app.services.erros import JaExiste, NaoEncontrado


async def obter_ou_criar_categoria(session: AsyncSession, nome: str) -> Categoria:
    # INSERT ... ON CONFLICT DO NOTHING: seguro com requisições concorrentes
    await session.execute(pg_insert(Categoria).values(nome=nome).on_conflict_do_nothing())
    return (await session.execute(select(Categoria).where(Categoria.nome == nome))).scalar_one()


async def criar_produto(session: AsyncSession, dados: ProdutoCreate) -> Produto:
    if await session.get(Produto, dados.sku) is not None:
        raise JaExiste(f"SKU {dados.sku} já cadastrado")
    produto = Produto(**dados.model_dump(exclude={"categoria"}))
    if dados.categoria:
        produto.categoria = await obter_ou_criar_categoria(session, dados.categoria)
    session.add(produto)
    try:
        await session.flush()  # envia o INSERT agora para detectar a violação de PK
    except IntegrityError as exc:  # corrida: outro request criou o mesmo SKU
        raise JaExiste(f"SKU {dados.sku} já cadastrado") from exc
    await session.refresh(produto)  # carrega criado_em e a categoria
    return produto


async def obter_produto(session: AsyncSession, sku: str) -> Produto:
    produto = await session.get(Produto, sku.upper())
    if produto is None:
        raise NaoEncontrado(f"SKU {sku} não encontrado")
    return produto


async def listar_produtos(
    session: AsyncSession, *, categoria: str | None, limit: int, offset: int
) -> tuple[list[Produto], int]:
    filtro = select(Produto)
    if categoria:
        filtro = filtro.join(Produto.categoria).where(Categoria.nome == categoria)
    total = await session.scalar(select(func.count()).select_from(filtro.subquery()))
    itens = await session.scalars(filtro.order_by(Produto.sku).limit(limit).offset(offset))
    return list(itens), total or 0
