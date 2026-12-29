"""Queries do BC timeclock."""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.timeclock.application.ports.out.access_guard import Actor
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import TenantId, UnitId


@dataclass(frozen=True)
class GetAttendanceQuery:
    """O previsto contra o realizado da unidade, de `first_day` a `last_day`, inclusive."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    first_day: date
    last_day: date


@dataclass(frozen=True)
class ListClockPeopleQuery:
    """As pessoas que já marcaram o ponto na unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId


@dataclass(frozen=True)
class GetTolerancesQuery:
    """As tolerâncias do restaurante."""

    actor: Actor
    tenant_id: TenantId
