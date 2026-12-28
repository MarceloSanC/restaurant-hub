"""Fixtures das leis de inventory, por implementação: o fake e o Postgres.

Os dois ports partilham o mesmo mundo (o livro referencia o cadastro), então a fixture entrega
o par. O ramo `postgres` trunca no setup e falha alto sem banco (ADR 2.3.0001).
"""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)
from tests.conftest import truncar_tudo
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)
from tests.fakes.features.inventory.in_memory_stock_entry_repository import (
    InMemoryStockEntryRepository,
)

IMPLEMENTATIONS = ("fake", "postgres")


@dataclass(frozen=True)
class World:
    """O cadastro e o livro sobre a mesma persistência."""

    ingredients: IngredientRepository
    entries: StockEntryRepository


@pytest.fixture(params=IMPLEMENTATIONS)
def world(request: pytest.FixtureRequest) -> Iterator[World]:
    if request.param == "fake":
        ingredients = InMemoryIngredientRepository()
        yield World(ingredients, InMemoryStockEntryRepository(ingredients))
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield World(PostgresIngredientRepository(engine), PostgresStockEntryRepository(engine))
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")
