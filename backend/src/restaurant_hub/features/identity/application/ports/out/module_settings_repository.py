"""Port de saída: os módulos ligados de cada restaurante (Stage 13.6, ADR 13.6.0001).

Restaurante que nunca gravou não tem linha: o port devolve `None`, e quem aplica o default é o
use case.
"""

from dataclasses import dataclass
from typing import Protocol

from restaurant_hub.features.identity.domain.value_objects.identifiers import RestaurantId
from restaurant_hub.features.identity.domain.value_objects.module_settings import ModuleSettings


@dataclass(frozen=True)
class VersionedModuleSettings:
    """A configuração gravada e a versão dela (`>= 1`; a primeira gravação é a 1)."""

    settings: ModuleSettings
    version: int


class ModuleSettingsRepository(Protocol):
    """Leitura e gravação dos módulos ligados do restaurante."""

    def find_by_restaurant(self, restaurant_id: RestaurantId) -> VersionedModuleSettings | None:
        """A configuração gravada **deste** restaurante, ou `None` se ele nunca gravou."""
        ...

    def save(
        self, restaurant_id: RestaurantId, settings: ModuleSettings, *, expected_version: int
    ) -> int:
        """Grava a configuração inteira e devolve a versão nova (`expected_version + 1`).

        Só grava se `expected_version` é a versão gravada (0 para quem nunca gravou). A
        comparação e a escrita são atômicas: de duas gravações sobre a mesma versão, uma passa.

        Raises:
            ModuleSettingsVersionConflictError: a versão gravada é outra; nada muda.
        """
        ...
