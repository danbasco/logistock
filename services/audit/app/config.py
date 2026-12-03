from functools import lru_cache

from logistock_common.config import Settings


class AuditSettings(Settings):
    service_name: str = "audit-service"
    # Adicione aqui configurações específicas do serviço.


@lru_cache
def get_settings() -> AuditSettings:
    return AuditSettings()


settings = get_settings()
