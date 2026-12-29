"""Fake in-memory de `DiningTableRepository`; obedece L-DT1 a L-DT5 (suíte de contrato)."""

from collections.abc import Callable

from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    DuplicateTableNameError,
)
from restaurant_hub.features.ordering.application.ports.out.dining_table_repository import (
    DiningTableRepository,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from tests.fakes.features.ordering.in_memory_store import InMemoryStore


class InMemoryDiningTableRepository:
    """Mesas em memória."""

    def __init__(self, store: InMemoryStore) -> None:
        self._store = store

    def add(self, table: DiningTable) -> None:
        self._refuse_taken_name(table)
        self._store.tables[table.id] = table

    def find_by_id(
        self, tenant_id: TenantId, unit_id: UnitId, table_id: DiningTableId
    ) -> DiningTable | None:
        try:
            return self._store.table(tenant_id, unit_id, table_id)
        except DiningTableNotFoundError:
            return None

    def find_by_code(self, code: TableCode) -> DiningTable | None:
        return next((t for t in self._store.tables.values() if t.code == code), None)

    def list_by_unit(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[DiningTable, ...]:
        mine = [
            t
            for t in self._store.tables.values()
            if (t.tenant_id, t.unit_id) == (tenant_id, unit_id)
        ]
        return tuple(sorted(mine, key=lambda t: (t.name, t.id)))

    def change(
        self,
        tenant_id: TenantId,
        unit_id: UnitId,
        table_id: DiningTableId,
        decide: Callable[[DiningTable, bool], DiningTable],
    ) -> DiningTable:
        table = self._store.table(tenant_id, unit_id, table_id)
        changed = decide(table, self._store.is_occupied(table_id))
        self._refuse_taken_name(changed)
        self._store.tables[table_id] = changed
        return changed

    def _refuse_taken_name(self, table: DiningTable) -> None:
        for other in self.list_by_unit(table.tenant_id, table.unit_id):
            if other.name == table.name and other.id != table.id:
                raise DuplicateTableNameError(table.name)


_conforms: DiningTableRepository = InMemoryDiningTableRepository(InMemoryStore())
