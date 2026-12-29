"""Adapter de saída: o `ModuleSwitch` sobre a fachada dos módulos de identity (ADR 11.4.0001 §4)."""

from typing import Final

from restaurant_hub.features.identity.application.facade import IdentityModuleFacade
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId

_MODULE: Final = "ordering"


class LocalModuleSwitch:
    """A escolha do restaurante, lida a cada requisição: desligar vale na hora."""

    def __init__(self, facade: IdentityModuleFacade) -> None:
        self._facade = facade

    def is_ordering_enabled(self, tenant_id: TenantId) -> bool:
        """`True` se o módulo está ligado; quem nunca escolheu recebe o default, desligado."""
        return self._facade.is_enabled(tenant_id=tenant_id, module=_MODULE)
