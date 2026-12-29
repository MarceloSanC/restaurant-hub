"""A mesa: nome, código, desativação e a abertura do atendimento."""

import pytest

from restaurant_hub.features.ordering.domain.exceptions.errors import (
    InactiveTableError,
    InvalidIdentifierError,
    InvalidTableCodeError,
    InvalidTableNameError,
    TableOccupiedError,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TableServiceId
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from tests.unit.features.ordering.domain.support import CODE, NOW, table

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("name", ["", "  ", "a\x00", "\ud800", "x" * 41])
def test_nome_invalido_e_recusado(name: str) -> None:
    with pytest.raises(InvalidTableNameError):
        table(name=name)


def test_nome_fica_como_foi_digitado() -> None:
    assert table(name=" Varanda 3 ").name == " Varanda 3 "
    assert table(name="x" * 40).name == "x" * 40


@pytest.mark.parametrize("field", ["id", "tenant_id", "unit_id"])
def test_identificador_vazio_e_recusado(field: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        table(**{field: " "})


@pytest.mark.parametrize("value", ["", "a" * 21, "a" * 65, "a" * 21 + "/", "a" * 22 + "\n", "12"])
def test_codigo_curto_ou_fora_da_url_e_recusado_sem_aparecer(value: str) -> None:
    with pytest.raises(InvalidTableCodeError) as excinfo:
        TableCode(value)
    assert not value.strip() or value not in str(excinfo.value)


def test_o_codigo_nao_aparece_no_repr() -> None:
    assert TableCode("Ab-_" + "9" * 60).value == "Ab-_" + "9" * 60
    assert CODE not in repr(table())


def test_editar_muda_so_o_informado() -> None:
    renamed = table().edit(name="13", active=None, occupied=True)
    assert (renamed.name, renamed.active, renamed.code) == ("13", True, TableCode(CODE))
    inactive = table().edit(name=None, active=False, occupied=False)
    assert (inactive.name, inactive.active) == ("12", False)
    assert inactive.edit(name=None, active=True, occupied=False).active
    assert table().edit(name=None, active=True, occupied=True).active


def test_mesa_ocupada_nao_se_desativa() -> None:
    with pytest.raises(TableOccupiedError, match="12"):
        table().edit(name="13", active=False, occupied=True)


def test_trocar_o_codigo_conserva_a_mesa() -> None:
    changed = table(active=False).with_code(TableCode("b" * 22))
    assert changed == table()
    assert (changed.name, changed.active, changed.code.value) == ("12", False, "b" * 22)


def test_abrir_atendimento() -> None:
    opened = table().open_service(TableServiceId("s1"), by="ana", at=NOW)
    assert (opened.id, opened.tenant_id, opened.unit_id, opened.table_id) == (
        "s1",
        "t1",
        "u1",
        "m1",
    )
    assert (opened.opened_by, opened.opened_at, opened.is_open) == ("ana", NOW, True)
    with pytest.raises(InactiveTableError, match="12"):
        table(active=False).open_service(TableServiceId("s1"), by="ana", at=NOW)


def test_igualdade_por_identidade() -> None:
    assert table() == table(name="outra")
    assert table() != table(id="m2")
    assert table() != "m1"
    assert len({table(), table(name="outra")}) == 1
