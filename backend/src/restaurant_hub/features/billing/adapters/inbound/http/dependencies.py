"""Provedores do guard e do ator, e o validador do restaurante do endereço — BC billing.

**Este módulo não decide acesso**: delega ao port `AccessGuard`.
"""

from typing import Annotated, Final, Never

from fastapi import Depends, Request

from restaurant_hub.features.billing.application.ports.out.access_guard import (
    AccessGuard,
    Actor,
)
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidIdentifierError
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId

_BYTE_NUL: Final = "\x00"


def validate_tenant_id(raw: str) -> TenantId:
    """O restaurante vindo do endereço, devolvido verbatim.

    Raises:
        InvalidIdentifierError: vazio, só-espaço ou com o byte NUL, que o Postgres recusaria
            com um erro que ninguém traduz (422).
    """
    if not raw.strip() or _BYTE_NUL in raw:
        raise InvalidIdentifierError("restaurante")
    return TenantId(raw)


def _not_wired(name: str) -> Never:
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def get_access_guard() -> AccessGuard:
    """Chave do `dependency_overrides`, preenchida pelo composition root."""
    _not_wired("billing_access_guard")


def authenticated_actor(
    request: Request,
    guard: Annotated[AccessGuard, Depends(get_access_guard)],
) -> Actor:
    """Autenticação como dependência: roda antes da validação do corpo (401 antes de 422)."""
    actor: Actor = guard.authenticate(request)
    return actor


BillingAccessGuard = Annotated[AccessGuard, Depends(get_access_guard)]
CurrentActor = Annotated[Actor, Depends(authenticated_actor)]
