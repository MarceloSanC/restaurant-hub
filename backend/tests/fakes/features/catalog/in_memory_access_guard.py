"""Fake in-memory do `AccessGuard` de catalog — a segunda implementação das leis L-CG*.

A forma do fake de scheduling: sentinelas por identidade (`excinfo.value is guard.error`),
concessão por par `(permission, tenant_id)`, só ator emitido por este guard, e `calls` com o
alvo. `authenticate` lê `authorization: Bearer <user_id>`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from restaurant_hub.features.catalog.application.ports.out.access_guard import (
    TENANT_WIDE_PERMISSIONS,
    AccessGuard,
    AuthorizedTenantScope,
)
from restaurant_hub.features.catalog.domain.value_objects.identifiers import TenantId

_BEARER = "Bearer "


class FakeAuthorizationRejected(Exception):
    """Sentinela de recusa — tipo do fake, não de identity (L-CG1)."""


class FakeAuthenticationRejected(Exception):
    """Sentinela de credencial inválida — tipo do fake (L-CG1)."""


@dataclass(frozen=True)
class FakeActor:
    """Credencial verificada; `tenant_id=None` reproduz o `platform_admin`."""

    user_id: str
    tenant_id: str | None


@dataclass
class InMemoryAccessGuard:
    """Guard configurável: atores emitidos, concessões e registro de chamadas."""

    grants: set[tuple[str, str]] = field(default_factory=set)
    calls: list[str] = field(default_factory=list)
    authorization_error: Exception = field(default_factory=FakeAuthorizationRejected)
    authentication_error: Exception = field(default_factory=FakeAuthenticationRejected)
    _issued: list[FakeActor] = field(default_factory=list)

    def issue(self, user_id: str, tenant_id: str | None) -> FakeActor:
        """Emite um ator — o equivalente, no fake, a autenticar um token."""
        ator = FakeActor(user_id=user_id, tenant_id=tenant_id)
        self._issued.append(ator)
        return ator

    def grant_tenant(self, permission: str, *, tenant_id: str) -> None:
        """Concede o restaurante inteiro para a permissão."""
        self.grants.add((permission, tenant_id))

    def authenticate(self, request: object) -> FakeActor:
        """O ator emitido cujo sujeito o cabeçalho nomeia, ou a sentinela crua."""
        self.calls.append("authenticate")
        headers = getattr(request, "headers", request)
        header = headers.get("authorization") if isinstance(headers, Mapping) else None
        if not isinstance(header, str) or not header.startswith(_BEARER):
            raise self.authentication_error
        subject = header.removeprefix(_BEARER)
        for ator in self._issued:
            if ator.user_id == subject:
                return ator
        raise self.authentication_error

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
        if not isinstance(actor, FakeActor) or not any(actor is a for a in self._issued):
            raise self.authorization_error
        if not actor.tenant_id:
            raise self.authorization_error
        target_tenant = actor.tenant_id if tenant_id is None else tenant_id
        if not target_tenant or actor.tenant_id != target_tenant:
            raise self.authorization_error
        if (permission, target_tenant) not in self.grants:
            raise self.authorization_error
        return AuthorizedTenantScope(tenant_id=TenantId(target_tenant), user_id=actor.user_id)


_conforms: AccessGuard = InMemoryAccessGuard()
