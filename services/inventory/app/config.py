from functools import lru_cache

from logistock_common.config import Settings


class InventorySettings(Settings):
    service_name: str = "inventory-service"
    # Adicione aqui configurações específicas do serviço.


@lru_cache
def get_settings() -> InventorySettings:
    return InventorySettings()


settings = get_settings()
