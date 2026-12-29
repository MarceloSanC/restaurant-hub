"""Adapter de saída: o `StaffReadPort` do hub sobre a fachada de leitura de staff.

É o único módulo do hub que importa staff, e só a fachada, pelo par nomeado no contrato
`bc-independence` (ADR 8.1.0001). Do registro, só passam o nome e a carga semanal.
"""

from restaurant_hub.features.hub.domain.value_objects.facts import TeamMember
from restaurant_hub.features.hub.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.staff.application.facade import StaffReadFacade


class LocalStaffReadAdapter:
    """O `StaffReadPort` sobre a `StaffReadFacade`, no mesmo processo."""

    def __init__(self, facade: StaffReadFacade) -> None:
        self._facade = facade

    def list_team(self, tenant_id: TenantId, unit_id: UnitId) -> tuple[TeamMember, ...]:
        return tuple(
            TeamMember(
                employee_id=EmployeeId(record.employee_id),
                display_name=record.name,
                weekly_hours=record.weekly_hours,
            )
            for record in self._facade.list_active_records(tenant_id, unit_id)
        )
