"""Fake in-memory de `ModuleSettingsRepository` (Stage 13.6)."""

from restaurant_hub.features.identity.application.errors import (
    ModuleSettingsVersionConflictError,
)
from restaurant_hub.features.identity.application.ports.out.module_settings_repository import (
    ModuleSettingsRepository,
    VersionedModuleSettings,
)
from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings


class InMemoryModuleSettingsRepository:
    """Guarda a configuração por restaurante, com a mesma recusa de versão do Postgres."""

    def __init__(self) -> None:
        self.module_settings: dict[RestaurantId, VersionedModuleSettings] = {}

    def find_by_restaurant(self, restaurant_id: RestaurantId) -> VersionedModuleSettings | None:
        return self.module_settings.get(restaurant_id)

    def save(
        self, restaurant_id: RestaurantId, settings: ModuleSettings, *, expected_version: int
    ) -> int:
        stored = self.module_settings.get(restaurant_id)
        current = stored.version if stored is not None else 0
        if current != expected_version:
            raise ModuleSettingsVersionConflictError(expected_version, current)
        self.module_settings[restaurant_id] = VersionedModuleSettings(settings, current + 1)
        return current + 1


_conforms: ModuleSettingsRepository = InMemoryModuleSettingsRepository()
