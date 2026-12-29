"""Fake dos dois ports de consulta reversa: um conjunto do que está citado (issue #194)."""

from restaurant_hub.features.staff.application.ports.out.record_references import (
    EmployeeReferences,
    JobFunctionReferences,
)
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)


class InMemoryRecordReferences:
    """O que um vizinho cita. Nasce sem citar nada; `calls` registra cada pergunta."""

    def __init__(self) -> None:
        self._employees: set[tuple[TenantId, UnitId, EmployeeId]] = set()
        self._job_functions: set[tuple[TenantId, JobFunctionId]] = set()
        self.calls: list[str] = []

    def cite_employee(self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId) -> None:
        self._employees.add((tenant_id, unit_id, employee_id))

    def cite_job_function(self, tenant_id: TenantId, job_function_id: JobFunctionId) -> None:
        self._job_functions.add((tenant_id, job_function_id))

    def is_employee_referenced(
        self, tenant_id: TenantId, unit_id: UnitId, employee_id: EmployeeId
    ) -> bool:
        self.calls.append("is_employee_referenced")
        return (tenant_id, unit_id, employee_id) in self._employees

    def is_job_function_referenced(
        self, tenant_id: TenantId, job_function_id: JobFunctionId
    ) -> bool:
        self.calls.append("is_job_function_referenced")
        return (tenant_id, job_function_id) in self._job_functions


def _conforms(references: InMemoryRecordReferences) -> None:
    _employees: EmployeeReferences = references
    _job_functions: JobFunctionReferences = references
