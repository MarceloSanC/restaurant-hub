"""Entidade Ingredient."""

import pytest

from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidIngredientNameError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure

pytestmark = pytest.mark.unit


def _ingredient(id_: str = "i1", tenant: str = "t1", name: str = "Tomate") -> Ingredient:
    return Ingredient(IngredientId(id_), TenantId(tenant), name, Measure.KILOGRAM)


def test_renomear_troca_so_o_nome_e_guarda_verbatim() -> None:
    renamed = _ingredient().rename(" Tomate italiano ")

    assert renamed.name == " Tomate italiano "
    assert (renamed.id, renamed.tenant_id, renamed.measure) == ("i1", "t1", Measure.KILOGRAM)


@pytest.mark.parametrize("name", ["", "   ", "To\x00mate"])
def test_nome_invalido_e_recusado_ao_criar_e_ao_renomear(name: str) -> None:
    with pytest.raises(InvalidIngredientNameError):
        _ingredient(name=name)
    with pytest.raises(InvalidIngredientNameError):
        _ingredient().rename(name)


@pytest.mark.parametrize(("id_", "tenant"), [("", "t1"), (" ", "t1"), ("i1", ""), ("i1", " ")])
def test_identificador_vazio_e_recusado(id_: str, tenant: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        _ingredient(id_=id_, tenant=tenant)


def test_a_igualdade_e_por_identidade() -> None:
    assert _ingredient() == _ingredient(name="Outro nome")
    assert _ingredient() != _ingredient(id_="i2")
    assert _ingredient() != "i1"
    assert len({_ingredient(), _ingredient(name="Outro")}) == 1
