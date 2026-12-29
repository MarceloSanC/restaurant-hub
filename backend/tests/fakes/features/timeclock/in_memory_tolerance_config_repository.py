"""Fake in-memory de `ToleranceConfigRepository` (L-TC1 a L-TC3)."""

from restaurant_hub.features.timeclock.application.ports.out.tolerance_config_repository import (
    ToleranceConfigRepository,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)


class InMemoryToleranceConfigRepository:
    """As tolerâncias por restaurante."""

    def __init__(self) -> None:
        self._saved: dict[str, ToleranceConfig] = {}

    def find_tolerances(self, tenant_id: TenantId) -> ToleranceConfig | None:
        return self._saved.get(tenant_id)

    def save_tolerances(self, tenant_id: TenantId, tolerances: ToleranceConfig) -> None:
        self._saved[tenant_id] = tolerances


_conforms: ToleranceConfigRepository = InMemoryToleranceConfigRepository()
