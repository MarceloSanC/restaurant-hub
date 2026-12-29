"""As saídas com as entregas das paradas, lidas de uma vez."""

from restaurant_hub.features.delivery.application.dtos.results import RunResult, to_run_result
from restaurant_hub.features.delivery.application.ports.out.delivery_repository import (
    DeliveryRepository,
)
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId


def run_results(
    deliveries: DeliveryRepository,
    tenant_id: TenantId,
    unit_id: UnitId,
    runs: tuple[DeliveryRun, ...],
) -> tuple[RunResult, ...]:
    """Projeta as saídas, na ordem recebida."""
    ids = {delivery_id for run in runs for delivery_id in run.delivery_ids}
    found = {d.id: d for d in deliveries.list_by_ids(tenant_id, unit_id, ids)}
    return tuple(to_run_result(run, found) for run in runs)


def run_result(deliveries: DeliveryRepository, run: DeliveryRun) -> RunResult:
    """Projeta uma saída."""
    (result,) = run_results(deliveries, run.tenant_id, run.unit_id, (run,))
    return result
