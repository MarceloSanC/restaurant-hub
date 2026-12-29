"""Adapter de saída: o `AttendanceReadPort` do hub sobre a fachada de leitura de timeclock.

É o único módulo do hub que importa timeclock, e só a fachada, pelo par nomeado no contrato
`bc-independence` (ADR 8.1.0001). A conciliação vem pronta: nada aqui olha marcação.
"""

from datetime import date

from restaurant_hub.features.hub.application.ports.out.access_guard import Actor
from restaurant_hub.features.hub.domain.value_objects.facts import (
    AttendanceFact,
    ShiftStatus,
    UnitAttendance,
)
from restaurant_hub.features.hub.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.application.facade import AttendanceReadFacade


class LocalAttendanceReadAdapter:
    """O `AttendanceReadPort` sobre a `AttendanceReadFacade`, no mesmo processo."""

    def __init__(self, facade: AttendanceReadFacade) -> None:
        self._facade = facade

    def read_attendance(
        self, actor: Actor, tenant_id: TenantId, unit_id: UnitId, first_day: date, last_day: date
    ) -> UnitAttendance:
        found = self._facade.read_period(actor, tenant_id, unit_id, first_day, last_day)
        return UnitAttendance(
            facts=tuple(
                AttendanceFact(
                    employee_id=EmployeeId(entry.employee_id),
                    operational_day=entry.operational_day,
                    status=ShiftStatus(entry.status),
                    planned_minutes=entry.planned_minutes,
                    worked_minutes=entry.worked_minutes,
                )
                for entry in found.entries
            ),
            has_clock=found.has_clock,
            covered_until=found.covered_until,
            last_synced_at=found.last_synced_at,
        )
