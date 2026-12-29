"""Arranjo das leis da consulta reversa: o que cada vizinho grava para citar staff (issue #194)."""

from datetime import UTC, date, datetime, time, timedelta

from restaurant_hub.features.scheduling.application.ports.out.schedule_repository import (
    ScheduleChange,
    ScheduleRepository,
)
from restaurant_hub.features.scheduling.domain.entities.schedule import Schedule
from restaurant_hub.features.scheduling.domain.value_objects import identifiers as scheduling
from restaurant_hub.features.scheduling.domain.value_objects.demand_quantity import DemandQuantity
from restaurant_hub.features.scheduling.domain.value_objects.operational_calendar import (
    OperationalCalendar,
)
from restaurant_hub.features.scheduling.domain.value_objects.schedule_period import SchedulePeriod
from restaurant_hub.features.scheduling.domain.value_objects.time_range import TimeRange
from restaurant_hub.features.timeclock.application.ports.out.clock_person_link_repository import (
    ClockPersonLinkRepository,
)
from restaurant_hub.features.timeclock.domain.entities.clock_person_link import ClockPersonLink
from restaurant_hub.features.timeclock.domain.value_objects import identifiers as timeclock

_MONDAY = date(2026, 11, 2)
_CREATED = ScheduleChange(
    author_user_id="user-ger",
    occurred_at=datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
    previous_version=None,
    operations=(),
    acknowledged=(),
)


def schedule_demanding(
    schedules: ScheduleRepository,
    tenant_id: str,
    unit_id: str,
    *,
    job_function_id: str = "chef",
    employee_id: str | None = None,
) -> None:
    """Grava uma escala com uma vaga da função e, se pedido, o registro alocado nela."""
    start = datetime.combine(_MONDAY, time(10))
    demand = scheduling.ShiftDemandId("d1")
    schedule = (
        Schedule(
            id=scheduling.ScheduleId("s1"),
            tenant_id=scheduling.TenantId(tenant_id),
            unit_id=scheduling.UnitId(unit_id),
            period=SchedulePeriod(first_day=_MONDAY),
            calendar=OperationalCalendar.default(),
        )
        .enable_band(
            scheduling.ShiftBandId("b1"), TimeRange(start=start, end=start + timedelta(hours=4))
        )
        .declare_demand(
            demand,
            scheduling.ShiftBandId("b1"),
            scheduling.JobFunctionId(job_function_id),
            DemandQuantity(1),
        )
    )
    if employee_id is not None:
        schedule = schedule.assign(
            scheduling.AssignmentId("a1"), demand, scheduling.EmployeeId(employee_id)
        )
    schedules.add(schedule, _CREATED)


def link_to_the_clock(
    links: ClockPersonLinkRepository, tenant_id: str, unit_id: str, employee_id: str
) -> None:
    """Liga o registro a uma pessoa do relógio."""
    links.add(
        ClockPersonLink(
            timeclock.TenantId(tenant_id),
            timeclock.UnitId(unit_id),
            timeclock.PersonRef("pessoa-1"),
            timeclock.EmployeeId(employee_id),
        )
    )
