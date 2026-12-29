"""As leis L-SL1 a L-SL3 do `SupplierItemLinkRepository`, contra o fake e o Postgres."""

import pytest

from restaurant_hub.features.inventory.application.errors import IngredientNotFoundError
from restaurant_hub.features.inventory.domain.entities.supplier_item_link import SupplierItemLink
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.invoice_support import link
from tests.contract.features.inventory.support import T1, T2, U1, U2, ingredient
from tests.fakes.features.inventory.nfe_builder import OTHER_SUPPLIER, SUPPLIER

pytestmark = pytest.mark.contract


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2"):
        world.ingredients.add(ingredient(id_))
    world.ingredients.add(ingredient("x1", tenant=T2))


def _da_unidade(world: World) -> set[SupplierItemLink]:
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
