from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Armazem
from app.schemas.armazem import ArmazemCreate
from app.services.erros import JaExiste, NaoEncontrado


async def criar_armazem(session: AsyncSession, dados: ArmazemCreate) -> Armazem:
    armazem = Armazem(**dados.model_dump())
    session.add(armazem)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise JaExiste(f"armazém {dados.codigo} já cadastrado") from exc
    return armazem


async def obter_armazem(session: AsyncSession, armazem_id: int) -> Armazem:
    armazem = await session.get(Armazem, armazem_id)
    if armazem is None:
        raise NaoEncontrado(f"armazém {armazem_id} não encontrado")
    return armazem


async def listar_armazens(session: AsyncSession) -> list[Armazem]:
    return list(await session.scalars(select(Armazem).order_by(Armazem.id)))
