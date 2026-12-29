"""O registro do pedido na versão que quem decidiu viu, ou a recusa."""

from collections.abc import Collection

from restaurant_hub.features.delivery.application.dtos.commands import PlannedStop
from restaurant_hub.features.delivery.application.errors import (
    CourierNotFoundError,
    CourierVersionConflictError,
    DeliveryNotFoundError,
    DeliveryVersionConflictError,
    RunNotFoundError,
    RunVersionConflictError,
)
from restaurant_hub.features.delivery.application.ports.out.courier_repository import (
    CourierRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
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


def existing_deliveries(
    deliveries: DeliveryRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    delivery_ids: Collection[DeliveryId],
) -> dict[DeliveryId, Delivery]:
    """As entregas da unidade, por id; todas, ou a recusa.

    Raises:
        DeliveryNotFoundError: alguma não existe na unidade.
    """
    found = {d.id: d for d in deliveries.list_by_ids(tenant_id, unit_id, delivery_ids)}
    for delivery_id in delivery_ids:
        if delivery_id not in found:
            raise DeliveryNotFoundError(delivery_id)
    return found


def planned_deliveries(
    deliveries: DeliveryRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    stops: Collection[PlannedStop],
) -> dict[DeliveryId, Delivery]:
    """As entregas das paradas pedidas, se todas ainda estão na versão que a pessoa viu.

    Raises:
        DeliveryNotFoundError: alguma não existe na unidade.
        DeliveryVersionConflictError: alguma mudou desde então.
    """
    found = existing_deliveries(
        deliveries, tenant_id, unit_id, [stop.delivery_id for stop in stops]
    )
    for stop in stops:
        current = found[stop.delivery_id].version
        if current != stop.expected_version:
            raise DeliveryVersionConflictError(stop.expected_version, current)
    return found


def existing_run(
    runs: DeliveryRunRepository, tenant_id: TenantId, unit_id: UnitId, run_id: RunId
) -> DeliveryRun:
    """A saída da unidade.

    Raises:
        RunNotFoundError: não existe na unidade.
    """
    run = runs.find_by_id(tenant_id, unit_id, run_id)
    if run is None:
        raise RunNotFoundError(run_id)
    return run


def run_at_version(
    runs: DeliveryRunRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    run_id: RunId,
    expected_version: int,
) -> DeliveryRun:
    """A saída da unidade, se ainda está na versão esperada; a gravação confere outra vez.

    Raises:
        RunNotFoundError: não existe na unidade.
        RunVersionConflictError: mudou desde então.
    """
    run = existing_run(runs, tenant_id, unit_id, run_id)
    if run.version != expected_version:
        raise RunVersionConflictError(expected_version, run.version)
    return run
