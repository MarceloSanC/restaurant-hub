"""Fake in-memory de `TableServiceRepository`; obedece L-TS1 a L-TS6 (suíte de contrato)."""

from collections.abc import Callable

from restaurant_hub.features.ordering.application.errors import (
    TableAlreadyOpenError,
    TableServiceNotFoundError,
)
from restaurant_hub.features.ordering.application.ports.out.table_service_repository import (
    TableServiceRepository,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.entities.table_service import TableService
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TableServiceId,
    TenantId,
    UnitId,
)
from tests.fakes.features.ordering.in_memory_store import InMemoryStore


class InMemoryTableServiceRepository:
    """Atendimentos em memória."""

    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def open(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        table_id: DiningTableId,
        decide: Callable[[DiningTable], TableService],
    ) -> TableService:
        service = decide(self._store.table(tenant_id, unit_id, table_id))
        if self._store.is_occupied(table_id):
            raise TableAlreadyOpenError(table_id)
        self._store.services[service.id] = service
        return service

    def close(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        service_id: TableServiceId,
        decide: Callable[[TableService, int], TableService],
    ) -> TableService:
        service = self._store.service(tenant_id, unit_id, service_id)
        pending = sum(
            o.service_id == service_id and o.status.is_pending for o in self._store.orders.values()
        )
        closed = decide(service, pending)
        self._store.services[service_id] = closed
        return closed

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, service_id: TableServiceId
    ) -> TableService | None:
        try:
            return self._store.service(tenant_id, unit_id, service_id)
        except TableServiceNotFoundError:
            return None

    def find_open_by_table(
        self, tenant_id: TenantId, unit_id: UnitId, table_id: DiningTableId
    ) -> TableService | None:
        return next((s for s in self.list_open(tenant_id, unit_id) if s.table_id == table_id), None)

    def list_open(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[TableService, ...]:
        return tuple(
            s
            for s in self._store.services.values()
            if (s.tenant_id, s.unit_id) == (tenant_id, unit_id) and s.is_open
        )


_conforms: TableServiceRepository = InMemoryTableServiceRepository(InMemoryStore())
