"""As leis L-DT1 a L-DT5 do `DiningTableRepository`, contra o fake e o Postgres.

A metade concorrente de L-DT4 só o banco prova: `test_ordering_concurrency.py`.
"""

import dataclasses

import pytest

from restaurant_hub.features.ordering.application.errors import (
    DiningTableNotFoundError,
    DuplicateTableNameError,
)
from restaurant_hub.features.ordering.domain.entities.dining_table import DiningTable
from restaurant_hub.features.ordering.domain.value_objects.identifiers import TenantId, UnitId
from restaurant_hub.features.ordering.domain.value_objects.table_code import TableCode
from tests.contract.features.ordering.conftest import World
from tests.contract.features.ordering.support import (
    M1,
    T1,
    T2,
    U1,
    U2,
    close_service,
    open_service,
    table,
)

pytestmark = pytest.mark.contract

_NEW_CODE = TableCode("n" * 22)


def _campos(mesa: DiningTable | None) -> tuple[object, ...]:
    assert mesa is not None
    return mesa.id, mesa.tenant_id, mesa.unit_id, mesa.name, mesa.code, mesa.active


def test_l_dt1_a_mesa_volta_inteira(world: World) -> None:
    for original in (table("m1", "Varanda"), dataclasses.replace(table("m2"), active=False)):
        world.tables.add(original)
        assert _campos(world.tables.find_by_id(T1, U1, original.id)) == _campos(original)


def test_l_dt1_nome_repetido_e_recusado_so_na_mesma_unidade(world: World) -> None:
    world.tables.add(dataclasses.replace(table("m1", "12"), active=False))
    world.tables.add(table("m2", "12", unit=U2))
    world.tables.add(table("m3", "12", tenant=T2))

    with pytest.raises(DuplicateTableNameError):
        world.tables.add(table("m4", "12"))

    assert [m.id for m in world.tables.list_by_unit(T1, U1)] == ["m1"]


@pytest.mark.parametrize(("tenant", "unit"), [(T1, U2), (T2, U1)])
def test_l_dt2_mesa_alheia_e_inexistente(world: World, tenant: TenantId, unit: UnitId) -> None:
    world.tables.add(table("m1", "12"))

    assert world.tables.find_by_id(tenant, unit, M1) is None
    assert world.tables.list_by_unit(tenant, unit) == ()
    with pytest.raises(DiningTableNotFoundError):
        world.tables.change(tenant, unit, M1, lambda mesa, _: mesa.with_code(_NEW_CODE))
    lida = world.tables.find_by_id(T1, U1, M1)
    assert lida is not None
    assert lida.code != _NEW_CODE


def test_l_dt3_traz_as_desativadas_em_ordem_de_codepoint(world: World) -> None:
    for id_, name in (("m1", "área"), ("m2", "balcão"), ("m3", "2"), ("m4", "10"), ("m5", "Bar")):
        mesa = dataclasses.replace(table(id_, name), active=name != "Bar")
        world.tables.add(mesa)

    nomes = [m.name for m in world.tables.list_by_unit(T1, U1)]
    assert nomes == ["10", "2", "Bar", "balcão", "área"]


def test_l_dt4_grava_o_que_a_decisao_devolve_e_diz_se_esta_ocupada(world: World) -> None:
    world.tables.add(table("m1", "12"))
    world.tables.add(table("m2", "13"))
    vistos: list[bool] = []

    def muda(mesa: DiningTable, occupied: bool) -> DiningTable:
        vistos.append(occupied)
        return dataclasses.replace(mesa, name="Varanda", code=_NEW_CODE)

    world.tables.change(T1, U1, M1, muda)
    open_service(world, "s0", "m2")  # a de outra mesa não conta
    world.tables.change(T1, U1, M1, muda)
    open_service(world)
    devolvida = world.tables.change(T1, U1, M1, muda)
    close_service(world)
    world.tables.change(
        T1, U1, M1, lambda mesa, occupied: mesa.edit(name=None, active=False, occupied=occupied)
    )

    assert vistos == [False, False, True]
    lida = world.tables.find_by_id(T1, U1, M1)
    assert _campos(lida) == ("m1", "t1", "u1", "Varanda", _NEW_CODE, False)
    assert (devolvida.name, devolvida.code) == ("Varanda", _NEW_CODE)
    assert _campos(world.tables.list_by_unit(T1, U1)[0])[:4] == ("m2", "t1", "u1", "13")


def test_l_dt4_a_recusa_nao_grava(world: World) -> None:
    class Recusa(Exception):
        pass

    def recusa(mesa: DiningTable, occupied: bool) -> DiningTable:
        raise Recusa

    world.tables.add(table("m1", "12"))
    world.tables.add(table("m2", "13"))

    with pytest.raises(Recusa):
        world.tables.change(T1, U1, M1, recusa)
    with pytest.raises(DuplicateTableNameError):
        world.tables.change(T1, U1, M1, lambda mesa, _: dataclasses.replace(mesa, name="13"))
    with pytest.raises(DiningTableNotFoundError):
        world.tables.change(T1, U1, table("nada").id, recusa)

    assert [m.name for m in world.tables.list_by_unit(T1, U1)] == ["12", "13"]


def test_l_dt5_o_codigo_atual_acha_a_mesa_de_qualquer_restaurante(world: World) -> None:
    mesas = [
        table("m1", "12"),
        table("m2", "12", tenant=T2),
        dataclasses.replace(table("m3"), active=False),
    ]
    for mesa in mesas:
        world.tables.add(mesa)

    for mesa in mesas:
        assert _campos(world.tables.find_by_code(mesa.code)) == _campos(mesa)
    assert world.tables.find_by_code(_NEW_CODE) is None

    world.tables.change(T1, U1, M1, lambda mesa, _: mesa.with_code(_NEW_CODE))
    assert world.tables.find_by_code(mesas[0].code) is None
    assert _campos(world.tables.find_by_code(_NEW_CODE))[:3] == ("m1", "t1", "u1")
