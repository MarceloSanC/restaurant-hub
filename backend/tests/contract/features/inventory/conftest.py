"""Fixtures das leis de inventory, por implementação: o fake e o Postgres.

Os ports partilham o mesmo mundo (o livro e a ficha referenciam o cadastro, e o livro, a nota),
então a fixture entrega todos. O ramo `postgres` trunca no setup e falha alto sem banco
(ADR 2.3.0001).
"""

from collections.abc import Iterator
from dataclasses import dataclass, field

import pytest
from sqlalchemy import Engine

from restaurant_hub.features.inventory.adapters.out.postgres.ingredient_repository import (
    PostgresIngredientRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.invoice_repository import (
    PostgresInvoiceRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.recipe_repository import (
    PostgresRecipeRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.reorder_point_repository import (
    PostgresReorderPointRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.sales_depletion_repository import (
    PostgresSalesDepletionRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_alert_repository import (
    PostgresStockAlertRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.stock_entry_repository import (
    PostgresStockEntryRepository,
)
from restaurant_hub.features.inventory.adapters.out.postgres.supplier_item_link_repository import (
    PostgresSupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.application.ports.out.ingredient_repository import (
    IngredientRepository,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_repository import (
    InvoiceRepository,
)
from restaurant_hub.features.inventory.application.ports.out.recipe_repository import (
    RecipeRepository,
)
from restaurant_hub.features.inventory.application.ports.out.reorder_point_repository import (
    ReorderPointRepository,
)
from restaurant_hub.features.inventory.application.ports.out.sales_depletion_repository import (
    SalesDepletionRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_alert_repository import (
    StockAlertRepository,
)
from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)
from restaurant_hub.features.inventory.application.ports.out.supplier_item_link_repository import (
    SupplierItemLinkRepository,
)
from restaurant_hub.features.inventory.domain.entities.stock_entry import StockEntry
from tests.conftest import truncar_tudo
from tests.fakes.features.inventory.in_memory_ingredient_repository import (
    InMemoryIngredientRepository,
)
from tests.fakes.features.inventory.in_memory_invoice_repository import InMemoryInvoiceRepository
from tests.fakes.features.inventory.in_memory_recipe_repository import (
    InMemoryRecipeRepository,
)
from tests.fakes.features.inventory.in_memory_reorder_point_repository import (
    InMemoryReorderPointRepository,
)
from tests.fakes.features.inventory.in_memory_sales_depletion_repository import (
    InMemorySalesDepletionRepository,
)
from tests.fakes.features.inventory.in_memory_stock_alert_repository import (
    InMemoryStockAlertRepository,
)
from tests.fakes.features.inventory.in_memory_stock_entry_repository import (
    InMemoryStockEntryRepository,
)
from tests.fakes.features.inventory.in_memory_supplier_item_link_repository import (
    InMemorySupplierItemLinkRepository,
)

IMPLEMENTATIONS = ("fake", "postgres")


@dataclass(frozen=True)
class World:
    """O cadastro, o livro, as notas, as fichas e os dias baixados sobre a mesma persistência."""

    ingredients: IngredientRepository
    entries: StockEntryRepository
    invoices: InvoiceRepository
    links: SupplierItemLinkRepository
    recipes: RecipeRepository
    depletions: SalesDepletionRepository
    # Stage 9.7. `recorded` guarda cada aviso do livro: uma tupla por gravação (L-SE7).
    points: ReorderPointRepository
    alerts: StockAlertRepository
    recorded: list[tuple[StockEntry, ...]] = field(default_factory=list)


@pytest.fixture(params=IMPLEMENTATIONS)
def world(request: pytest.FixtureRequest) -> Iterator[World]:
    recorded: list[tuple[StockEntry, ...]] = []
    if request.param == "fake":
        ingredients = InMemoryIngredientRepository()
        entries = InMemoryStockEntryRepository(ingredients, recorded.append)
        yield World(
            ingredients=ingredients,
            entries=entries,
            invoices=InMemoryInvoiceRepository(ingredients, entries),
            links=InMemorySupplierItemLinkRepository(ingredients),
            recipes=InMemoryRecipeRepository(ingredients),
            depletions=InMemorySalesDepletionRepository(ingredients, entries),
            points=InMemoryReorderPointRepository(ingredients),
            alerts=InMemoryStockAlertRepository(),
            recorded=recorded,
        )
        return
    if request.param == "postgres":
        engine: Engine = request.getfixturevalue("engine")
        truncar_tudo(engine)
        yield World(
            ingredients=PostgresIngredientRepository(engine),
            entries=PostgresStockEntryRepository(engine, recorded.append),
            invoices=PostgresInvoiceRepository(engine, recorded.append),
            links=PostgresSupplierItemLinkRepository(engine),
            recipes=PostgresRecipeRepository(engine),
            depletions=PostgresSalesDepletionRepository(engine, recorded.append),
            points=PostgresReorderPointRepository(engine),
            alerts=PostgresStockAlertRepository(engine),
            recorded=recorded,
        )
        return
    raise AssertionError(f"implementação desconhecida: {request.param!r}")
