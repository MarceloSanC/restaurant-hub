"""Port de saída: o nome de quem lançou (issue #437, ADR 0.0.0039).

O livro de estoque e as notas guardam só o id da conta; o nome é de identity.

**As leis** (contra o fake e contra o adapter):

- **L-AN1** — só entra conta do restaurante que tem nome, a desativada inclusive. A sem nome, a
  inexistente e a do admin da plataforma ficam de fora, sem distinção.
- **L-AN2** — só entra conta entre as pedidas.

Só lê, numa consulta por chamada: quem lista uma página chama **uma vez**, com todas as contas
dela, e depois de autorizar. A falha da leitura sobe como é.
"""

from collections.abc import Mapping
from typing import Protocol

from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId


class AuthorNames(Protocol):
    """O nome das contas, lido do dono delas."""

    def names_of(self, tenant_id: TenantId, user_ids: frozenset[str]) -> Mapping[str, str]:
        """`user_id` → nome, das contas entre `user_ids` (L-AN1 e L-AN2)."""
        ...
