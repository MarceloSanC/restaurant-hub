"""Validador de identificador e provedores de guard e ator — BC hub.

A ordem é contrato (ADR 3.6.0002): **autenticar** (401, por `Depends`), **validar o identificador**
(422, para que nenhum valor cru chegue ao guard) e só então autorizar (403), no use case.
"""

from typing import Annotated, Never

from fastapi import Depends, Request

from restaurant_hub.features.hub.application.ports.out.access_guard import AccessGuard, Actor
from restaurant_hub.features.hub.domain.exceptions.errors import InvalidIdentifierError


def validate_identifier(raw: str, *, entity: str) -> str:
    """Identificador vindo da query, devolvido verbatim.

    Raises:
        InvalidIdentifierError: vazio, só-espaço ou com o byte NUL (422).
    """
    if not raw.strip() or "\x00" in raw:
        raise InvalidIdentifierError(entity)
    return raw


def not_wired(name: str) -> Never:
    """Provedor chamado sem `dependency_overrides`: defeito de wiring."""
    raise RuntimeError(
        f"dependência {name!r} não foi conectada pelo composition root — "
        "veja wire_dependencies() e create_app()"
    )


def get_access_guard() -> AccessGuard:
    """Chave do `dependency_overrides`, preenchida pelo composition root."""
    not_wired("hub_access_guard")


def authenticated_actor(
    request: Request,
    guard: Annotated[AccessGuard, Depends(get_access_guard)],
) -> Actor:
    """O ator da requisição; a recusa sai crua (L-HG1)."""
    actor: Actor = guard.authenticate(request)
    return actor


CurrentActor = Annotated[Actor, Depends(authenticated_actor)]
