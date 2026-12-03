"""Modelos SQLAlchemy do product-service.

IMPORTANTE: importe aqui TODOS os modelos para o Alembic (autogenerate) enxergá-los.
"""

from app.models.catalogo import Armazem, Categoria, Produto
from logistock_common.db import Base

__all__ = ["Armazem", "Base", "Categoria", "Produto"]
