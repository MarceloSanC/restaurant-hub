"""Fake do port `AlertAudienceDirectory`: quem alcança cada unidade, em memória.

`fail_with` existe porque a regra do aviso quando a leitura falha (o lançamento fica, o e-mail não
sai) só se testa com um diretório que falha sob demanda.
"""

from restaurant_hub.features.inventory.application.ports.out.alert_audience_directory import (
    AlertAudience,
    AlertAudienceDirectory,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class InMemoryAlertAudienceDirectory:
    """`(restaurante, unidade)` → nome e contas que a alcançam hoje."""

    def __init__(self) -> None:
        self._units: dict[tuple[TenantId, UnitId], tuple[str, dict[str, str]]] = {}
        self.fail_with: Exception | None = None

    def add_unit(
        self, tenant_id: TenantId, unit_id: UnitId, name: str, members: dict[str, str]
    ) -> None:
        """Grava (ou substitui) a unidade e o e-mail de quem a alcança."""
        self._units[(tenant_id, unit_id)] = (name, members)

    def audience_of(
        self, tenant_id: TenantId, unit_id: UnitId, user_ids: frozenset[str]
    ) -> AlertAudience | None:
        if self.fail_with is not None:
            raise self.fail_with
        unit = self._units.get((tenant_id, unit_id))
        if unit is None:
            return None
        name, members = unit
        return AlertAudience(name, {u: e for u, e in members.items() if u in user_ids})


_conforms: AlertAudienceDirectory = InMemoryAlertAudienceDirectory()
