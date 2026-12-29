"""Os use cases da ficha técnica, e a recusa de apagar insumo em ficha, sobre os fakes."""

from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.application.dtos.commands import (
    DeleteIngredientCommand,
    RecipeItemInput,
    SaveRecipeCommand,
)
from restaurant_hub.features.inventory.application.dtos.queries import (
    GetRecipeQuery,
    ListProductsWithoutRecipeQuery,
)
from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    RecipeItemResult,
    RecipeResult,
)
from restaurant_hub.features.inventory.application.errors import (
    IngredientInRecipeError,
    IngredientNotFoundError,
    ProductNotFoundError,
    RecipeVersionConflictError,
)
from restaurant_hub.features.inventory.application.ports.out.product_read_port import ProductRecord
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    DuplicateRecipeIngredientError,
    InvalidQuantityError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from tests.unit.features.inventory.application.support import I1, P1, T1, U1, World

pytestmark = pytest.mark.unit

ALHO, SAL = IngredientId("i2"), IngredientId("i3")


@pytest.fixture
def world() -> World:
    world = World()
    world.ingredients.add(Ingredient(ALHO, T1, "Alho", Measure.PIECE))
    world.ingredients.add(Ingredient(SAL, T1, "Sal", Measure.GRAM))
    return world


def _save(
    world: World, *items: tuple[str, str], expected: int = 0, product: str = P1
) -> RecipeResult:
    inputs = tuple(RecipeItemInput(IngredientId(id_), Decimal(q)) for id_, q in items)
    result: RecipeResult = world.use_cases()["save_recipe"].execute(
        SaveRecipeCommand(world.actor, T1, ProductId(product), inputs, expected)
    )
    return result


def _get(world: World, product: str = P1) -> RecipeResult:
    result: RecipeResult = world.use_cases()["get_recipe"].execute(
        GetRecipeQuery(world.actor, T1, ProductId(product))
    )
    return result


def _pending(world: World) -> list[tuple[str, str]]:
    result = world.use_cases()["list_products_without_recipe"].execute(
        ListProductsWithoutRecipeQuery(world.actor, T1)
    )
    return [(p.product_id, p.name) for p in result]


def test_grava_e_le_a_ficha_na_escala_e_na_ordem_do_cadastro(world: World) -> None:
    assert _get(world) == RecipeResult(P1, (), 0)

    gravada = _save(world, (I1, "0.25"), (ALHO, "2"))

    assert gravada == RecipeResult(
        product_id=P1,
        items=(
            RecipeItemResult(IngredientResult(ALHO, "Alho", Measure.PIECE), Decimal(2)),
            RecipeItemResult(IngredientResult(I1, "Tomate", Measure.KILOGRAM), Decimal("0.25")),
        ),
        version=1,
    )
    assert [str(item.quantity) for item in gravada.items] == ["2.00", "0.250"]
    assert _get(world) == gravada


def test_gravar_substitui_a_ficha_sobre_a_versao_vista(world: World) -> None:
    _save(world, (I1, "1"), (ALHO, "1"))
    nova = _save(world, (SAL, "30"), expected=1)

    assert (nova.version, [i.ingredient.name for i in nova.items]) == (2, ["Sal"])
    with pytest.raises(RecipeVersionConflictError) as excinfo:
        _save(world, (I1, "9"), expected=1)
    assert (excinfo.value.expected_version, excinfo.value.current_version) == (1, 2)
    assert _get(world) == nova


@pytest.mark.parametrize(
    ("items", "error"),
    [
        ([(I1, "0.0001")], InvalidQuantityError),
        ([(SAL, "0.5")], InvalidQuantityError),  # a escala é a do insumo: grama não tem casa
        ([(I1, "0")], InvalidQuantityError),
        ([(I1, "-1")], InvalidQuantityError),
        ([(I1, "1"), (I1, "2")], DuplicateRecipeIngredientError),
        ([(I1, "1"), ("nada", "1")], IngredientNotFoundError),
        ([("alheio", "1")], IngredientNotFoundError),
    ],
)
def test_ficha_invalida_e_recusada_e_nada_e_gravado(
    world: World, items: list[tuple[str, str]], error: type[Exception]
) -> None:
    world.ingredients.add(
        Ingredient(IngredientId("alheio"), TenantId("t2"), "Alheio", Measure.KILOGRAM)
    )

    with pytest.raises(error):
        _save(world, *items)

    assert _get(world).version == 0


def test_produto_alheio_e_inexistente_recebem_a_mesma_recusa(world: World) -> None:
    world.add_product("alheio", "Do outro", tenant=TenantId("t2"))

    for id_ in ("alheio", "nada"):
        with pytest.raises(ProductNotFoundError) as na_leitura:
            _get(world, id_)
        with pytest.raises(ProductNotFoundError) as na_gravacao:
            _save(world, (I1, "1"), product=id_)
        assert str(na_leitura.value) == str(na_gravacao.value) == f"produto não encontrado: {id_!r}"
    assert world.ingredients.recipes == {}


def test_produto_desativado_aceita_ficha(world: World) -> None:
    world.add_product("p2", "Peixada", active=False)

    assert _save(world, (I1, "1"), product="p2").version == 1


def test_a_lista_dos_sem_ficha_so_tem_ativos_do_restaurante(world: World) -> None:
    world.add_product("p2", "Peixada", active=False)
    world.add_product("p3", "Bobó")
    world.add_product("p4", "Do outro", tenant=TenantId("t2"))
    assert _pending(world) == [("p3", "Bobó"), ("p1", "Moqueca")]

    _save(world, (I1, "1"))
    assert _pending(world) == [("p3", "Bobó")]

    # Esvaziar a ficha devolve o produto à lista.
    _save(world, expected=1)
    assert _pending(world) == [("p3", "Bobó"), ("p1", "Moqueca")]


def test_apagar_insumo_em_ficha_e_recusado_com_os_produtos(world: World) -> None:
    world.add_product("p2", "Peixada", active=False)
    _save(world, (I1, "1"))
    _save(world, (I1, "1"), (ALHO, "1"), product="p2")
    apagar = world.use_cases()["delete_ingredient"]

    with pytest.raises(IngredientInRecipeError) as excinfo:
        apagar.execute(DeleteIngredientCommand(world.actor, T1, U1, I1))

    assert excinfo.value.products == (
        ProductRecord(P1, "Moqueca", active=True),
        ProductRecord(ProductId("p2"), "Peixada", active=False),
    )
    assert world.ingredients.find_by_id(T1, I1) is not None
