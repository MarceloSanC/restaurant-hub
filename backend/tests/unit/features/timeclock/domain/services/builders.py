"""Construtores dos testes de conciliação: horário `HH:MM` contado a partir de um dia base."""

from collections.abc import Sequence
from datetime import date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo

from restaurant_hub.features.timeclock.domain.services.reconciliation import (
    ReconciliationInput,
    reconcile,
)
from restaurant_hub.features.timeclock.domain.value_objects.attendance import AttendanceReport
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift
from restaurant_hub.features.timeclock.domain.value_objects.tolerance_config import (
    ToleranceConfig,
)

SAO_PAULO = ZoneInfo("America/Sao_Paulo")
DAY = date(2026, 12, 7)
NEXT_DAY = DAY + timedelta(days=1)
EMPLOYEE = EmployeeId("e1")
CUTOFFS = DayCutoffs(current=time(5))


def wall(clock: str, day: date = DAY) -> datetime:
    """`"16:00"` no dia; `"+02:00"` é a madrugada seguinte."""
    if clock.startswith("+"):
        return wall(clock[1:], day + timedelta(days=1))
    return datetime.combine(day, time.fromisoformat(clock))


def at(clock: str, day: date = DAY, zone: tzinfo = SAO_PAULO) -> datetime:
    """O instante de um horário da unidade."""
    return wall(clock, day).replace(tzinfo=zone)


def shift(start: str, end: str, day: date = DAY, break_minutes: int = 0) -> PlannedShift:
    """Turno do dia operacional `day`."""
    begins, ends = wall(start, day), wall(end, day)
    return PlannedShift(
        assignment_id=AssignmentId(f"{day}-{start}-{end}"),
        employee_id=EMPLOYEE,
        job_function_id=JobFunctionId("f1"),
        operational_day=day,
        start=begins,
        end=ends,
        break_minutes=break_minutes,
        planned_minutes=(ends - begins) // timedelta(minutes=1) - break_minutes,
    )


def report(  # noqa: PLR0913 — cada parâmetro é um eixo dos exemplos
    shifts: Sequence[PlannedShift],
    punches: Sequence[datetime],
    *,
    covered_until: datetime | None = None,
    never_synced: bool = False,
    first_day: date = DAY,
    last_day: date = DAY,
    zone: tzinfo = SAO_PAULO,
    cutoffs: DayCutoffs = CUTOFFS,
    tolerances: ToleranceConfig | None = None,
) -> AttendanceReport:
    """Concilia; sem `covered_until`, tudo já chegou."""
    everything = datetime(2030, 1, 1, tzinfo=SAO_PAULO)
    return reconcile(
        ReconciliationInput(
            employee_id=EMPLOYEE,
            first_day=first_day,
            last_day=last_day,
            shifts=tuple(shifts),
            punches=tuple(punches),
            cutoffs=cutoffs,
            zone=zone,
            tolerances=tolerances or ToleranceConfig.default(),
            covered_until=None if never_synced else covered_until or everything,
        )
    )
