"""Leis L-REF1 e L-REF2 do `EmployeeReferences`: quem cita um registro (issue #194).

O fake e um adapter por vizinho, sobre a fachada e o repositório Postgres dele. Os casos que são só
da consulta do vizinho (alocação retirada, escala antiga) moram nas leis do repositório dele.
"""

import pytest

from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from tests.contract.features.staff.conftest import EmployeeReferencesUnderContract

pytestmark = pytest.mark.contract

_A, _B = TenantId("tenant-a"), TenantId("tenant-b")
_U1, _U2 = UnitId("u1"), UnitId("u2")
_ANA, _BIA = EmployeeId("ana"), EmployeeId("bia")


def test_l_ref1_registro_citado_conta(
    employee_references: EmployeeReferencesUnderContract,
) -> None:
    employee_references.cite(_A, _U1, _ANA)
    assert employee_references.port.is_employee_referenced(_A, _U1, _ANA) is True


def test_l_ref1_ninguem_citado_nao_conta(
    employee_references: EmployeeReferencesUnderContract,
) -> None:
    assert employee_references.port.is_employee_referenced(_A, _U1, _ANA) is False


@pytest.mark.parametrize(
    ("tenant", "unit", "employee"),
    [(_B, _U1, _ANA), (_A, _U2, _ANA), (_A, _U1, _BIA)],
    ids=["outro-restaurante", "outra-unidade", "outro-registro"],
)
def test_l_ref2_so_conta_a_citacao_do_mesmo_endereco(
    employee_references: EmployeeReferencesUnderContract,
    tenant: TenantId,
    unit: UnitId,
    employee: EmployeeId,
) -> None:
    employee_references.cite(_A, _U1, _ANA)
    assert employee_references.port.is_employee_referenced(tenant, unit, employee) is False
