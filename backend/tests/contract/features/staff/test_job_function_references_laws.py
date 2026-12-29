"""Leis L-REF1 e L-REF3 do `JobFunctionReferences`: quem cita uma função (issue #194)."""

import pytest

from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    JobFunctionId,
    TenantId,
    UnitId,
)
from tests.contract.features.staff.conftest import JobFunctionReferencesUnderContract

pytestmark = pytest.mark.contract

_A, _B = TenantId("tenant-a"), TenantId("tenant-b")
_U1, _U2 = UnitId("u1"), UnitId("u2")
_CHEF, _BAR = JobFunctionId("chef"), JobFunctionId("bar")


@pytest.mark.parametrize("unit", [_U1, _U2])
def test_l_ref3_conta_em_qualquer_unidade_do_restaurante(
    job_function_references: JobFunctionReferencesUnderContract, unit: UnitId
) -> None:
    job_function_references.cite(_A, unit, _CHEF)
    assert job_function_references.port.is_job_function_referenced(_A, _CHEF) is True


@pytest.mark.parametrize(
    ("tenant", "job_function"),
    [(_B, _CHEF), (_A, _BAR)],
    ids=["outro-restaurante", "outra-funcao"],
)
def test_l_ref3_so_conta_a_mesma_funcao_no_mesmo_restaurante(
    job_function_references: JobFunctionReferencesUnderContract,
    tenant: TenantId,
    job_function: JobFunctionId,
) -> None:
    job_function_references.cite(_A, _U1, _CHEF)
    assert job_function_references.port.is_job_function_referenced(tenant, job_function) is False
