"""Fakes dos três vizinhos que o hub lê: escala, equipe e ponto. Cada um registra o que se pediu."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date

from restaurant_hub.features.hub.application.ports.out.access_guard import Actor
from restaurant_hub.features.hub.domain.value_objects.facts import (
    TeamMember,
    UnitAttendance,
    UnitStaffing,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import TenantId, UnitId

_Address = tuple[TenantId, UnitId]


@dataclass
class InMemoryScheduleRead:
    """A escala por unidade, recortada nos dias pedidos; unidade sem escala não tem dia nenhum."""

    staffing: dict[_Address, UnitStaffing] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    @contextmanager
    def single_reading(self) -> Iterator[None]:
        """Sem banco, não há segunda leitura a poupar (L-HS4)."""
        yield

    def read_staffing(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> UnitStaffing:
        self.calls.append(f"read_staffing({unit_id})")
        found = self.staffing.get((tenant_id, unit_id), UnitStaffing(frozenset(), ()))
        return UnitStaffing(
            frozenset(day for day in found.scheduled_days if first_day <= day <= last_day),
            tuple(d for d in found.demands if first_day <= d.operational_day <= last_day),
        )


@dataclass
class InMemoryStaffRead:
    """A equipe ativa por unidade."""

    teams: dict[_Address, tuple[TeamMember, ...]] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    def list_team(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[TeamMember, ...]:
        self.calls.append(f"list_team({unit_id})")
        return self.teams.get((tenant_id, unit_id), ())


@dataclass
class InMemoryAttendanceRead:
    """O ponto por unidade; sem nada declarado, a unidade não tem relógio."""

    periods: dict[_Address, UnitAttendance] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)
    actors: list[Actor] = field(default_factory=list)

    def read_attendance(
        self, actor: Actor, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> UnitAttendance:
        self.calls.append(f"read_attendance({unit_id})")
        self.actors.append(actor)
        found = self.periods.get(
            (tenant_id, unit_id),
            UnitAttendance((), has_clock=False, covered_until=None, last_synced_at=None),
        )
        return UnitAttendance(
            tuple(f for f in found.facts if first_day <= f.operational_day <= last_day),
            found.has_clock,
            found.covered_until,
            found.last_synced_at,
        )
