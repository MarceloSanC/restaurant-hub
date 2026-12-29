"""Validador de identificador e provedores de guard e ator — BC timeclock.

A ordem é contrato (ADR 3.6.0002): **autenticar** (401, por `Depends`, antes da validação do
corpo), **validar identificadores** (422, para que nenhum valor cru chegue ao guard: o byte
NUL viraria `DataError` do psycopg e responderia 500), **autorizar** (403) e só então
converter valores.
"""

from typing import Annotated, Never

from fastapi import Depends, Request

from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    AccessGuard,
    Actor,
)
from restaurant_hub.features.timeclock.domain.exceptions.errors import InvalidIdentifierError


def validate_identifier(raw: str, *, entity: str) -> str:
    """Identificador vindo do path, devolvido verbatim.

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
    not_wired("timeclock_access_guard")


def authenticated_actor(
    request: Request,
    guard: Annotated[AccessGuard, Depends(get_access_guard)],
) -> Actor:
    """O ator da requisição; a recusa sai crua (L-TG1)."""
    actor: Actor = guard.authenticate(request)
    return actor


TimeclockAccessGuard = Annotated[AccessGuard, Depends(get_access_guard)]
CurrentActor = Annotated[Actor, Depends(authenticated_actor)]
