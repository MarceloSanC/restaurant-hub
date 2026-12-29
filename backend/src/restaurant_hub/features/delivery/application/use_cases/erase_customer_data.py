"""Use case: apagar o dado de cliente que venceu o prazo de guarda (ADR 12.1.0002).

**Sem ator e sem autorização, por exclusão registrada** (ADR 0.0.0020 §5, ADR 12.1.0002 §3): é uma
rotina do sistema, vale para todos os restaurantes, não devolve dado nenhum e não tem rota. Quem o
chama é só o comando de operação.
"""

from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.domain.value_objects.customer import (
    CUSTOMER_DATA_RETENTION,
)
from restaurant_hub.shared.application.ports.out.clock import Clock


class EraseCustomerDataUseCase:
    """Apaga cliente e observação das entregas mais velhas que o prazo; o resto fica."""

    def __init__(self, deliveries: DeliveryRepository, clock: Clock) -> None:
        self._deliveries = deliveries
        self._clock = clock

    def execute(self) -> int:
        """Quantas entregas perderam o dado; repetir devolve zero."""
        return self._deliveries.erase_customer_data(self._clock.now() - CUSTOMER_DATA_RETENTION)
