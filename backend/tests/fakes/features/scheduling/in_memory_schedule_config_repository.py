"""Fake in-memory do `ScheduleConfigRepository` — obedece L-CF1…L-CF3, com registro de chamadas."""

from dataclasses import dataclass, field

from restaurant_hub.features.scheduling.application.errors import (
    SchedulingSettingsVersionConflictError,
)
from restaurant_hub.features.scheduling.application.ports.out.schedule_config_repository import (
    ScheduleConfigRepository,
    SchedulingSettings,
    VersionedSchedulingSettings,
)
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import TenantId


@dataclass
class InMemoryScheduleConfigRepository:
    """Configuração por tenant, com a versão; tenant sem entrada devolve `None`."""

    calls: list[str] = field(default_factory=list)
    _settings: dict[str, VersionedSchedulingSettings] = field(default_factory=dict)

    def set_settings(self, tenant_id: str, settings: SchedulingSettings, version: int = 1) -> None:
        """Grava a configuração do tenant (semeadura, fora do port)."""
        self._settings[tenant_id] = VersionedSchedulingSettings(settings=settings, version=version)

    def find_settings(self, tenant_id: TenantId) -> SchedulingSettings | None:
        self.calls.append("find_settings")
        found = self._settings.get(tenant_id)
        return found.settings if found is not None else None

    def find_versioned_settings(self, tenant_id: TenantId) -> VersionedSchedulingSettings | None:
        self.calls.append("find_versioned_settings")
        return self._settings.get(tenant_id)

    def save_settings(
        self, tenant_id: TenantId, settings: SchedulingSettings, *, expected_version: int
    ) -> int:
        self.calls.append("save_settings")
        stored = self._settings.get(tenant_id)
        current = stored.version if stored is not None else 0
        if current != expected_version:
            raise SchedulingSettingsVersionConflictError(expected_version, current)
        self._settings[tenant_id] = VersionedSchedulingSettings(
            settings=settings, version=current + 1
        )
        return current + 1


_conforms: ScheduleConfigRepository = InMemoryScheduleConfigRepository()
