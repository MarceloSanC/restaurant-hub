"""O que a escala cita de staff: o registro alocado e a função pedida (issue #194)."""

from restaurant_hub.features.scheduling.application.facade import ScheduleUsageFacade
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)


class LocalScheduleReferences:
    """`EmployeeReferences` e `JobFunctionReferences` sobre a `ScheduleUsageFacade`."""

    def __init__(self, usage: ScheduleUsageFacade) -> None:
        self._usage = usage

    def is_employee_referenced(
        self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId
    ) -> bool:
        """Alocado em alguma escala da unidade."""
        return self._usage.is_employee_scheduled(tenant_id, unit_id, employee_id)

    def is_job_function_referenced(
        self, tenant_id: TenantId, job_function_id: JobFunctionId
    ) -> bool:
        """Pedida em alguma escala do restaurante."""
        return self._usage.is_job_function_demanded(tenant_id, job_function_id)
