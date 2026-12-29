"""O teto do nome novo de funcionário e de função (issue #451, ADR 0.0.0041)."""

from decimal import Decimal

import pytest

from restaurant_hub.features.staff.domain.entities.employee import Employee
from restaurant_hub.features.staff.domain.entities.job_function import JobFunction
from restaurant_hub.features.staff.domain.exceptions.errors import InvalidNameError
from restaurant_hub.features.staff.domain.value_objects.identifiers import (
    EmployeeId,
    JobFunctionId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.staff.domain.value_objects.workload_profile import FixedSchedule

pytestmark = pytest.mark.unit

_GRAVADO_ANTES = "n" * 500


def _funcionario() -> Employee:
    return Employee(
        id=EmployeeId("e1"),
        tenant_id=TenantId("t1"),
        unit_id=UnitId("u1"),
        name=_GRAVADO_ANTES,
        workload_profile=FixedSchedule(weekly_hours=Decimal(44)),
        shift_preference=None,
        job_function_ids=frozenset({JobFunctionId("f1")}),
    )


@pytest.mark.parametrize(
    "gravado",
    [
        _funcionario(),
        JobFunction(id=JobFunctionId("f1"), tenant_id=TenantId("t1"), name=_GRAVADO_ANTES),
    ],
    ids=["funcionario", "funcao"],
)
def test_o_nome_gravado_antes_do_teto_se_le_e_o_novo_o_respeita(
    gravado: Employee | JobFunction,
) -> None:
    assert gravado.name == _GRAVADO_ANTES
    assert gravado.rename("n" * 120).name == "n" * 120
    with pytest.raises(InvalidNameError, match="120"):
        gravado.rename("n" * 121)
