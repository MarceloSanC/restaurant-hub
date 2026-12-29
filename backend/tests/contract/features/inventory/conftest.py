"""Fixtures das leis de inventory, por implementação: o fake e o Postgres.

Os ports partilham o mesmo mundo (o livro e a ficha referenciam o cadastro), então a fixture
entrega os três. O ramo `postgres` trunca no setup e falha alto sem banco (ADR 2.3.0001).
"""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.recipe_repository import (
    PostgresRecipeRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.recipe_repository import (
    RecipeRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)
from tests.fakes.features.inventory.in_memory_recipe_repository import (
    InMemoryRecipeRepository,
)
from tests.fakes.features.inventory.in_memory_stock_entry_repository import (
    InMemoryStockEntryRepository,
)

IMPLEMENTATIONS = ("fake", "postgres")


@dataclass(frozen=True)
class World:
    """O cadastro, o livro e as fichas sobre a mesma persistência."""

    ingredients: IngredientRepository
    entries: StockEntryRepository
    recipes: RecipeRepository


@pytest.fixture(params=IMPLEMENTATIONS)
def world(request: pytest.FixtureRequest) -> Iterator[World]:
    if request.param == "fake":
        ingredients = InMemoryIngredientRepository()
        yield World(
            ingredients,
            InMemoryStockEntryRepository(ingredients),
            InMemoryRecipeRepository(ingredients),
        )
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield World(
            PostgresIngredientRepository(engine),
            PostgresStockEntryRepository(engine),
            PostgresRecipeRepository(engine),
        )
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")
