"""Fake in-memory do `AccessGuard` de timeclock; a forma do fake dos outros BCs.

Concede por alvo exato, emite os próprios atores (`issue`), recusa com sentinelas por
identidade (L-TG1) e registra as chamadas em `calls`, para provar "nada antes da decisão".
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from restaurant_hub.features.timeclock.application.ports.out.access_guard import (
    TENANT_WIDE_PERMISSIONS,
    AccessGuard,
    AuthorizedScope,
    AuthorizedTenantScope,
)
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId

_BEARER = "Bearer "


class FakeAuthorizationRejected(Exception):
    """Sentinela de recusa — tipo **do fake**, não de identity (L-TG1)."""


class FakeAuthenticationRejected(Exception):
    """Sentinela de credencial inválida — tipo **do fake** (L-TG1)."""


@dataclass(frozen=True)
class FakeActor:
    """Credencial verificada, na forma mínima que as leis exigem.

    Attributes:
        user_id: o sujeito autenticado (L-TG4). Vazio reproduz um token defeituoso.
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
        ator = FakeActor(user_id=user_id, tenant_id=tenant_id)
        self._issued.append(ator)
        return ator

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
        for ator in self._issued:
            if ator.user_id == subject:
                return ator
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
        if not isinstance(actor, FakeActor) or not any(actor is a for a in self._issued):
            raise self.authorization_error
        # L-TG2/L-TG4/L-TG5 antes da concessão: ator sem tenant ou sem sujeito é negado
        # mesmo com o alvo concedido — e com o tenant omitido também.
        if not actor.tenant_id or not actor.user_id.strip():
            raise self.authorization_error
        target_tenant = actor.tenant_id if tenant_id is None else tenant_id
        # L-TG2 — alvo vazio nunca é concedido (nada de escopo com `""`).
        if not target_tenant.strip() or not unit_id.strip():
            raise self.authorization_error
        if actor.tenant_id != target_tenant:
            raise self.authorization_error
        if (permission, target_tenant, unit_id) not in self.grants:
            raise self.authorization_error
        return AuthorizedScope(
            tenant_id=TenantId(target_tenant), unit_id=UnitId(unit_id), user_id=actor.user_id
        )

    def authorize_tenant(
        self,
        actor: object,
        permission: str,
        *,
        tenant_id: str | None = None,
    ) -> AuthorizedTenantScope:
        """Autoriza o restaurante para a permissão tenant-wide, ou levanta (L-TG6)."""
        self.calls.append(f"authorize_tenant({permission},{tenant_id})")
        if permission not in TENANT_WIDE_PERMISSIONS:
            msg = f"permissão não é tenant-wide: {permission!r}"
            raise ValueError(msg)
        if not isinstance(actor, FakeActor) or not any(actor is a for a in self._issued):
            raise self.authorization_error
        if not actor.tenant_id or not actor.user_id.strip():
            raise self.authorization_error
        target_tenant = actor.tenant_id if tenant_id is None else tenant_id
        if not target_tenant.strip() or actor.tenant_id != target_tenant:
            raise self.authorization_error
        if (permission, target_tenant) not in self.tenant_grants:
            raise self.authorization_error
        return AuthorizedTenantScope(tenant_id=TenantId(target_tenant), user_id=actor.user_id)


_conforms: AccessGuard = InMemoryAccessGuard()
