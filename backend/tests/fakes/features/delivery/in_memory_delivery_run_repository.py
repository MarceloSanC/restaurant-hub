"""Fake in-memory do `DeliveryRunRepository`, sob as mesmas leis L-RU* do adapter Postgres.

Recebe o fake das entregas: a gravação é uma só (L-RU2), e por isso tudo é conferido antes.
"""

from collections.abc import Callable, Sequence
from datetime import datetime

from restaurant_hub.features.delivery.application.errors import (
    DeliveryInOpenRunError,
    RunNotFoundError,
    RunVersionConflictError,
)
from restaurant_hub.features.delivery.application.ports.out.delivery_run_repository import (
    DeliveryRunRepository,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    RunId,
    TenantId,
    UnitId,
)
from tests.fakes.features.delivery.in_memory_delivery_repository import (
    InMemoryDeliveryRepository,
)


class InMemoryDeliveryRunRepository:
    """Saídas num dicionário por id."""

    def __init__(self, deliveries: InMemoryDeliveryRepository) -> None:
        self._deliveries = deliveries
        self._runs: dict[RunId, DeliveryRun] = {}

    def add(self, run: DeliveryRun, deliveries: Sequence[Delivery]) -> None:
        self._write(run, deliveries)

    def update(self, run: DeliveryRun, deliveries: Sequence[Delivery]) -> None:
        for delivery in deliveries:
            self._deliveries.check(delivery)
        stored = self.find_by_id(run.tenant_id, run.unit_id, run.id)
        if stored is None:
            raise RunNotFoundError(run.id)
        if stored.version != run.version - 1:
            raise RunVersionConflictError(run.version - 1, stored.version)
        self._write(run, deliveries)

    def close_delivery(
        self, delivery: Delivery, settle: Callable[[DeliveryRun], DeliveryRun]
    ) -> None:
        self._deliveries.check(delivery)
        holding = [r for r in self._open_runs() if delivery.id in r.delivery_ids]
        settled = [settle(run) for run in holding]
        self._deliveries.update(delivery)
        for run in settled:
            self._runs[run.id] = run

    def find_by_id(self, tenant_id: TenantId, unit_id: UnitId, run_id: RunId) -> DeliveryRun | None:
        found = self._runs.get(run_id)
        if found is None or (found.tenant_id, found.unit_id) != (tenant_id, unit_id):
            return None
        return found

    def list_created_between(
        self, tenant_id: TenantId, unit_id: UnitId, start: datetime, end: datetime
    ) -> tuple[DeliveryRun, ...]:
        found = [
            r
            for r in self._runs.values()
            if (r.tenant_id, r.unit_id) == (tenant_id, unit_id) and start <= r.created_at < end
        ]
        return tuple(sorted(found, key=lambda r: (r.created_at, r.id)))

    def list_open_created_before(
        self, tenant_id: TenantId, unit_id: UnitId, before: datetime, limit: int
    ) -> tuple[tuple[DeliveryRun, ...], int]:
        found = sorted(
            (
                d
                for d in self._runs.values()
                if (d.tenant_id, d.unit_id) == (tenant_id, unit_id)
                and d.created_at < before
                and d.status.is_open
            ),
            key=lambda d: (d.created_at, d.id),
        )
        return tuple(found[-limit:]), len(found)

    def _open_runs(self) -> list[DeliveryRun]:
        return [run for run in self._runs.values() if run.status.is_open]

    def _write(self, run: DeliveryRun, deliveries: Sequence[Delivery]) -> None:
        for delivery in deliveries:
            self._deliveries.check(delivery)
        taken = {i for r in self._open_runs() if r.id != run.id for i in r.delivery_ids}
        if run.status.is_open and taken & set(run.delivery_ids):
            raise DeliveryInOpenRunError
        for delivery in deliveries:
            self._deliveries.update(delivery)
        self._runs[run.id] = run


_conforms: DeliveryRunRepository = InMemoryDeliveryRunRepository(InMemoryDeliveryRepository())
