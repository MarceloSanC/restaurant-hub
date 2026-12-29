"""As leis L-SL1 a L-SL4 do `SupplierItemLinkRepository`, contra o fake e o Postgres."""

import pytest

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import (
    SupplierItemDecision,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.invoice_support import link, mark
from tests.contract.features.inventory.support import T1, T2, U1, U2, ingredient
from tests.fakes.features.inventory.nfe_builder import OTHER_SUPPLIER, SUPPLIER

pytestmark = pytest.mark.contract


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2"):
        world.ingredients.add(ingredient(id_))
    world.ingredients.add(ingredient("x1", tenant=T2))


def _da_unidade(world: World) -> set[SupplierItemDecision]:
    return set(world.links.list_by_supplier(T1, U1, SUPPLIER))


def test_l_sl1_ligar_de_novo_substitui_o_insumo_e_o_fator(world: World) -> None:
    world.links.save(link(factor="20"))
    world.links.save(link("FAR-25"))
    world.links.save(link(ingredient_id="i2", factor="0.000001"))

    assert _da_unidade(world) == {link(ingredient_id="i2", factor="0.000001"), link("FAR-25")}


def test_l_sl2_so_as_da_unidade_e_do_fornecedor(world: World) -> None:
    world.links.save(link())
    for outra in (
        link("OUTRO", supplier=OTHER_SUPPLIER),
        link("OUTRA", unit=U2),
        link("ALHEIA", "x1", tenant=T2),
    ):
        world.links.save(outra)

    assert _da_unidade(world) == {link()}


def test_l_sl3_o_insumo_precisa_existir_e_a_ligacao_some_com_ele(world: World) -> None:
    for alheio in ("nada", "x1"):
        with pytest.raises(IngredientNotFoundError):
            world.links.save(link(ingredient_id=alheio))
    world.links.save(link())
    world.links.save(link("FAR-25", "i2"))

    world.ingredients.delete(T1, IngredientId("i1"))

    assert _da_unidade(world) == {link("FAR-25", "i2")}


def test_l_sl1_a_ligacao_e_a_marca_do_mesmo_item_se_substituem(world: World) -> None:
    world.links.save(link())
    world.links.save_mark(mark(), marked=True)
    world.links.save_mark(mark(), marked=True)
    assert _da_unidade(world) == {mark()}

    world.links.save(link(factor="3"))
    assert _da_unidade(world) == {link(factor="3")}


def test_l_sl2_a_marca_tem_o_alcance_da_ligacao(world: World) -> None:
    for marca in (
        mark(),
        mark("OUTRO", supplier=OTHER_SUPPLIER),
        mark("OUTRA", unit=U2),
        mark("ALHEIA", tenant=T2),
    ):
        world.links.save_mark(marca, marked=True)

    assert _da_unidade(world) == {mark()}


def test_l_sl3_a_marca_nao_depende_de_insumo(world: World) -> None:
    world.links.save(link())
    world.links.save_mark(mark(), marked=True)

    world.ingredients.delete(T1, IngredientId("i1"))

    assert _da_unidade(world) == {mark()}


def test_l_sl4_desfazer_apaga_so_a_marca_do_item_pedido(world: World) -> None:
    world.links.save(link("LIGADO"))
    ficam = (mark("FICA"), mark(unit=U2), mark(tenant=T2), mark(supplier=OTHER_SUPPLIER))
    for marca in (mark(), *ficam):
        world.links.save_mark(marca, marked=True)

    for pedido in (mark(), mark(), mark("LIGADO"), mark("NADA")):
        world.links.save_mark(pedido, marked=False)

    assert _da_unidade(world) == {link("LIGADO"), mark("FICA")}
    assert world.links.list_by_supplier(T1, U2, SUPPLIER) == (mark(unit=U2),)
    assert world.links.list_by_supplier(T2, U1, SUPPLIER) == (mark(tenant=T2),)
    assert world.links.list_by_supplier(T1, U1, OTHER_SUPPLIER) == (mark(supplier=OTHER_SUPPLIER),)
