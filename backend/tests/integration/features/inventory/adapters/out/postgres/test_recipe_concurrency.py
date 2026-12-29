"""Gravações concorrentes da ficha técnica, e gravar contra apagar insumo, no Postgres."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import Engine, select

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.recipe_repository import (
    PostgresRecipeRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.tables import ingredients
from restaurant_hub.features.inventory.application.errors import (
    IngredientInRecipeError,
    IngredientNotFoundError,
    RecipeVersionConflictError,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import IngredientId
from tests.contract.features.inventory.support import P1, T1, ingredient, recipe

pytestmark = pytest.mark.integration

_ESCRITORES = 8


@pytest.fixture
def recipes(banco_limpo: Engine) -> PostgresRecipeRepository:
    repository = PostgresIngredientRepository(banco_limpo)
    repository.add(ingredient("i1"))
    repository.add(ingredient("i2"))
    return PostgresRecipeRepository(banco_limpo)


@pytest.mark.parametrize("version", [1, 2])
def test_de_gravacoes_sobre_a_mesma_versao_entra_uma(
    recipes: PostgresRecipeRepository, version: int
) -> None:
    if version > 1:
        recipes.save(recipe(("i2", "1")))
    largada = threading.Barrier(_ESCRITORES)

    def grava(quantidade: int) -> int | None:
        largada.wait(timeout=10)
        try:
            recipes.save(recipe(("i1", str(quantidade)), version=version))
        except RecipeVersionConflictError as conflito:
            assert conflito.current_version == version
            return None
        return quantidade

    with ThreadPoolExecutor(_ESCRITORES) as pool:
        entraram = [q for q in pool.map(grava, range(1, _ESCRITORES + 1)) if q is not None]

    gravada = recipes.find_by_product(T1, P1)
    assert gravada is not None
    assert len(entraram) == 1
    assert (gravada.version, [int(i.quantity.amount) for i in gravada.items]) == (version, entraram)


def test_apagar_espera_a_ficha_em_curso_e_entao_e_recusado(
    banco_limpo: Engine, recipes: PostgresRecipeRepository
) -> None:
    """A remoção que começou antes de a ficha entrar também é recusada, e com a lista."""
    repository = PostgresIngredientRepository(banco_limpo)
    i1 = IngredientId("i1")
    with ThreadPoolExecutor(1) as pool:
        with banco_limpo.begin() as conexao:
            conexao.execute(
                select(ingredients.c.id)
                .where(ingredients.c.id == i1)
                .with_for_update(read=True, key_share=True)
            )
            remocao = pool.submit(repository.delete, T1, i1)
            time.sleep(0.3)
            assert not remocao.done()
            # Outra transação que também só segura o insumo não espera: a ficha entra.
            recipes.save(recipe(("i1", "1")))
        with pytest.raises(IngredientInRecipeError) as excinfo:
            remocao.result(timeout=10)

    assert excinfo.value.product_ids == {P1}


def test_ficha_com_insumo_recem_apagado_e_recusada(
    banco_limpo: Engine, recipes: PostgresRecipeRepository
) -> None:
    PostgresIngredientRepository(banco_limpo).delete(T1, IngredientId("i1"))

    with pytest.raises(IngredientNotFoundError):
        recipes.save(recipe(("i1", "1")))
    assert recipes.find_by_product(T1, P1) is None
