"""Port de saída: se o restaurante tem o módulo de pedidos em mesa ligado.

Só a rota sem login o consulta (ADR 11.4.0001 §4). As da equipe seguem a permissão, com o módulo
ligado ou não (ADR 13.6.0001 §4).
"""

from typing import Protocol

from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId


class ModuleSwitch(Protocol):
    """A escolha vigente do restaurante."""

    def is_ordering_enabled(self, tenant_id: TenantId) -> bool:
        """`True` se o módulo está ligado neste restaurante, agora."""
        ...
