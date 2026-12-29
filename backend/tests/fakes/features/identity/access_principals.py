"""Atores de teste da fachada de acesso: o emitido por identity e os que ela não emitiu.

`user_principal` é a emissão da borda HTTP sem a requisição: quem testa a cadeia real de um BC
sem montar um token usa este, porque `AccessPrincipal(...)` à mão é recusado (ADR 0.0.0037).

`NOT_ISSUED` é **um** conjunto de casos para os dois obrigados, o fake e o tradutor de produção
(issue #75): cada caso parte de um ator emitido, dataclass com `tenant_id`, e devolve o que um
driver poderia apresentar no lugar dele.
"""

import dataclasses
from collections.abc import Callable
from typing import Any, Final

from restaurant_hub.features.identity.application.dtos.access_principal import (
    AccessPrincipal,
    issue_user_principal,
)


def user_principal(
    user_id: str, tenant_id: str | None, *, acting_tenant_id: str | None = None
) -> AccessPrincipal:
    """O ator que o guard devolveria para um token deste usuário."""
    return issue_user_principal(
        user_id=user_id, tenant_id=tenant_id, acting_tenant_id=acting_tenant_id
    )


NOT_ISSUED: Final[dict[str, Callable[[Any], object]]] = {
    "none": lambda _: None,
    "objeto-qualquer": lambda _: object(),
    "copia-identica": dataclasses.replace,
    "tenant-trocado": lambda issued: dataclasses.replace(issued, tenant_id="tenant-x"),
}
