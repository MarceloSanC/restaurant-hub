"""Adapter de saída: o `StaffReadPort` de timeclock sobre a fachada de leitura de staff.

É o único módulo de timeclock que importa staff, e só a fachada, pelo par nomeado no contrato
`bc-independence` (ADR 7.4.0002). Do registro, só passa o que o ponto mostra: o nome atual e se
está ativo. Não autoriza: o use case já autorizou.
"""

from restaurant_hub.features.staff.application.facade import StaffReadFacade
from restaurant_hub.features.timeclock.application.ports.out.staff_read_port import StaffMember
from restaurant_hub.features.timeclock.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)


class LocalStaffReadAdapter:
    """O `StaffReadPort` sobre a `StaffReadFacade`, no mesmo processo."""

    def __init__(self, facade: StaffReadFacade) -> None:
        self._facade = facade

    def list_members(
        self, tenant_id: TenantId, unit_id: UnitId, employee_ids: frozenset[EmployeeId]
    ) -> tuple[StaffMember, ...]:
        records = self._facade.list_records(
            tenant_id, unit_id, frozenset(str(employee_id) for employee_id in employee_ids)
        )
        return tuple(
            StaffMember(
                employee_id=EmployeeId(record.employee_id),
                display_name=record.name,
                active=record.active,
            )
            for record in records
        )
