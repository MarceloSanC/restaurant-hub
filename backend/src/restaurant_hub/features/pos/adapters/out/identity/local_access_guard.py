"""Adapter de saída: o `AccessGuard` de pos sobre a fachada de acesso de identity.

A forma dos adapters dos outros BCs (ADR 0.0.0016, ADR 4.5.0003), e importa **um** módulo de
identity: `identity.application.facade`, pelo par nomeado no contrato `bc-independence`. A
decisão de acesso continua sendo uma só, a de identity:

- **autenticar** chega por construtor, como o chamável `IdentityGuard.authenticate_principal`
  ligado pelo `composition_root`;
- **autorizar** passa pela fachada, em primitivos, sem `try/except` (L-PG1).

O que este módulo decide: o tenant omitido é o do ator (L-PG5), e ator sem tenant é negado aqui,
com a `PermissionDeniedError` de identity, e não coagido para `""` (L-PG2).
"""

from collections.abc import Callable

from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    PermissionDeniedError,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import (
    TENANT_WIDE_PERMISSIONS,
    Actor,
    AuthorizedScope,
    AuthorizedTenantScope,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId


class LocalAccessGuard:
    """Implementação in-process do `AccessGuard` de pos, sobre a fachada de acesso."""

    def __init__(
        self,
        access: IdentityAccessFacade,
        authenticate_request: Callable[[object], AccessPrincipal],
    ) -> None:
        self._access = access
        self._authenticate_request = authenticate_request

    def authenticate(self, request: object) -> Actor:
        """L-PG1 — repassa e não captura; o ator é o `AccessPrincipal` de identity."""
        return self._authenticate_request(request)

    def authorize(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str,
    ) -> AuthorizedScope:
        """O alvo é a unidade.

        Raises:
            Exception: ver `_decide`.
        """
        tenant, user_id = self._decide(actor, permission, tenant_id, unit_id)
        return AuthorizedScope(tenant_id=tenant, unit_id=UnitId(unit_id), user_id=user_id)

    def authorize_tenant(
        self,
        actor: Actor,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """O alvo é o restaurante.

        Raises:
            ValueError: permissão por unidade, antes de identity (L-PG6).
            Exception: ver `_decide`.
        """
        if permission not in TENANT_WIDE_PERMISSIONS:
            msg = f"permissão não é tenant-wide: {permission!r}"
            raise ValueError(msg)
        tenant, user_id = self._decide(actor, permission, tenant_id, None)
        return AuthorizedTenantScope(tenant_id=tenant, user_id=user_id)

    def _decide(
        self, actor: Actor, permission: str, tenant_id: str | None, unit_id: str | None
    ) -> tuple[TenantId, str]:
        """Resolve o tenant omitido, delega a decisão e nega o ator sem tenant na volta.

        Raises:
            TypeError: `actor` não veio de `authenticate` deste guard — defeito de wiring,
                não decisão de acesso; mascará-lo como 403 esconderia a borda quebrada.
            PermissionDeniedError: ator autorizado sem tenant (L-PG2/L-PG5).
            Exception: qualquer outra exceção de identity, sem tradução (L-PG1).
        """
        if not isinstance(actor, AccessPrincipal):
            msg = f"ator não autenticado por este guard: {type(actor).__name__}"
            raise TypeError(msg)
        target_tenant_id = tenant_id if tenant_id is not None else actor.tenant_id
        grant = self._access.authorize(
            actor, permission, tenant_id=target_tenant_id, unit_id=unit_id
        )
        if not grant.actor_tenant_id or not target_tenant_id:
            # A exceção de identity, e não uma nova de pos: a mesma faixa 403 de corpo
            # constante (L-PG1).
            raise PermissionDeniedError(grant.role, permission)
        return TenantId(target_tenant_id), actor.user_id
