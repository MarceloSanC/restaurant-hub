"""Fake in-memory do `AccessGuard` de pos; a forma dos fakes dos outros BCs.

Concede por alvo exato, emite os próprios atores (`issue`), recusa com sentinelas por
identidade (L-PG1) e registra as chamadas em `calls`, para provar "nada antes da decisão".
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from restaurant_hub.features.pos.application.ports.out.access_guard import (
    TENANT_WIDE_PERMISSIONS,
    AccessGuard,
    AuthorizedScope,
    AuthorizedTenantScope,
)
from restaurant_hub.features.pos.domain.value_objects.identifiers import TenantId, UnitId

_BEARER = "Bearer "


class FakeAuthorizationRejected(Exception):
    """Sentinela de recusa — tipo **do fake**, não de identity (L-PG1)."""


class FakeAuthenticationRejected(Exception):
    """Sentinela de credencial inválida — tipo **do fake** (L-PG1)."""


@dataclass(frozen=True)
class FakeActor:
    """Credencial verificada.

    Attributes:
        user_id: o sujeito autenticado (L-PG4). Vazio reproduz um token defeituoso.
        tenant_id: o restaurante do ator; `None` reproduz o `platform_admin`.
    """

    user_id: str
    tenant_id: str | None


def _header(request: object) -> str | None:
    headers = getattr(request, "headers", request)
    if not isinstance(headers, Mapping):
        return None
    value = headers.get("authorization")
    return value if isinstance(value, str) else None


@dataclass
class InMemoryAccessGuard:
    """Guard configurável: atores emitidos, concessões e registro de chamadas."""

    grants: set[tuple[str, str, str]] = field(default_factory=set)
    tenant_grants: set[tuple[str, str]] = field(default_factory=set)
    calls: list[str] = field(default_factory=list)
    authorization_error: Exception = field(default_factory=FakeAuthorizationRejected)
    authentication_error: Exception = field(default_factory=FakeAuthenticationRejected)
    _issued: list[FakeActor] = field(default_factory=list)

    def issue(self, user_id: str, tenant_id: str | None) -> FakeActor:
        """Emite um ator — o equivalente, no fake, a autenticar um token."""
        actor = FakeActor(user_id=user_id, tenant_id=tenant_id)
        self._issued.append(actor)
        return actor

    def grant(self, permission: str, *, tenant_id: str, unit_id: str) -> None:
        """Concede **um** alvo."""
        self.grants.add((permission, tenant_id, unit_id))

    def grant_tenant(self, permission: str, *, tenant_id: str) -> None:
        """Concede o restaurante inteiro para uma permissão tenant-wide."""
        self.tenant_grants.add((permission, tenant_id))

    def authenticate(self, request: object) -> FakeActor:
        """O ator emitido cujo sujeito o cabeçalho nomeia, ou a sentinela crua."""
        self.calls.append("authenticate")
        header = _header(request)
        if header is None or not header.startswith(_BEARER):
            raise self.authentication_error
        subject = header.removeprefix(_BEARER)
        for actor in self._issued:
            if actor.user_id == subject:
                return actor
        raise self.authentication_error

    def authorize(
        self,
        actor: object,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str,
    ) -> AuthorizedScope:
        """Autoriza este alvo exato, ou levanta a sentinela crua."""
        self.calls.append(f"authorize({permission},{tenant_id},{unit_id})")
        target_tenant, user_id = self._target(actor, tenant_id)
        if not unit_id.strip() or (permission, target_tenant, unit_id) not in self.grants:
            raise self.authorization_error
        return AuthorizedScope(TenantId(target_tenant), UnitId(unit_id), user_id)

    def authorize_tenant(
        self,
        actor: object,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Autoriza o restaurante para a permissão, ou levanta a sentinela crua."""
        self.calls.append(f"authorize_tenant({permission},{tenant_id})")
        if permission not in TENANT_WIDE_PERMISSIONS:
            msg = f"permissão não é tenant-wide: {permission!r}"
            raise ValueError(msg)
        target_tenant, user_id = self._target(actor, tenant_id)
        if (permission, target_tenant) not in self.tenant_grants:
            raise self.authorization_error
        return AuthorizedTenantScope(TenantId(target_tenant), user_id)

    def _target(self, actor: object, tenant_id: str | None) -> tuple[str, str]:
        if not isinstance(actor, FakeActor) or not any(actor is a for a in self._issued):
            raise self.authorization_error
        # Ator sem tenant ou sem sujeito é negado mesmo com o alvo concedido (L-PG2, L-PG5).
        if not actor.tenant_id or not actor.user_id.strip():
            raise self.authorization_error
        target_tenant = actor.tenant_id if tenant_id is None else tenant_id
        if not target_tenant.strip() or actor.tenant_id != target_tenant:
            raise self.authorization_error
        return target_tenant, actor.user_id


_conforms: AccessGuard = InMemoryAccessGuard()
