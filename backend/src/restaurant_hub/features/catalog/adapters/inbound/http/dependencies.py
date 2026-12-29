"""Validador da borda, requisito de acesso e provedor de ator — BC catalog.

**Este módulo não decide acesso**: declara a permissão que as rotas exigem e delega ao port
`AccessGuard`. A ordem é autenticar → validar identificador → autorizar (ADR 3.6.0002).
"""

from typing import Annotated, Final, Never

from fastapi import Depends, Request

from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PRODUCTS,
    PERMISSION_OPERATE_MENU,
    AccessGuard,
    Actor,
)
from restaurant_hub.features.catalog.domain.exceptions.errors import InvalidIdentifierError

# A permissão do cadastro e dos dados de cardápio, tenant-wide (ADR 9.1.0002).
MANAGE_PRODUCTS_ACCESS: Final = PERMISSION_MANAGE_PRODUCTS
# A das rotas do cardápio de uma unidade (ADR 11.3.0002).
OPERATE_MENU_ACCESS: Final = PERMISSION_OPERATE_MENU

_BYTE_NUL: Final = "\x00"


def validate_identifier(raw: str, *, entity: str) -> str:
    """Identificador vindo da requisição, devolvido verbatim.

    Raises:
        InvalidIdentifierError: vazio, só-espaço ou com o byte NUL, que o Postgres recusaria
            com um erro que ninguém traduz (422).
    """
    if not raw.strip() or _BYTE_NUL in raw:
        raise InvalidIdentifierError(entity)
    return raw


def _not_wired(name: str) -> Never:
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def get_access_guard() -> AccessGuard:
    """Chave do `dependency_overrides`, preenchida pelo composition root."""
    _not_wired("catalog_access_guard")


def authenticated_actor(
    request: Request,
    guard: Annotated[AccessGuard, Depends(get_access_guard)],
) -> Actor:
    """Autenticação como dependência: roda antes da validação do corpo (401 antes de 422)."""
    actor: Actor = guard.authenticate(request)
    return actor


CatalogAccessGuard = Annotated[AccessGuard, Depends(get_access_guard)]
CurrentActor = Annotated[Actor, Depends(authenticated_actor)]
