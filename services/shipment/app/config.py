from functools import lru_cache

from logistock_common.config import Settings


class ShipmentSettings(Settings):
    service_name: str = "shipment-service"
    # Adicione aqui configurações específicas do serviço.
    route_pool_workers: int = 2  # processos do ProcessPoolExecutor (cálculo de rotas)


@lru_cache
def get_settings() -> ShipmentSettings:
    return ShipmentSettings()


settings = get_settings()
