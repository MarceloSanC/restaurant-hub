"""Adapter de saída: o `AccessGuard` de inventory sobre a fachada de acesso de identity.

A forma dos adapters de staff e de scheduling (ADR 0.0.0016, ADR 4.5.0003), e importa **um**
módulo de identity: `identity.application.facade`, pelo par nomeado no contrato
`bc-independence`. A decisão de acesso continua sendo uma só, a de identity:

- **autenticar** chega por construtor, como o chamável `IdentityGuard.authenticate_principal`
  ligado pelo `composition_root`;
- **autorizar** passa pela fachada, em primitivos, sem `try/except` (L-IG1).

O que este módulo decide: o tenant omitido é o do ator (L-IG5); ator sem tenant é negado aqui,
com a `PermissionDeniedError` de identity, e não coagido para `""` (L-IG2); e só permissão do
restaurante inteiro entra em `authorize_tenant` (L-IG6), porque sem unidade uma permissão por
unidade passaria para o dono.
"""

from collections.abc import Callable

from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    PermissionDeniedError,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    TENANT_WIDE_PERMISSIONS,
    Actor,
    AuthorizedScope,
    AuthorizedTenantScope,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import TenantId, UnitId


class LocalAccessGuard:
    """Implementação in-process do `AccessGuard` de inventory, sobre a fachada de acesso."""

    def __init__(
        self,
        access: IdentityAccessFacade,
        authenticate_request: Callable[[object], AccessPrincipal],
    ) -> None:
        self._access = access
        self._authenticate_request = authenticate_request

    def authenticate(self, request: object) -> Actor:
        """L-IG1 — repassa e não captura; o ator é o `AccessPrincipal` de identity."""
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
            PermissionDeniedError: ator autorizado sem tenant (L-IG2/L-IG5).
            Exception: qualquer outra exceção de identity, sem tradução (L-IG1).
        """
        principal = _principal(actor)
        target_tenant_id = self._decide(principal, permission, tenant_id, unit_id)
        return AuthorizedScope(
            tenant_id=TenantId(target_tenant_id),
            unit_id=UnitId(unit_id),
            user_id=principal.user_id,
        )

    def authorize_tenant(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """O restaurante inteiro, para uma permissão tenant-wide (L-IG6).

        Raises:
            ValueError: permissão fora de `TENANT_WIDE_PERMISSIONS` — antes de identity.
            TypeError: `actor` não veio de `authenticate` deste guard.
            PermissionDeniedError: ator autorizado sem tenant (L-IG2/L-IG5).
            Exception: qualquer outra exceção de identity, sem tradução (L-IG1).
        """
        if permission not in TENANT_WIDE_PERMISSIONS:
            msg = f"permissão não é tenant-wide: {permission!r}"
            raise ValueError(msg)
        principal = _principal(actor)
        target_tenant_id = self._decide(principal, permission, tenant_id, None)
        return AuthorizedTenantScope(
            tenant_id=TenantId(target_tenant_id), user_id=principal.user_id
        )

    def _decide(
        self,
        principal: AccessPrincipal,
        permission: str,
        tenant_id: str | None,
        unit_id: str | None,
    ) -> str:
        """Resolve o tenant omitido (L-IG5), delega a identity e nega o ator sem tenant."""
        target_tenant_id = tenant_id if tenant_id is not None else principal.tenant_id

        grant = self._access.authorize(
            principal, permission, tenant_id=target_tenant_id, unit_id=unit_id
        )

        actor_tenant_id = grant.actor_tenant_id
        if not actor_tenant_id or not target_tenant_id:
            # A exceção de identity, e não uma nova de inventory: "este ator não pode agir
            # sobre este alvo", com a mesma faixa 403 de corpo constante (L-IG1).
            raise PermissionDeniedError(grant.role, permission)
        return target_tenant_id


def _principal(actor: Actor) -> AccessPrincipal:
    """O ator como `AccessPrincipal`, ou `TypeError` — defeito de wiring, não um 403."""
    if not isinstance(actor, AccessPrincipal):
        msg = f"ator não autenticado por este guard: {type(actor).__name__}"
        raise TypeError(msg)
    return actor
