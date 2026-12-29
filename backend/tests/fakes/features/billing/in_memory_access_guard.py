"""Fake in-memory do `AccessGuard` de billing — a segunda implementação das leis L-BG*.

Sentinelas por identidade (`excinfo.value is guard.error`), só ator emitido por este guard, e
`calls` com o alvo. O admin em sessão própria é o ator emitido por `issue_admin`; quem entrou
como dono é emitido por `issue`, como qualquer dono. `authenticate` lê `authorization: Bearer
<user_id>`.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
    AccessGuard,
    AuthorizedPlatformActor,
    AuthorizedTenantScope,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId

_BEARER = "Bearer "


class FakeAuthorizationRejected(Exception):
    """Sentinela de recusa — tipo do fake, não de identity (L-BG1)."""


class FakeAuthenticationRejected(Exception):
    """Sentinela de credencial inválida — tipo do fake (L-BG1)."""


@dataclass(frozen=True)
class FakeActor:
    """Credencial verificada; `tenant_id=None` é o admin da plataforma."""

    user_id: str
    tenant_id: str | None


@dataclass
class InMemoryAccessGuard:
    """Guard configurável: donos e admins emitidos, e o registro de chamadas."""

    calls: list[str] = field(default_factory=list)
    authorization_error: Exception = field(default_factory=FakeAuthorizationRejected)
    authentication_error: Exception = field(default_factory=FakeAuthenticationRejected)
    _issued: list[FakeActor] = field(default_factory=list)

    def issue(self, user_id: str, tenant_id: str) -> FakeActor:
        """Emite o dono de um restaurante."""
        return self._add(FakeActor(user_id, tenant_id))

    def issue_admin(self, user_id: str) -> FakeActor:
        """Emite o admin da plataforma, em sessão própria."""
        return self._add(FakeActor(user_id, None))

    def _add(self, actor: FakeActor) -> FakeActor:
        self._issued.append(actor)
        return actor

    def authenticate(self, request: object) -> FakeActor:
        """O ator emitido cujo sujeito o cabeçalho nomeia, ou a sentinela crua."""
        self.calls.append("authenticate")
        headers = getattr(request, "headers", request)
        header = headers.get("authorization") if isinstance(headers, Mapping) else None
        if isinstance(header, str) and header.startswith(_BEARER):
            for actor in self._issued:
                if actor.user_id == header.removeprefix(_BEARER):
                    return actor
        raise self.authentication_error

    def authorize_tenant(
        self,
        actor: object,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Autoriza o dono sobre o restaurante dele, ou levanta a sentinela crua."""
        self.calls.append(f"authorize_tenant({permission},{tenant_id})")
        if permission != PERMISSION_MANAGE_TENANT:
            msg = f"permissão que não autoriza o restaurante: {permission!r}"
            raise ValueError(msg)
        issued = self._issued_actor(actor)
        target = issued.tenant_id if tenant_id is None else tenant_id
        if not target or issued.tenant_id != target:
            raise self.authorization_error
        return AuthorizedTenantScope(tenant_id=TenantId(target), user_id=issued.user_id)

    def authorize_platform(self, actor: object) -> AuthorizedPlatformActor:
        """Autoriza o admin em sessão própria, ou levanta a sentinela crua (L-BG6)."""
        self.calls.append("authorize_platform")
        issued = self._issued_actor(actor)
        if issued.tenant_id is not None:
            raise self.authorization_error
        return AuthorizedPlatformActor(user_id=issued.user_id)

    def _issued_actor(self, actor: object) -> FakeActor:
        if isinstance(actor, FakeActor) and any(actor is a for a in self._issued):
            return actor
        raise self.authorization_error


_conforms: AccessGuard = InMemoryAccessGuard()
