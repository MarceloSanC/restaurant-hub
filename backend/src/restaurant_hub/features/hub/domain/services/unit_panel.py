"""A conta do painel de uma unidade (`docs/domain/hub/panels.md`). Pura: não lê nem guarda nada."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from restaurant_hub.features.hub.domain.value_objects.facts import (
    AttendanceFact,
    DemandedSlots,
    TeamMember,
    UnitStaffing,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import EmployeeId
from restaurant_hub.features.hub.domain.value_objects.period import HubPeriod
from restaurant_hub.features.hub.domain.value_objects.unit_panel import (
    AttendanceCount,
    CoverageDay,
    EmployeeHours,
    UnitPanel,
    UsageDay,
)

_DAYS_PER_WEEK: Final = 7
_MINUTES_PER_HOUR: Final = 60


def build_unit_panel(
    period: HubPeriod,
    staffing: UnitStaffing,
    team: Iterable[TeamMember],
    attendance: Iterable[AttendanceFact],
) -> UnitPanel:
    """O painel do período.

    Só entra quem está em `team`: a vaga de quem foi desligado conta como descoberta
    (ADR 4.1.0006).
    """
    members = {member.employee_id: member for member in team}
    facts = [fact for fact in attendance if fact.employee_id in members]
    days = period.days
    demands_of: dict[date, list[DemandedSlots]] = defaultdict(list)
    for demand in staffing.demands:
        demands_of[demand.operational_day].append(demand)
    scheduled = [day for day in days if day in staffing.scheduled_days]
    counts = Counter((fact.operational_day, fact.status) for fact in facts)
    return UnitPanel(
        days_without_schedule=len(days) - len(scheduled),
        coverage=tuple(
            _coverage(day, demands_of[day], members)
            if day in staffing.scheduled_days
            else CoverageDay(day, None, None)
            for day in days
        ),
        usage=tuple(
            _usage(day, demands_of[day], members)
            if day in staffing.scheduled_days
            else UsageDay(day, None, None, None)
            for day in days
        ),
        hours=_hours(
            members.values(),
            [demand for day in scheduled for demand in demands_of[day]],
            facts,
            len(scheduled),
        ),
        attendance=tuple(
            AttendanceCount(day, status, count) for (day, status), count in sorted(counts.items())
        ),
    )


def _coverage(
    day: date, demands: Iterable[DemandedSlots], members: Mapping[EmployeeId, TeamMember]
) -> CoverageDay:
    """Gente a mais numa vaga não cobre a falta em outra: o preenchido para no pedido."""
    demanded = filled = 0
    for demand in demands:
        present = sum(1 for slot in demand.assignments if slot.employee_id in members)
        demanded += demand.quantity
        filled += min(demand.quantity, present)
    return CoverageDay(day, demanded, filled)


def _usage(
    day: date, demands: Iterable[DemandedSlots], members: Mapping[EmployeeId, TeamMember]
) -> UsageDay:
    fixed = extra = on_demand = 0
    for demand in demands:
        for slot in demand.assignments:
            member = members.get(slot.employee_id)
            if member is None:
                continue
            if member.weekly_hours is None:
                on_demand += slot.planned_minutes
            elif slot.counts_toward_workload:
                fixed += slot.planned_minutes
            else:
                extra += slot.planned_minutes
    return UsageDay(day, fixed, extra, on_demand)


def _hours(
    members: Iterable[TeamMember],
    demands: Iterable[DemandedSlots],
    facts: Iterable[AttendanceFact],
    scheduled_days: int,
) -> tuple[EmployeeHours, ...]:
    """Uma linha por pessoa, por nome. Quem é sob demanda só aparece se foi escalado ou bateu."""
    planned: Counter[EmployeeId] = Counter()
    extra: Counter[EmployeeId] = Counter()
    for demand in demands:
        for slot in demand.assignments:
            planned[slot.employee_id] += slot.planned_minutes
            if not slot.counts_toward_workload:
                extra[slot.employee_id] += slot.planned_minutes
    facts_of: dict[EmployeeId, list[AttendanceFact]] = defaultdict(list)
    for fact in facts:
        facts_of[fact.employee_id].append(fact)
    return tuple(
        _employee_hours(
            member,
            facts_of[member.employee_id],
            planned=planned[member.employee_id] if scheduled_days else None,
            extra=extra[member.employee_id] if scheduled_days else None,
            scheduled_days=scheduled_days,
        )
        for member in sorted(members, key=lambda m: (m.display_name.casefold(), m.employee_id))
        if member.weekly_hours is not None
        or planned[member.employee_id]
        or facts_of[member.employee_id]
    )


def _employee_hours(
    member: TeamMember,
    facts: list[AttendanceFact],
    *,
    planned: int | None,
    extra: int | None,
    scheduled_days: int,
) -> EmployeeHours:
    shifts = [(f.planned_minutes, f.worked_minutes) for f in facts if f.planned_minutes is not None]
    known = [(due, done) for due, done in shifts if done is not None]
    unscheduled = [
        fact.worked_minutes
        for fact in facts
        if fact.planned_minutes is None and fact.worked_minutes is not None
    ]
    return EmployeeHours(
        employee_id=member.employee_id,
        display_name=member.display_name,
        on_demand=member.weekly_hours is None,
        contracted_minutes=_contracted(member.weekly_hours, scheduled_days),
        scheduled_minutes=planned,
        extra_period_minutes=extra,
        worked_minutes=sum(done for _, done in known) if known else None,
        compared_minutes=sum(due for due, _ in known),
        unknown_shifts=len(shifts) - len(known),
        unscheduled_minutes=sum(unscheduled) if unscheduled else None,
    )


def _contracted(weekly_hours: Decimal | None, scheduled_days: int) -> int | None:
    """A carga dos dias com escala: a semana ainda sem escala faria todos parecerem com folga."""
    if weekly_hours is None or not scheduled_days:
        return None
    minutes = weekly_hours * _MINUTES_PER_HOUR * scheduled_days / _DAYS_PER_WEEK
    return int(minutes.to_integral_value(rounding=ROUND_HALF_UP))
