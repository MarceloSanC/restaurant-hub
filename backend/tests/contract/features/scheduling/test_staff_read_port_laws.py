"""Leis L-ST1…L-ST8 do `StaffReadPort` (concept 4.3 §4; CA21).

L-ST6 é da issue #209, L-ST7 da Stage 4.6 e L-ST8 da Stage 5.2.

Parametrizada por implementação: nesta Stage só o fake; a 4.4 acrescenta o adapter
real ao `params` da fixture `mundo` (precedente 3.5). O mundo semeado é o mesmo para
toda implementação: dois tenants, duas unidades, ativos, um desligado, vínculos de
login, catálogo e habilitação de função por unidade.
"""

import dataclasses

import pytest

from restaurant_hub.features.scheduling.application.ports.out.staff_read_port import (
    StaffMember,
    StaffReadPort,
)
from restaurant_hub.features.scheduling.domain.value_objects.day_part import DayPart
from restaurant_hub.features.scheduling.domain.value_objects.identifiers import (
    EmployeeId,
    TenantId,
    UnitId,
)
from tests.contract.features.scheduling.conftest import T1 as _T1
from tests.contract.features.scheduling.conftest import T2 as _T2
from tests.contract.features.scheduling.conftest import U1 as _U1
from tests.contract.features.scheduling.conftest import U2 as _U2
from tests.contract.features.scheduling.conftest import staff_member as _membro

pytestmark = pytest.mark.contract


def _ids(membros: tuple[StaffMember, ...]) -> set[str]:
    return {m.employee_id for m in membros}


def test_l_st2_quadro_ativo_e_todos_os_ativos_da_unidade_e_so_eles(mundo: StaffReadPort) -> None:
    assert _ids(mundo.list_active_members(_T1, _U1)) == {"ana", "bia"}


def test_l_st1_nenhuma_leitura_cruza_unidade_ou_tenant(mundo: StaffReadPort) -> None:
    assert _ids(mundo.list_active_members(_T1, _U2)) == {"ana-u2"}
    assert _ids(mundo.list_active_members(_T2, _U1)) == {"dani"}
    assert mundo.list_active_members(_T2, _U2) == ()


def test_l_st3_lote_devolve_os_da_unidade_ativos_ou_nao_e_omite_os_demais(
    mundo: StaffReadPort,
) -> None:
    pedidos = frozenset({EmployeeId(e) for e in ("ana", "caio", "ana-u2", "dani", "zé")})
    devolvidos = mundo.list_members(_T1, _U1, pedidos)
    assert _ids(devolvidos) == {"ana", "caio"}
    assert {m.employee_id: m.active for m in devolvidos} == {"ana": True, "caio": False}


def test_l_st3_lote_vazio_devolve_vazio(mundo: StaffReadPort) -> None:
    assert mundo.list_members(_T1, _U1, frozenset()) == ()


def test_l_st4_vinculo_de_login_na_unidade_ativos_ou_nao(mundo: StaffReadPort) -> None:
    assert _ids(mundo.list_members_of_user(_T1, _U1, "user-ana")) == {"ana"}
    assert _ids(mundo.list_members_of_user(_T1, _U1, "user-caio")) == {"caio"}
    assert _ids(mundo.list_members_of_user(_T1, _U2, "user-ana")) == {"ana-u2"}
    assert mundo.list_members_of_user(_T1, _U1, "user-outro") == ()


def test_l_st5_catalogo_e_o_do_tenant_e_so_ele(mundo: StaffReadPort) -> None:
    assert {f.job_function_id: f.name for f in mundo.list_job_functions(_T1)} == {
        "cozinheiro": "Cozinheiro",
        "atendente": "Atendente",
    }
    assert {f.job_function_id for f in mundo.list_job_functions(_T2)} == {"garcom", "barman"}


def test_l_st6_funcoes_da_unidade_sao_as_habilitadas_nela_e_so_elas(mundo: StaffReadPort) -> None:
    """Todas as unidades entra em toda unidade; o conjunto, só nas que nomeia; sem cruzar tenant."""

    def _funcoes(tenant: TenantId, unidade: UnitId) -> dict[str, str]:
        return {f.job_function_id: f.name for f in mundo.list_unit_job_functions(tenant, unidade)}

    assert _funcoes(_T1, _U1) == {"cozinheiro": "Cozinheiro"}
    assert _funcoes(_T1, _U2) == {"cozinheiro": "Cozinheiro", "atendente": "Atendente"}
    assert _funcoes(_T2, _U1) == {"garcom": "Garçom"}
    assert _funcoes(_T2, _U2) == {"garcom": "Garçom", "barman": "Barman"}


def test_os_valores_do_registro_chegam_inteiros(mundo: StaffReadPort) -> None:
    (ana,) = mundo.list_members(_T1, _U1, frozenset({EmployeeId("ana")}))
    assert ana == dataclasses.replace(_membro("ana", _U1), user_id="user-ana")


def test_l_st7_o_registro_leva_o_login_vinculado_ou_none(mundo: StaffReadPort) -> None:
    """Stage 4.6 (ADR 4.6.0001): o e-mail da publicação acha o destinatário por este campo."""
    registros = mundo.list_members(
        _T1, _U1, frozenset({EmployeeId("ana"), EmployeeId("bia"), EmployeeId("caio")})
    )
    assert {m.employee_id: m.user_id for m in registros} == {
        "ana": "user-ana",
        "bia": None,
        "caio": "user-caio",
    }


def test_l_st8_o_registro_leva_a_preferencia_de_turno_ou_none(mundo: StaffReadPort) -> None:
    """Stage 5.2 (ADR 5.2.0001): o auto-preenchimento lê a preferência daqui."""
    registros = mundo.list_members(
        _T1, _U1, frozenset({EmployeeId("ana"), EmployeeId("bia"), EmployeeId("caio")})
    )
    assert {m.employee_id: m.shift_preference for m in registros} == {
        "ana": None,
        "bia": frozenset({DayPart.NIGHT, DayPart.OVERNIGHT}),
        "caio": frozenset({DayPart.MORNING}),
    }
    ativos = {m.employee_id: m.shift_preference for m in mundo.list_active_members(_T1, _U1)}
    assert ativos == {"ana": None, "bia": frozenset({DayPart.NIGHT, DayPart.OVERNIGHT})}
