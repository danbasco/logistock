from functools import lru_cache

from logistock_common.config import Settings


class OrderSettings(Settings):
    service_name: str = "order-service"
    # Adicione aqui configurações específicas do serviço.
    product_service_url: str = "http://product-service:8000"


@lru_cache
def get_settings() -> OrderSettings:
    return OrderSettings()


settings = get_settings()
