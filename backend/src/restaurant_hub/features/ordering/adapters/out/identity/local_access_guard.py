"""Adapter de saída: o `AccessGuard` de ordering sobre a fachada de acesso de identity.

A forma dos adapters dos outros BCs (ADR 0.0.0016, ADR 4.5.0003), e importa **um** módulo de
identity: `identity.application.facade`, pelo par nomeado no contrato `bc-independence`. A decisão
de acesso continua sendo uma só, a de identity:

- **autenticar** chega por construtor, como o chamável `IdentityGuard.authenticate_principal`
  ligado pelo `composition_root`;
- **autorizar** passa pela fachada, em primitivos, sem `try/except` (L-OG1).

O que este módulo decide: o tenant omitido é o do ator (L-OG5), e ator sem tenant é negado aqui,
com a `PermissionDeniedError` de identity, e não coagido para `""` (L-OG2).
"""

from collections.abc import Callable

from restaurant_hub.features.identity.application.facade import (
    AccessPrincipal,
    IdentityAccessFacade,
    PermissionDeniedError,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    Actor,
    AuthorizedScope,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId


class LocalAccessGuard:
    """Implementação in-process do `AccessGuard` de ordering, sobre a fachada de acesso."""

    def __init__(
        self,
        access: IdentityAccessFacade,
        authenticate_request: Callable[[object], AccessPrincipal],
    ) -> None:
        self._access = access
        self._authenticate_request = authenticate_request

    def authenticate(self, request: object) -> Actor:
        """L-OG1 — repassa e não captura; o ator é o `AccessPrincipal` de identity."""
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
            PermissionDeniedError: ator autorizado sem tenant (L-OG2/L-OG5).
            Exception: qualquer outra exceção de identity, sem tradução (L-OG1).
        """
        if not isinstance(actor, AccessPrincipal):
            msg = f"ator não autenticado por este guard: {type(actor).__name__}"
            raise TypeError(msg)
        target_tenant_id = tenant_id if tenant_id is not None else actor.tenant_id

        grant = self._access.authorize(
            actor, permission, tenant_id=target_tenant_id, unit_id=unit_id
        )

        if not grant.actor_tenant_id or not target_tenant_id:
            # A exceção de identity, e não uma nova de ordering: "este ator não pode agir sobre
            # este alvo", com a mesma faixa 403 de corpo constante (L-OG1).
            raise PermissionDeniedError(grant.role, permission)
        return AuthorizedScope(
            tenant_id=TenantId(target_tenant_id),
            unit_id=UnitId(unit_id),
            user_id=actor.user_id,
        )
