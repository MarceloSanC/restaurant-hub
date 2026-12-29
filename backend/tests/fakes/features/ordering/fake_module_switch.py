"""Fake de `ModuleSwitch`: os restaurantes com o módulo ligado."""

from restaurant_hub.features.ordering.application.ports.out.module_switch import ModuleSwitch
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId


class FakeModuleSwitch:
    """Desligado para quem não está em `enabled`."""

    def __init__(self, *enabled: TenantId) -> None:
        self.enabled = set(enabled)

    def is_ordering_enabled(self, tenant_id: TenantId) -> bool:
        return tenant_id in self.enabled


_conforms: ModuleSwitch = FakeModuleSwitch()
