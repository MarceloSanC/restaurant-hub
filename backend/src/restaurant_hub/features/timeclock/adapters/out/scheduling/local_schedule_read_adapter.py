"""Adapter de saída: o `ScheduleReadPort` sobre a fachada de leitura de scheduling.

É o único módulo de timeclock que importa scheduling, e só a fachada, pelo par nomeado no
contrato `bc-independence` (ADR 7.4.0002). Traduz os primitivos dela para os tipos do ponto e
não calcula nada: horas e dia operacional vêm prontos da escala.
"""

from datetime import date

from restaurant_hub.features.scheduling.application.facade import (
    PlannedAssignment,
    ScheduleReadFacade,
)
from restaurant_hub.features.timeclock.application.ports.out.schedule_read_port import (
    PlannedPeriod,
)
from restaurant_hub.features.timeclock.domain.value_objects.day_cutoffs import DayCutoffs
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    AssignmentId,
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.domain.value_objects.planned_shift import PlannedShift


class LocalScheduleReadAdapter:
    """O `ScheduleReadPort` sobre a `ScheduleReadFacade`, no mesmo processo."""

    def __init__(self, facade: ScheduleReadFacade) -> None:
        self._facade = facade

    def list_planned(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> PlannedPeriod:
        planned = self._facade.list_planned_days(tenant_id, unit_id, first_day, last_day)
        return PlannedPeriod(
            shifts=tuple(_shift(assignment) for assignment in planned.assignments),
            cutoffs=DayCutoffs(current=planned.current_cutoff, by_day=planned.cutoff_by_day),
        )


def _shift(assignment: PlannedAssignment) -> PlannedShift:
    return PlannedShift(
        assignment_id=AssignmentId(assignment.assignment_id),
        employee_id=EmployeeId(assignment.employee_id),
        job_function_id=JobFunctionId(assignment.job_function_id),
        operational_day=assignment.operational_day,
        start=assignment.start,
        end=assignment.end,
        break_minutes=assignment.break_minutes,
        planned_minutes=assignment.planned_minutes,
    )
