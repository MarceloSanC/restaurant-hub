"""Validador de identificador, provedores de guard e ator, e a leitura do arquivo — BC pos.

A ordem é contrato (ADR 3.6.0002): **autenticar** (401), **validar identificadores** (422, para
que nenhum valor cru chegue ao guard: o byte NUL viraria `DataError` do psycopg e responderia
500), **autorizar** (403) e só então ler o corpo. No envio do arquivo a autorização é uma
dependência da leitura: quem não pode importar não faz o servidor receber o arquivo.
"""

from typing import Annotated, Final, Never

from fastapi import Depends, Request

from restaurant_hub.features.pos.application.errors import SalesFileTooLargeError
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    PERMISSION_MANAGE_POS_CONNECTION,
    PERMISSION_MANAGE_SALES,
    AccessGuard,
    Actor,
    AuthorizedScope,
    AuthorizedTenantScope,
)
from restaurant_hub.features.pos.domain.exceptions.errors import InvalidIdentifierError

# Um mês de uma unidade com 500 produtos vendidos por dia dá cerca de 1 MB.
MAX_FILE_BYTES: Final = 2 * 1024 * 1024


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
    not_wired("pos_access_guard")


PosAccessGuard = Annotated[AccessGuard, Depends(get_access_guard)]


def authenticated_actor(request: Request, guard: PosAccessGuard) -> Actor:
    """O ator da requisição, autenticado pelo port (401 se não houver)."""
    actor: Actor = guard.authenticate(request)
    return actor


CurrentActor = Annotated[Actor, Depends(authenticated_actor)]


def sales_scope(unit_id: str, actor: CurrentActor, guard: PosAccessGuard) -> AuthorizedScope:
    """O escopo da venda na unidade do path."""
    unit = validate_identifier(unit_id, entity="unidade")
    return guard.authorize(actor, PERMISSION_MANAGE_SALES, unit_id=unit)


SalesScope = Annotated[AuthorizedScope, Depends(sales_scope)]


def connection_scope(actor: CurrentActor, guard: PosAccessGuard) -> AuthorizedTenantScope:
    """O escopo da ligação com o PDV: o restaurante do ator."""
    return guard.authorize_tenant(actor, PERMISSION_MANAGE_POS_CONNECTION)


ConnectionScope = Annotated[AuthorizedTenantScope, Depends(connection_scope)]


def unit_link_scope(unit_id: str, actor: CurrentActor, guard: PosAccessGuard) -> AuthorizedScope:
    """O escopo da ligação da unidade do path com uma loja do PDV."""
    unit = validate_identifier(unit_id, entity="unidade")
    return guard.authorize(actor, PERMISSION_MANAGE_POS_CONNECTION, unit_id=unit)


UnitLinkScope = Annotated[AuthorizedScope, Depends(unit_link_scope)]


async def sales_file_content(request: Request, scope: SalesScope) -> bytes:
    """O corpo da requisição, que é o arquivo; para de ler quando passa do limite.

    Conta os bytes que chegam, e não o `Content-Length`, que o cliente pode omitir ou errar.

    Raises:
        SalesFileTooLargeError: mais de `MAX_FILE_BYTES` (413).
    """
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_FILE_BYTES:
            raise SalesFileTooLargeError(MAX_FILE_BYTES)
    return bytes(content)


SalesFileContent = Annotated[bytes, Depends(sales_file_content)]
