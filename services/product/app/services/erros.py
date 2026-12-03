"""Exceções de domínio: a camada services/ não conhece HTTP."""


class ErroDominio(Exception):
    """Base de todas as regras de negócio violadas."""


class JaExiste(ErroDominio):
    """Viola unicidade (vira HTTP 409)."""


class NaoEncontrado(ErroDominio):
    """Recurso inexistente (vira HTTP 404)."""
