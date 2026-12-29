"""Adapter de saída: o `AccessGuard` do hub sobre a fachada de acesso de identity.

A forma dos adapters dos outros BCs (ADR 0.0.0016): importa **um** módulo de identity, a fachada,
pelo par nomeado no contrato `bc-independence`. **Autenticar** chega por construtor
(`IdentityGuard.authenticate_principal`); **autorizar** passa pela fachada, em primitivos e sem
`try/except` (L-HG1). O que este módulo decide: o restaurante omitido é o do ator, e ator sem
restaurante é negado (L-HG4).
"""

from collections.abc import Callable

from restaurant_hub.features.hub.application.ports.out.access_guard import (
    Actor,
    AuthorizedScope,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    PermissionDeniedError,
)


class LocalAccessGuard:
    """Implementação in-process do `AccessGuard` do hub, sobre a fachada de acesso."""

    def __init__(
        self,
        access: IdentityAccessFacade,
        authenticate_request: Callable[[object], AccessPrincipal],
    ) -> None:
        self._access = access
        self._authenticate_request = authenticate_request

    def authenticate(self, request: object) -> Actor:
        """L-HG1 — repassa e não captura; o ator é o `AccessPrincipal` de identity."""
        return self._authenticate_request(request)

    def authorize(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str | None,
    ) -> AuthorizedScope:
        """Resolve o tenant omitido, delega a decisão e nega o ator sem tenant na volta.

        Raises:
            TypeError: `actor` não veio de `authenticate` deste guard — defeito de wiring,
                não decisão de acesso; mascará-lo como 403 esconderia a borda quebrada.
            PermissionDeniedError: ator autorizado sem tenant (L-HG4).
            Exception: qualquer outra exceção de identity, sem tradução (L-HG1).
        """
        if not isinstance(actor, AccessPrincipal):
            msg = f"ator não autenticado por este guard: {type(actor).__name__}"
            raise TypeError(msg)
        target_tenant_id = tenant_id if tenant_id is not None else actor.tenant_id

        grant = self._access.authorize(
            actor, permission, tenant_id=target_tenant_id, unit_id=unit_id
        )

        if not grant.actor_tenant_id or not target_tenant_id:
            # A exceção de identity, e não uma nova do hub: a mesma faixa 403 de corpo constante.
            raise PermissionDeniedError(grant.role, permission)
        return AuthorizedScope(tenant_id=TenantId(target_tenant_id))
