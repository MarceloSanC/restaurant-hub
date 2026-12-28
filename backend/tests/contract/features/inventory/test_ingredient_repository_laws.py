"""As leis L-IN1 a L-IN5 do `IngredientRepository`, contra o fake e o Postgres."""

import dataclasses

import pytest

from restaurant_hub.features.inventory.application.errors import (
    DuplicateIngredientNameError,
    IngredientInUseError,
    IngredientNotFoundError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from tests.contract.features.inventory.conftest import World
from tests.contract.features.inventory.support import T1, T2, U2, at, ingredient, receive

pytestmark = pytest.mark.contract


def test_l_in1_o_insumo_volta_inteiro(world: World) -> None:
    original = dataclasses.replace(ingredient("i1", " Azeite "), measure=Measure.LITER)
    world.ingredients.add(original)

    lido = world.ingredients.find_by_id(T1, original.id)

    assert lido is not None
    assert (lido.id, lido.tenant_id, lido.name, lido.measure) == (
        "i1",
        "t1",
        " Azeite ",
        Measure.LITER,
    )


def test_l_in1_nome_repetido_e_recusado_so_no_mesmo_restaurante(world: World) -> None:
    world.ingredients.add(ingredient("i1", "Tomate"))
    world.ingredients.add(ingredient("i2", "Tomate", tenant=T2))

    with pytest.raises(DuplicateIngredientNameError):
        world.ingredients.add(ingredient("i3", "Tomate"))

    assert [i.id for i in world.ingredients.list_all(T1)] == ["i1"]
    assert [i.id for i in world.ingredients.list_all(T2)] == ["i2"]


def test_l_in2_insumo_alheio_e_inexistente(world: World) -> None:
    world.ingredients.add(ingredient("i1", "Tomate"))
    alheio = ingredient("i1", "Outro", tenant=T2)

    assert world.ingredients.find_by_id(T2, alheio.id) is None
    assert world.ingredients.list_all(T2) == ()
    with pytest.raises(IngredientNotFoundError):
        world.ingredients.rename(alheio)
    with pytest.raises(IngredientNotFoundError):
        world.ingredients.delete(T2, alheio.id)
    assert [i.name for i in world.ingredients.list_all(T1)] == ["Tomate"]


def test_l_in3_a_ordem_e_por_codepoint(world: World) -> None:
    """Maiúscula antes de minúscula e acento no fim: a colação do banco diria outra coisa."""
    for id_, name in (("i1", "ágar"), ("i2", "azeite"), ("i3", "Zimbro"), ("i4", "Alho")):
        world.ingredients.add(ingredient(id_, name))

    assert [i.name for i in world.ingredients.list_all(T1)] == ["Alho", "Zimbro", "azeite", "ágar"]


def test_l_in4_rename_grava_so_o_nome(world: World) -> None:
    world.ingredients.add(ingredient("i1", "Tomate"))
    world.ingredients.add(ingredient("i2", "Alho"))

    world.ingredients.rename(
        dataclasses.replace(ingredient("i1", "Tomate italiano"), measure=Measure.GRAM)
    )

    assert [(i.name, i.measure) for i in world.ingredients.list_all(T1)] == [
        ("Alho", Measure.KILOGRAM),
        ("Tomate italiano", Measure.KILOGRAM),
    ]
    with pytest.raises(DuplicateIngredientNameError):
        world.ingredients.rename(ingredient("i1", "Alho"))
    world.ingredients.rename(ingredient("i1", "Tomate italiano"))  # o próprio nome não colide


def test_l_in4_l_in5_insumo_inexistente(world: World) -> None:
    with pytest.raises(IngredientNotFoundError):
        world.ingredients.rename(ingredient("nada"))
    with pytest.raises(IngredientNotFoundError):
        world.ingredients.delete(T1, IngredientId("nada"))


def test_l_in5_apaga_so_o_que_nao_tem_lancamento_em_unidade_nenhuma(world: World) -> None:
    world.ingredients.add(ingredient("i1"))
    world.ingredients.add(ingredient("i2"))
    receive(world.entries, at("i1", U2), "1")

    with pytest.raises(IngredientInUseError):
        world.ingredients.delete(T1, IngredientId("i1"))
    world.ingredients.delete(T1, IngredientId("i2"))

    assert [i.id for i in world.ingredients.list_all(T1)] == ["i1"]
