"""Queries do BC timeclock."""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.timeclock.application.ports.out.access_guard import Actor
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class GetAttendanceQuery:
    """O previsto contra o realizado da unidade, de `first_day` a `last_day`, inclusive.

    Attributes:
        employee_id: só as linhas deste registro; `None` = todos.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    first_day: date
    last_day: date
    employee_id: EmployeeId | None = None


@dataclass(frozen=True)
class ListClockPeopleQuery:
    """As pessoas do relógio que são da unidade.

    Attributes:
        include_never_punched: trazer também quem está no relógio e nunca marcou o ponto aqui.
            Só para quem administra o restaurante inteiro (ADR 7.5.0002).
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    include_never_punched: bool = False


@dataclass(frozen=True)
class GetTolerancesQuery:
    """As tolerâncias do restaurante."""

    actor: Actor
    tenant_id: TenantId
