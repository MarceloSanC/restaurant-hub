"""As leis L-RP1 a L-RP4 e L-SA1 e L-SA2, contra os fakes e o Postgres (Stage 9.7)."""

import pytest

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.support import T1, T2, U1, U2, at, ingredient, kg

pytestmark = pytest.mark.contract


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2"):
        world.ingredients.add(ingredient(id_))
    world.ingredients.add(ingredient("x1", tenant=T2))


def _ponto(
    quantidade: str, id_: str = "i1", unidade: UnitId = U1, tenant: TenantId = T1
) -> ReorderPoint:
    return ReorderPoint(at(id_, unidade, tenant), kg(quantidade))


def _da_unidade(world: World) -> set[ReorderPoint]:
    return set(world.points.list_by_unit(T1, U1))


def test_l_rp1_definir_de_novo_substitui(world: World) -> None:
    for ponto in (_ponto("2"), _ponto("0", "i2"), _ponto("10.125")):
        world.points.save(ponto)

    assert _da_unidade(world) == {_ponto("10.125"), _ponto("0", "i2")}


def test_l_rp2_so_os_da_unidade(world: World) -> None:
    for ponto in (_ponto("1"), _ponto("2", unidade=U2), _ponto("3", "x1", tenant=T2)):
        world.points.save(ponto)

    assert _da_unidade(world) == {_ponto("1")}


def test_l_rp3_o_insumo_precisa_existir_e_o_ponto_some_com_ele(world: World) -> None:
    for alheio in ("nada", "x1"):
        with pytest.raises(IngredientNotFoundError):
            world.points.save(_ponto("1", alheio))
    world.points.save(_ponto("1"))
    world.points.save(_ponto("2", "i2"))

    world.ingredients.delete(T1, IngredientId("i1"))

    assert _da_unidade(world) == {_ponto("2", "i2")}


def test_l_rp4_apagar_tira_so_o_do_endereco_e_repetir_nao_falha(world: World) -> None:
    for ponto in (_ponto("1"), _ponto("2", "i2"), _ponto("3", unidade=U2)):
        world.points.save(ponto)

    for _ in range(2):
        world.points.delete(at("i1"))

    assert _da_unidade(world) == {_ponto("2", "i2")}
    assert world.points.list_by_unit(T1, U2) == (_ponto("3", unidade=U2),)


def test_l_sa1_ligar_e_desligar_so_a_propria_conta(world: World) -> None:
    for conta in ("ana", "ana", "bia"):
        world.alerts.save(T1, U1, conta, enabled=True)
    for _ in range(2):
        world.alerts.save(T1, U1, "ana", enabled=False)

    assert world.alerts.list_subscribers(T1, U1) == {"bia"}


def test_l_sa2_so_as_contas_da_unidade_do_restaurante(world: World) -> None:
    world.alerts.save(T1, U1, "ana", enabled=True)
    world.alerts.save(T1, U2, "bia", enabled=True)
    world.alerts.save(T2, U1, "caio", enabled=True)

    assert world.alerts.list_subscribers(T1, U1) == {"ana"}
    world.alerts.save(T1, U2, "ana", enabled=False)
    assert world.alerts.list_subscribers(T1, U1) == {"ana"}
