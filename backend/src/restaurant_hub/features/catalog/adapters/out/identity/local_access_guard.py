"""Adapter de saída: o `AccessGuard` de catalog sobre a fachada de acesso de identity.

A forma do adapter de scheduling (ADR 4.5.0003, sobre o ADR 0.0.0016): importa **um** módulo
de identity, a fachada, pelo par nomeado no contrato `bc-independence`. Autenticar é do
adapter de entrada de identity, recebido por construtor; autorizar passa pela fachada.

Sem `try/except`: toda recusa de identity sobe crua, com a mesma faixa 401/403 (L-CG1).
"""

from collections.abc import Callable

from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    TENANT_WIDE_PERMISSIONS,
    Actor,
    AuthorizedTenantScope,
    AuthorizedUnitScope,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    PermissionDeniedError,
)


class LocalAccessGuard:
    """Implementação in-process do `AccessGuard` de catalog."""

    def __init__(
        self,
        access: IdentityAccessFacade,
        authenticate_request: Callable[[object], AccessPrincipal],
    ) -> None:
        self._access = access
        self._authenticate_request = authenticate_request

    def authenticate(self, request: object) -> Actor:
        """Repassa e não captura; o ator é o `AccessPrincipal` de identity."""
        return self._authenticate_request(request)

    def authorize_tenant(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Resolve o tenant omitido, delega a decisão e nega o ator sem tenant.

        Raises:
            ValueError: permissão fora de `TENANT_WIDE_PERMISSIONS`, antes de identity
                (L-CG5): com `unit_id=None`, uma permissão por unidade passaria para o dono.
            TypeError: `actor` não veio de `authenticate` deste guard — defeito de wiring;
                um 403 esconderia a borda quebrada.
            PermissionDeniedError: ator sem tenant (L-CG4).
            Exception: qualquer outra exceção de identity, sem tradução (L-CG1).
        """
        if permission not in TENANT_WIDE_PERMISSIONS:
            msg = f"permissão não é tenant-wide: {permission!r}"
            raise ValueError(msg)
        principal = _principal(actor)
        target_tenant_id = self._decide(principal, permission, tenant_id, None)
        return AuthorizedTenantScope(
            tenant_id=TenantId(target_tenant_id), user_id=principal.user_id
        )

    def authorize(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str,
    ) -> AuthorizedUnitScope:
        """A unidade pedida, no tenant do ator ou no nomeado (L-CG6).

        Raises:
            TypeError: `actor` não veio de `authenticate` deste guard.
            PermissionDeniedError: ator sem tenant (L-CG4).
            Exception: qualquer outra exceção de identity, sem tradução (L-CG1).
        """
        principal = _principal(actor)
        target_tenant_id = self._decide(principal, permission, tenant_id, unit_id)
        return AuthorizedUnitScope(
            tenant_id=TenantId(target_tenant_id),
            unit_id=UnitId(unit_id),
            user_id=principal.user_id,
        )

    def _decide(
        self,
        principal: AccessPrincipal,
        permission: str,
        tenant_id: str | None,
        unit_id: str | None,
    ) -> str:
        """Resolve o tenant omitido, delega a identity e nega o ator sem tenant (L-CG4)."""
        target_tenant_id = tenant_id if tenant_id is not None else principal.tenant_id

        grant = self._access.authorize(
            principal, permission, tenant_id=target_tenant_id, unit_id=unit_id
        )

        if not grant.actor_tenant_id or not target_tenant_id:
            raise PermissionDeniedError(grant.role, permission)
        return target_tenant_id


def _principal(actor: Actor) -> AccessPrincipal:
    """O ator como `AccessPrincipal`, ou `TypeError`: defeito de wiring, não um 403."""
    if not isinstance(actor, AccessPrincipal):
        msg = f"ator não autenticado por este guard: {type(actor).__name__}"
        raise TypeError(msg)
    return actor
