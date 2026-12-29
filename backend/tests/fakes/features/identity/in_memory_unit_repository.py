"""Fake in-memory de `UnitRepository`.

O contador `find_calls` não é enfeite: o critério CA4 exige provar que
`create_user` rejeita `platform_admin` com `unit_ids` **sem consultar** o
repositório de unidades — do contrário o erro vazaria a existência de unidades a
quem não deveria enxergá-las.
"""

from dataclasses import replace

from restaurant_hub.features.identity.application.errors import (
    UnitAlreadyExistsError,
    UnitNotFoundError,
)
from restaurant_hub.features.identity.application.ports.out.unit_repository import (
    UnitRepository,
)
from restaurant_hub.features.identity.domain.entities.unit import Unit
from restaurant_hub.features.identity.domain.value_objects.identifiers import (
    RestaurantId,
    UnitId,
)


class InMemoryUnitRepository:
    """Implementação in-memory do port, com contador de leituras."""

    def __init__(self) -> None:
        self.units: dict[UnitId, Unit] = {}
        self.find_calls = 0

    def add(self, unit: Unit) -> None:
        # Inserção, não upsert — ver ADR 2.3.0003.
        if unit.id in self.units:
            raise UnitAlreadyExistsError(unit.id)
        self.units[unit.id] = unit

    def update_timezone(self, unit: Unit) -> None:
        # `UPDATE` por (restaurante, unidade): ausente ou de outro restaurante levanta
        # e nada muda, como o `rowcount == 0` do Postgres. Grava só o fuso.
        self.units[unit.id] = replace(self._gravada(unit), timezone=unit.timezone)

    def update_name(self, unit: Unit) -> None:
        self.units[unit.id] = replace(self._gravada(unit), name=unit.name)

    def _gravada(self, unit: Unit) -> Unit:
        gravada = self.units.get(unit.id)
        if gravada is None or gravada.restaurant_id != unit.restaurant_id:
            raise UnitNotFoundError(unit.id)
        return gravada

    def find_by_id(self, unit_id: UnitId) -> Unit | None:
        self.find_calls += 1
        return self.units.get(unit_id)

    def list_by_restaurant(self, restaurant_id: RestaurantId) -> tuple[Unit, ...]:
        # Ordem inversa à de inserção, de propósito: o port não promete ordem, e o
        # fake não pode deixar um consumidor depender de uma por acidente.
        return tuple(u for u in reversed(self.units.values()) if u.restaurant_id == restaurant_id)


_conforms: UnitRepository = InMemoryUnitRepository()
