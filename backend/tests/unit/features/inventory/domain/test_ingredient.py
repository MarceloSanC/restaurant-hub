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


def test_o_teto_do_nome_vale_para_criar_e_renomear_e_nao_para_ler() -> None:
    """Issue #451 — o insumo gravado com nome maior continua legível, e só não o repete."""

    def criar(nome: str) -> Ingredient:
        return Ingredient.create(
            id=IngredientId("i1"), tenant_id=TenantId("t1"), name=nome, measure=Measure.PIECE
        )

    antigo = _ingredient(name="n" * 500)

    assert criar("n" * 120).name == antigo.rename("n" * 120).name == "n" * 120
    for tenta in (criar, antigo.rename):
        with pytest.raises(InvalidIngredientNameError, match="120"):
            tenta("n" * 121)


@pytest.mark.parametrize(("id_", "tenant"), [("", "t1"), (" ", "t1"), ("i1", ""), ("i1", " ")])
def test_identificador_vazio_e_recusado(id_: str, tenant: str) -> None:
    with pytest.raises(InvalidIdentifierError):
        _ingredient(id_=id_, tenant=tenant)


def test_a_igualdade_e_por_identidade() -> None:
    assert _ingredient() == _ingredient(name="Outro nome")
    assert _ingredient() != _ingredient(id_="i2")
    assert _ingredient() != "i1"
    assert len({_ingredient(), _ingredient(name="Outro")}) == 1
