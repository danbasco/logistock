from functools import lru_cache

from logistock_common.config import Settings


class ProductSettings(Settings):
    service_name: str = "product-service"
    # Adicione aqui configurações específicas do serviço.


@lru_cache
def get_settings() -> ProductSettings:
    return ProductSettings()


settings = get_settings()
