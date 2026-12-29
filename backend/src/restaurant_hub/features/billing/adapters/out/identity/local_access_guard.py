"""Adapter de saída: o `AccessGuard` de billing sobre a fachada de acesso de identity.

A forma dos adapters dos outros BCs (ADR 0.0.0016), e importa **um** módulo de identity:
`identity.application.facade`, pelo par nomeado no contrato `bc-independence`. Autenticar chega
por construtor, ligado pelo `composition_root`; autorizar passa pela fachada, em primitivos e
sem `try/except` (L-BG1).

O que este módulo decide: o tenant omitido é o do ator (L-BG4); ator sem tenant é negado com a
`PermissionDeniedError` de identity; e só `manage_tenant` entra em `authorize_tenant` (L-BG5).
"""

from collections.abc import Callable

from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_PLATFORM,
    PERMISSION_MANAGE_TENANT,
    Actor,
    AuthorizedPlatformActor,
    AuthorizedTenantScope,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    PermissionDeniedError,
)


class LocalAccessGuard:
    """Implementação in-process do `AccessGuard` de billing, sobre a fachada de acesso."""

    def __init__(
        self,
        access: IdentityAccessFacade,
        authenticate_request: Callable[[object], AccessPrincipal],
    ) -> None:
        self._access = access
        self._authenticate_request = authenticate_request

    def authenticate(self, request: object) -> Actor:
        """L-BG1 — repassa e não captura; o ator é o `AccessPrincipal` de identity."""
        return self._authenticate_request(request)

    def authorize_tenant(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Resolve o tenant omitido, delega a decisão e nega o ator sem tenant na volta.

        Raises:
            ValueError: permissão diferente de `manage_tenant` — antes de identity (L-BG5).
            TypeError: `actor` não veio de `authenticate` deste guard.
            PermissionDeniedError: ator autorizado sem tenant (L-BG2, L-BG4).
            Exception: qualquer outra exceção de identity, sem tradução (L-BG1).
        """
        if permission != PERMISSION_MANAGE_TENANT:
            msg = f"permissão não autoriza o restaurante em billing: {permission!r}"
            raise ValueError(msg)
        principal = _principal(actor)
        target_tenant_id = tenant_id if tenant_id is not None else principal.tenant_id
        grant = self._access.authorize(
            principal, permission, tenant_id=target_tenant_id, unit_id=None
        )
        if not grant.actor_tenant_id or not target_tenant_id:
            raise PermissionDeniedError(grant.role, permission)
        return AuthorizedTenantScope(
            tenant_id=TenantId(target_tenant_id), user_id=principal.user_id
        )

    def authorize_platform(self, actor: Actor) -> AuthorizedPlatformActor:
        """L-BG6 — sem tenant nem unidade: o alvo é a plataforma (ADR 0.0.0005).

        O principal vai inteiro, com o restaurante em que o admin entrou como dono; é identity
        quem o lê como `owner` e nega.

        Raises:
            TypeError: `actor` não veio de `authenticate` deste guard.
            Exception: a exceção de identity, sem tradução (L-BG1).
        """
        principal = _principal(actor)
        self._access.authorize(principal, PERMISSION_MANAGE_PLATFORM, tenant_id=None, unit_id=None)
        return AuthorizedPlatformActor(user_id=principal.user_id)


def _principal(actor: Actor) -> AccessPrincipal:
    """O ator como `AccessPrincipal`, ou `TypeError` — defeito de wiring, não um 403."""
    if not isinstance(actor, AccessPrincipal):
        msg = f"ator não autenticado por este guard: {type(actor).__name__}"
        raise TypeError(msg)
    return actor
