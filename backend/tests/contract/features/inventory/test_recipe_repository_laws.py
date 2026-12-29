"""As leis L-RC1 a L-RC6 do `RecipeRepository` e a parte da ficha em L-IN5."""

from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.application.errors import (
    IngredientInRecipeError,
    IngredientNotFoundError,
    RecipeVersionConflictError,
)
from restaurant_hub.features.inventory.domain.entities.recipe import Recipe, RecipeItem
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.support import (
    P1,
    P2,
    T1,
    T2,
    at,
    ingredient,
    receive,
    recipe,
)

pytestmark = pytest.mark.contract


@pytest.fixture(autouse=True)
def _cadastro(world: World) -> None:
    for id_ in ("i1", "i2", "i3"):
        world.ingredients.add(ingredient(id_))


def _stored(
    world: World, product: ProductId = P1, tenant: TenantId = T1
) -> tuple[int, dict[str, str]] | None:
    found = world.recipes.find_by_product(tenant, product)
    if found is None:
        return None
    assert (found.tenant_id, found.product_id) == (tenant, product)
    return found.version, {i.ingredient_id: str(i.quantity.amount) for i in found.items}


def test_l_rc1_a_ficha_volta_inteira_e_a_gravacao_seguinte_a_substitui(world: World) -> None:
    assert _stored(world) is None

    world.recipes.save(recipe(("i2", "0.001"), ("i1", "1.5")))
    assert _stored(world) == (1, {"i1": "1.500", "i2": "0.001"})

    world.recipes.save(recipe(("i2", "2"), ("i3", "0.25"), version=2))
    assert _stored(world) == (2, {"i2": "2.000", "i3": "0.250"})


def test_l_rc1_a_quantidade_volta_na_medida_do_insumo(world: World) -> None:
    from_grams = ingredient("i9", "Sal")
    world.ingredients.add(
        type(from_grams)(from_grams.id, T1, from_grams.name, Measure.GRAM),
    )
    item = RecipeItem(IngredientId("i9"), Quantity(Decimal(30), Measure.GRAM))

    world.recipes.save(Recipe(T1, P1, (item,), 1))

    found = world.recipes.find_by_product(T1, P1)
    assert found is not None
    assert found.items == (item,)


@pytest.mark.parametrize("version", [1, 2, 4])
def test_l_rc2_versao_que_nao_e_a_seguinte_e_recusada_e_nada_muda(
    world: World, version: int
) -> None:
    world.recipes.save(recipe(("i1", "1")))
    world.recipes.save(recipe(("i1", "2"), version=2))

    with pytest.raises(RecipeVersionConflictError) as excinfo:
        world.recipes.save(recipe(("i2", "9"), version=version))

    assert (excinfo.value.expected_version, excinfo.value.current_version) == (version - 1, 2)
    assert _stored(world) == (2, {"i1": "2.000"})


def test_l_rc2_sem_ficha_a_versao_atual_e_zero(world: World) -> None:
    with pytest.raises(RecipeVersionConflictError) as excinfo:
        world.recipes.save(recipe(("i1", "1"), version=3))

    assert (excinfo.value.expected_version, excinfo.value.current_version) == (2, 0)
    assert _stored(world) is None


def test_l_rc3_insumo_inexistente_ou_alheio_e_recusado_e_nada_muda(world: World) -> None:
    world.ingredients.add(ingredient("alheio", tenant=T2))
    world.recipes.save(recipe(("i1", "1")))

    for id_ in ("nada", "alheio"):
        with pytest.raises(IngredientNotFoundError, match=id_):
            world.recipes.save(recipe(("i2", "1"), (id_, "1"), version=2))

    assert _stored(world) == (1, {"i1": "1.000"})


def test_l_rc4_a_ficha_e_do_restaurante(world: World) -> None:
    """O mesmo id de produto em dois restaurantes são duas fichas."""
    world.ingredients.add(ingredient("t2-i1", tenant=T2))
    world.recipes.save(recipe(("i1", "1")))

    assert _stored(world, tenant=T2) is None
    assert world.recipes.list_product_ids_with_items(T2) == frozenset()

    world.recipes.save(recipe(("t2-i1", "7"), tenant=T2))
    assert _stored(world) == (1, {"i1": "1.000"})
    assert _stored(world, tenant=T2) == (1, {"t2-i1": "7.000"})


def test_l_rc5_a_ficha_vazia_conta_como_sem_ficha_e_guarda_a_versao(world: World) -> None:
    world.recipes.save(recipe(("i1", "1"), ("i2", "1")))
    world.recipes.save(recipe(("i1", "1"), product=P2))
    assert world.recipes.list_product_ids_with_items(T1) == {P1, P2}

    world.recipes.save(recipe(version=2))

    assert world.recipes.list_product_ids_with_items(T1) == {P2}
    assert _stored(world) == (2, {})


def test_l_in5_insumo_em_ficha_nao_se_apaga_e_a_recusa_diz_os_produtos(world: World) -> None:
    world.recipes.save(recipe(("i1", "1"), ("i2", "1")))
    world.recipes.save(recipe(("i1", "1"), product=P2))

    with pytest.raises(IngredientInRecipeError) as excinfo:
        world.ingredients.delete(T1, IngredientId("i1"))
    assert excinfo.value.product_ids == {P1, P2}

    # Com lançamento também, a recusa continua a ser a da ficha, com a lista.
    receive(world.entries, at("i1"), "1")
    with pytest.raises(IngredientInRecipeError) as excinfo:
        world.ingredients.delete(T1, IngredientId("i1"))
    assert excinfo.value.product_ids == {P1, P2}

    # Fora da ficha, volta a ser apagável.
    world.recipes.save(recipe(("i1", "1"), version=2))
    world.ingredients.delete(T1, IngredientId("i2"))
    assert [i.id for i in world.ingredients.list_all(T1)] == ["i1", "i3"]


def test_l_rc6_as_fichas_pedidas_vazias_inclusive_e_so_do_restaurante(world: World) -> None:
    world.ingredients.add(ingredient("t2-i1", tenant=T2))
    world.recipes.save(recipe(("i1", "1"), ("i2", "0.5")))
    world.recipes.save(recipe(product=P2))
    world.recipes.save(recipe(("i1", "9"), product=ProductId("p3")))
    world.recipes.save(recipe(("t2-i1", "7"), tenant=T2))

    pedidas = world.recipes.list_by_products(T1, frozenset({P1, P2, ProductId("nada")}))

    assert {
        ficha.product_id: (
            ficha.version,
            {i.ingredient_id: str(i.quantity.amount) for i in ficha.items},
        )
        for ficha in pedidas
    } == {P1: (1, {"i1": "1.000", "i2": "0.500"}), P2: (1, {})}
    assert world.recipes.list_by_products(T1, frozenset()) == ()
