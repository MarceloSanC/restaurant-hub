"""`SystemPurpose`: conjunto fechado, mapa total e permissões mínimas (ADR 0.0.0037)."""

import pytest

from restaurant_hub.features.identity.domain.value_objects.permission import Permission
from restaurant_hub.features.identity.domain.value_objects.role import Role
from restaurant_hub.features.identity.domain.value_objects.system_purpose import SystemPurpose

pytestmark = pytest.mark.unit

# A lista esperada, explícita: permissão nova numa finalidade é ato revisado.
_EXPECTED: dict[SystemPurpose, frozenset[Permission]] = {
    SystemPurpose.TIMECLOCK_SYNC: frozenset({Permission.MANAGE_ATTENDANCE}),
    SystemPurpose.SALES_SYNC: frozenset({Permission.MANAGE_SALES}),
    SystemPurpose.TABLE_ORDER_SENDING: frozenset({Permission.OPERATE_ORDERING}),
}

_NEVER = frozenset({Permission.MANAGE_PLATFORM, Permission.MANAGE_TENANT, Permission.MANAGE_USERS})


def test_conjunto_fechado_e_mapa_total() -> None:
    assert {purpose.value for purpose in SystemPurpose} == {
        "timeclock_sync",
        "sales_sync",
        "table_order_sending",
    }
    assert {purpose: purpose.permissions for purpose in SystemPurpose} == _EXPECTED


@pytest.mark.parametrize("purpose", list(SystemPurpose))
def test_finalidade_nao_alcanca_plataforma_contas_nem_o_restaurante_inteiro(
    purpose: SystemPurpose,
) -> None:
    assert purpose.permissions.isdisjoint(_NEVER)


def test_finalidade_nao_e_papel_de_conta() -> None:
    assert {role.value for role in Role}.isdisjoint(purpose.value for purpose in SystemPurpose)
