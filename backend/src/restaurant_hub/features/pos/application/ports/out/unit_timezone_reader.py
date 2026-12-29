"""Port de saída: o fuso da unidade, que é de identity (ADR 4.1.0005)."""

from datetime import tzinfo
from typing import Protocol

from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


class UnitTimezoneReader(Protocol):
    """Lê o fuso de uma unidade já autorizada."""

    def timezone_of(self, tenant_id: TenantId, unit_id: UnitId) -> tzinfo:
        """O fuso da unidade.

        Raises:
            LookupError: a unidade ou o fuso não existe. É defeito, e não recusa: quem chama já
                autorizou a unidade, e a chave do fuso foi conferida ao ser gravada.
        """
        ...
