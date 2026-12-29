"""Adapter de saída: o `ScheduleReadPort` do hub sobre a fachada de leitura de scheduling.

É o único módulo do hub que importa scheduling, e só a fachada, pelo par nomeado no contrato
`bc-independence` (ADR 8.1.0001). Não calcula nada: horas e dia operacional vêm prontos da escala.
"""

from contextlib import AbstractContextManager
from datetime import date

from restaurant_hub.features.hub.domain.value_objects.facts import (
    DemandedSlots,
    SlotAssignment,
    UnitStaffing,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.scheduling.application.facade import ScheduleReadFacade


class LocalScheduleReadAdapter:
    """O `ScheduleReadPort` sobre a `ScheduleReadFacade`, no mesmo processo."""

    def __init__(self, facade: ScheduleReadFacade) -> None:
        self._facade = facade

    def single_reading(self) -> AbstractContextManager[None]:
        return self._facade.single_reading()

    def read_staffing(
        self, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> UnitStaffing:
        found = self._facade.list_staffed_days(tenant_id, unit_id, first_day, last_day)
        return UnitStaffing(
            scheduled_days=frozenset(found.scheduled_days),
            demands=tuple(
                DemandedSlots(
                    operational_day=demand.operational_day,
                    quantity=demand.quantity,
                    assignments=tuple(
                        SlotAssignment(
                            employee_id=EmployeeId(assignment.employee_id),
                            planned_minutes=assignment.planned_minutes,
                            counts_toward_workload=assignment.counts_toward_workload,
                        )
                        for assignment in demand.assignments
                    ),
                )
                for demand in found.demands
            ),
        )
