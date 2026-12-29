"""O registro do pedido na versão que quem decidiu viu, ou a recusa."""

from restaurant_hub.features.delivery.application.errors import (
    CourierNotFoundError,
    CourierVersionConflictError,
    DeliveryNotFoundError,
    DeliveryVersionConflictError,
)
from restaurant_hub.features.delivery.application.ports.out.courier_repository import (
    CourierRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    TenantId,
    UnitId,
)


def existing_courier(
    couriers: CourierRepository, tenant_id: TenantId, unit_id: UnitId, courier_id: CourierId
) -> Courier:
    """O entregador da unidade.

    Raises:
        CourierNotFoundError: não existe na unidade.
    """
    courier = couriers.find_by_id(tenant_id, unit_id, courier_id)
    if courier is None:
        raise CourierNotFoundError(courier_id)
    return courier


def courier_at_version(
    couriers: CourierRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    courier_id: CourierId,
    expected_version: int,
) -> Courier:
    """O entregador da unidade, se ainda está na versão esperada.

    Raises:
        CourierNotFoundError: não existe na unidade.
        CourierVersionConflictError: mudou desde então.
    """
    courier = existing_courier(couriers, tenant_id, unit_id, courier_id)
    if courier.version != expected_version:
        raise CourierVersionConflictError(expected_version, courier.version)
    return courier


def delivery_at_version(
    deliveries: DeliveryRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    delivery_id: DeliveryId,
    expected_version: int,
) -> Delivery:
    """A entrega da unidade, se ainda está na versão esperada.

    A versão é conferida outra vez na gravação (L-DE2), que pega a mudança que entrou entre uma e
    outra.

    Raises:
        DeliveryNotFoundError: não existe na unidade.
        DeliveryVersionConflictError: mudou desde então.
    """
    delivery = deliveries.find_by_id(tenant_id, unit_id, delivery_id)
    if delivery is None:
        raise DeliveryNotFoundError(delivery_id)
    if delivery.version != expected_version:
        raise DeliveryVersionConflictError(expected_version, delivery.version)
    return delivery
