"""Fake do port `AuthorNames`: o nome das contas de cada restaurante, em memória.

`asked` guarda cada chamada: a regra "uma leitura por página, com todas as contas dela" só se
prova olhando o que foi pedido.
"""

from collections.abc import Mapping

from restaurant_hub.features.inventory.application.ports.out.author_names import AuthorNames
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId


class InMemoryAuthorNames:
    """`restaurante` → conta → nome."""

    def __init__(self) -> None:
        self._names: dict[TenantId, dict[str, str]] = {}
        self.asked: list[frozenset[str]] = []

    def set_name(self, tenant_id: TenantId, user_id: str, name: str) -> None:
        """Grava (ou troca) o nome da conta."""
        self._names.setdefault(tenant_id, {})[user_id] = name

    def names_of(self, tenant_id: TenantId, user_ids: frozenset[str]) -> Mapping[str, str]:
        self.asked.append(user_ids)
        names = self._names.get(tenant_id, {})
        return {user_id: name for user_id, name in names.items() if user_id in user_ids}


_conforms: AuthorNames = InMemoryAuthorNames()
