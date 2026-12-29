"""Fake in-memory do `AccessGuard` e do `UnitDirectory` do hub: atores, unidades e concessões.

Recusa com sentinelas próprias (L-HG1) e registra as chamadas em `calls`, para provar que nada é
lido antes da decisão.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from restaurant_hub.features.hub.application.ports.out.access_guard import (
    AccessGuard,
    AuthorizedScope,
)
from restaurant_hub.features.hub.application.ports.out.unit_directory import UnitDirectory
from restaurant_hub.features.hub.domain.value_objects.facts import UnitRef
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId

_BEARER = "Bearer "


class FakeAuthorizationRejected(Exception):
    """Sentinela de recusa — tipo **do fake**, não de identity (L-HG1)."""


class FakeAuthenticationRejected(Exception):
    """Sentinela de credencial inválida — tipo **do fake** (L-HG1)."""


@dataclass(frozen=True)
class FakeActor:
    """Credencial verificada; `whole_tenant` reproduz a permissão que vale no restaurante todo."""

    user_id: str
    tenant_id: str | None
    whole_tenant: bool = False


@dataclass
class InMemoryAccessGuard:
    """Guard configurável por ator: o que ele enxerga e o que pode em cada unidade."""

    calls: list[str] = field(default_factory=list)
    _issued: list[FakeActor] = field(default_factory=list)
    _visible: dict[str, list[UnitRef]] = field(default_factory=dict)
    _grants: set[tuple[str, str, str]] = field(default_factory=set)

    def issue(
        self, user_id: str, tenant_id: str | None, *, whole_tenant: bool = False
    ) -> FakeActor:
        """Emite um ator — o equivalente, no fake, a autenticar um token."""
        actor = FakeActor(user_id, tenant_id, whole_tenant)
        self._issued.append(actor)
        return actor

    def show(self, actor: FakeActor, unit: UnitRef, *permissions: str) -> None:
        """Torna `unit` visível ao ator, com as permissões dadas nela."""
        self._visible.setdefault(actor.user_id, []).append(unit)
        self._grants |= {(actor.user_id, permission, unit.unit_id) for permission in permissions}

    def authenticate(self, request: object) -> FakeActor:
        """O ator emitido cujo sujeito o cabeçalho nomeia, ou a sentinela crua."""
        self.calls.append("authenticate")
        headers = getattr(request, "headers", request)
        value = headers.get("authorization") if isinstance(headers, Mapping) else None
        for actor in self._issued:
            if value == f"{_BEARER}{actor.user_id}":
                return actor
        raise FakeAuthenticationRejected

    def authorize(
        self,
        actor: object,
        permission: str,
        *,
        tenant_id: str | None = None,
        unit_id: str | None,
    ) -> AuthorizedScope:
        """As leis L-HG2 a L-HG4 sobre o que `show` declarou."""
        self.calls.append(f"authorize({permission}, {unit_id})")
        if actor not in self._issued or not isinstance(actor, FakeActor) or not actor.tenant_id:
            raise FakeAuthorizationRejected
        if tenant_id not in (None, actor.tenant_id):
            raise FakeAuthorizationRejected
        granted = (
            actor.whole_tenant
            if unit_id is None
            else (actor.user_id, permission, unit_id) in self._grants
        )
        if not granted:
            raise FakeAuthorizationRejected
        return AuthorizedScope(TenantId(actor.tenant_id))

    def visible_units(self, actor: object) -> tuple[UnitRef, ...]:
        """L-HU1 e L-HU2: as declaradas com `show`, com ou sem permissão nelas."""
        self.calls.append("visible_units")
        assert isinstance(actor, FakeActor)
        return tuple(
            sorted(self._visible.get(actor.user_id, []), key=lambda u: (u.name, u.unit_id))
        )


def _conforms(guard: InMemoryAccessGuard) -> tuple[AccessGuard, UnitDirectory]:
    """Conferido pelo mypy: o fake tem a forma dos dois ports."""
    return guard, guard
