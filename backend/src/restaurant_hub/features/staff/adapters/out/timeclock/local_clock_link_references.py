"""O que o ponto cita de staff: o registro ligado a uma pessoa do relógio (issue #194)."""

from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.timeclock.application.facade import ClockLinkUsageFacade


class LocalClockLinkReferences:
    """`EmployeeReferences` sobre a `ClockLinkUsageFacade`."""

    def __init__(self, usage: ClockLinkUsageFacade) -> None:
        self._usage = usage

    def is_employee_referenced(
        self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId
    ) -> bool:
        """Ligado a uma pessoa do relógio na unidade."""
        return self._usage.is_employee_linked(tenant_id, unit_id, employee_id)
