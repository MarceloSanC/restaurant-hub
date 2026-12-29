"""Adapter de saída: o `AccessGuard` de delivery sobre a fachada de acesso de identity.

A forma dos adapters dos outros BCs (ADR 0.0.0016): importa **um** módulo de identity, a fachada,
pelo par nomeado no contrato `bc-independence`. **Autenticar** chega por construtor
(`IdentityGuard.authenticate_principal`); **autorizar** passa pela fachada, em primitivos e sem
`try/except` (L-DG1).

O que este módulo decide: o tenant omitido é o do ator, e ator sem tenant é negado aqui, com a
`PermissionDeniedError` de identity, e não coagido para `""` (L-DG2, L-DG5).
"""

from collections.abc import Callable

from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    Actor,
    AuthorizedScope,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    PermissionDeniedError,
)


class LocalAccessGuard:
    """Implementação in-process do `AccessGuard` de delivery, sobre a fachada de acesso."""

    def __init__(
        self,
        access: IdentityAccessFacade,
        authenticate_request: Callable[[object], AccessPrincipal],
    ) -> None:
        self._access = access
        self._authenticate_request = authenticate_request

    def authenticate(self, request: object) -> Actor:
        """L-DG1 — repassa e não captura; o ator é o `AccessPrincipal` de identity."""
        return self._authenticate_request(request)

    def authorize(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str,
    ) -> AuthorizedScope:
        """Resolve o tenant omitido, delega a decisão e nega o ator sem tenant na volta.

        Raises:
            TypeError: `actor` não veio de `authenticate` deste guard — defeito de wiring,
                não decisão de acesso; mascará-lo como 403 esconderia a borda quebrada.
            PermissionDeniedError: ator autorizado sem tenant (L-DG2/L-DG5).
            Exception: qualquer outra exceção de identity, sem tradução (L-DG1).
        """
        principal = _principal(actor)
        target_tenant_id = tenant_id if tenant_id is not None else principal.tenant_id

        grant = self._access.authorize(
            principal, permission, tenant_id=target_tenant_id, unit_id=unit_id
        )

        if not grant.actor_tenant_id or not target_tenant_id:
            # A exceção de identity, e não uma nova de delivery: a mesma faixa 403 de corpo
            # constante (L-DG1).
            raise PermissionDeniedError(grant.role, permission)
        return AuthorizedScope(
            tenant_id=TenantId(target_tenant_id),
            unit_id=UnitId(unit_id),
            user_id=principal.user_id,
        )


def _principal(actor: Actor) -> AccessPrincipal:
    """O ator como `AccessPrincipal`, ou `TypeError` — defeito de wiring, não um 403."""
    if not isinstance(actor, AccessPrincipal):
        msg = f"ator não autenticado por este guard: {type(actor).__name__}"
        raise TypeError(msg)
    return actor
