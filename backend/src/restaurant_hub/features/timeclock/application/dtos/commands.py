"""Commands do BC timeclock."""

from dataclasses import dataclass, field

from restaurant_hub.features.timeclock.application.ports.out.access_guard import Actor
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    ClockSourceId,
    EmployeeId,
    PersonRef,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class SyncTimeRecordsCommand:
    """Ler do relógio o que ainda não foi lido."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    source_id: ClockSourceId


@dataclass(frozen=True)
class LinkClockPersonCommand:
    """Ligar uma pessoa do relógio a um registro ativo da unidade.

    Attributes:
        before_first_punch: aceitar também quem está no relógio e ainda não marcou o ponto na
            unidade. Só para quem administra o restaurante inteiro (ADR 7.5.0002).
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    employee_id: EmployeeId
    person_ref: PersonRef = field(repr=False)
    before_first_punch: bool = False


@dataclass(frozen=True)
class UnlinkClockPersonCommand:
    """Desfazer o vínculo do registro. As marcações ficam, sem identificação."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    employee_id: EmployeeId


@dataclass(frozen=True)
class UpdateTolerancesCommand:
    """Trocar as duas tolerâncias do restaurante, em minutos."""

    actor: Actor
    tenant_id: TenantId
    late_minutes: int
    early_leave_minutes: int
