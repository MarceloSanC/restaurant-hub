"""A ficha técnica e o consumo pela venda (`recipes.md` §3 e §4)."""

from decimal import Decimal

import pytest

from restaurant_hub.features.inventory.domain.entities.recipe import Recipe, RecipeItem
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    DuplicateRecipeIngredientError,
    InvalidIdentifierError,
    InvalidQuantityError,
    InvalidRecipeVersionError,
)
from restaurant_hub.features.inventory.domain.services.consumption import consumption_of
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity

pytestmark = pytest.mark.unit

T1 = TenantId("t1")
MOQUECA, SUCO, CAFE = ProductId("moqueca"), ProductId("suco"), ProductId("cafe")


def _item(id_: str, quantity: str, measure: Measure = Measure.KILOGRAM) -> RecipeItem:
    return RecipeItem(IngredientId(id_), Quantity(Decimal(quantity), measure))


def _recipe(product: ProductId, *items: RecipeItem, version: int = 1) -> Recipe:
    return Recipe(T1, product, items, version)


def test_item_exige_insumo_e_quantidade_maior_que_zero() -> None:
    assert str(_item("i1", "0.001").quantity.amount) == "0.001"
    with pytest.raises(InvalidQuantityError):
        _item("i1", "0")
    with pytest.raises(InvalidIdentifierError):
        _item(" ", "1")


def test_insumo_repetido_e_recusado_mesmo_com_outra_quantidade() -> None:
    with pytest.raises(DuplicateRecipeIngredientError, match="i1"):
        _recipe(MOQUECA, _item("i1", "1"), _item("i2", "1"), _item("i1", "2"))


def test_a_ficha_vazia_e_legitima_e_a_versao_comeca_em_1() -> None:
    assert _recipe(MOQUECA).items == ()
    with pytest.raises(InvalidRecipeVersionError):
        _recipe(MOQUECA, version=0)


@pytest.mark.parametrize(("tenant", "product"), [(" ", "p1"), ("t1", "")])
def test_a_ficha_exige_restaurante_e_produto(tenant: str, product: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        Recipe(TenantId(tenant), ProductId(product), (), 1)


def test_a_igualdade_e_por_restaurante_e_produto() -> None:
    ficha = _recipe(MOQUECA, _item("i1", "1"))

    assert ficha == _recipe(MOQUECA, version=2)
    assert hash(ficha) == hash(_recipe(MOQUECA, version=2))
    assert ficha != _recipe(SUCO, _item("i1", "1"))
    assert ficha != Recipe(TenantId("t2"), MOQUECA, ficha.items, 1)
    assert ficha != "moqueca"


def test_o_consumo_soma_por_insumo_em_todos_os_produtos() -> None:
    consumo = consumption_of(
        {MOQUECA: Decimal(3), SUCO: Decimal(2)},
        [
            _recipe(MOQUECA, _item("peixe", "0.1"), _item("limao", "1", Measure.PIECE)),
            _recipe(SUCO, _item("limao", "2.5", Measure.PIECE)),
            _recipe(CAFE, _item("po", "0.01")),  # não vendido
        ],
    )

    # Em ponto flutuante, 3 * 0.1 seria 0.30000000000000004.
    assert consumo.by_ingredient == {"peixe": Decimal("0.3"), "limao": Decimal(8)}
    assert consumo.without_recipe == frozenset()


def test_o_total_fracionado_nao_e_arredondado() -> None:
    consumo = consumption_of({MOQUECA: Decimal("0.355")}, [_recipe(MOQUECA, _item("i1", "0.125"))])

    assert consumo.by_ingredient == {"i1": Decimal("0.044375")}


def test_vendido_sem_ficha_ou_com_ficha_vazia_fica_pendente_e_o_resto_segue() -> None:
    consumo = consumption_of(
        {MOQUECA: Decimal(1), SUCO: Decimal(1), CAFE: Decimal(1), ProductId("x"): Decimal(0)},
        [_recipe(MOQUECA, _item("i1", "1")), _recipe(SUCO)],
    )

    assert consumo.by_ingredient == {"i1": Decimal(1)}
    assert consumo.without_recipe == {SUCO, CAFE}


def test_venda_zero_nao_cria_consumo() -> None:
    consumo = consumption_of({MOQUECA: Decimal(0)}, [_recipe(MOQUECA, _item("i1", "1"))])

    assert consumo.by_ingredient == {}


@pytest.mark.parametrize("vendido", ["-1", "NaN", "Infinity"])
def test_venda_que_nao_e_quantidade_e_recusada(vendido: str) -> None:
    with pytest.raises(InvalidQuantityError):
        consumption_of({MOQUECA: Decimal(vendido)}, [])
