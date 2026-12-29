"""O envio repetido ao criar: a mesma chave só vale para o mesmo conteúdo (ADR 12.1.0001).

O cadastro e a entrega mudam depois de criados, e o conteúdo do primeiro envio não fica guardado:
seria outra cópia do dado do cliente. Por isso só se compara o que ainda está na **primeira
versão**; o que já mudou volta como está.
"""

from restaurant_hub.features.delivery.application.errors import (
    CourierRequestReusedError,
    DeliveryRequestReusedError,
)
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery


def same_courier(stored: Courier, asked: Courier) -> Courier:
    """`stored`, novo ou repetido, se é o que este envio pediu.

    Raises:
        CourierRequestReusedError: a chave já serviu a outro nome ou telefone.
    """
    unchanged = stored.version == asked.version
    if unchanged and (stored.name, stored.phone) != (asked.name, asked.phone):
        raise CourierRequestReusedError
    return stored


def same_delivery(stored: Delivery, asked: Delivery) -> Delivery:
    """`stored`, nova ou repetida, se é a que este envio pediu; o instante é o do primeiro.

    Raises:
        DeliveryRequestReusedError: a chave já serviu a outro cliente, valor ou observação.
    """
    unchanged = stored.version == asked.version
    if unchanged and (stored.customer, stored.amount_due, stored.note) != (
        asked.customer,
        asked.amount_due,
        asked.note,
    ):
        raise DeliveryRequestReusedError
    return stored
