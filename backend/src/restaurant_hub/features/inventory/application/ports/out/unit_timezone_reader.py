"""Port de saída: o fuso da unidade, que é de identity (ADR 4.1.0005)."""

from datetime import tzinfo
from typing import Protocol

from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class UnitTimezoneReader(Protocol):
    """Lê o fuso de uma unidade; quem chama já autorizou o ator sobre ela."""

    def timezone_of(self, tenant_id: TenantId, unit_id: UnitId) -> tzinfo:
        """O fuso da unidade.

        Raises:
            UnitTimezoneUnavailableError: a unidade não existe no restaurante, ou a chave dela
                não está na base de fusos deste processo.
        """
        ...
