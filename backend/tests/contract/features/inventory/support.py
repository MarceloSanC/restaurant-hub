"""Dados comuns das leis de inventory."""

from datetime import UTC, datetime
from decimal import Decimal

from restaurant_hub.features.inventory.application.ports.out.stock_entry_repository import (
    StockEntryRepository,
)
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.recipe import Recipe, RecipeItem
from restaurant_hub.features.inventory.domain.entities.stock_entry import EntryStamp, StockEntry
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure, Quantity
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress

T1, T2 = TenantId("t1"), TenantId("t2")
U1, U2 = UnitId("u1"), UnitId("u2")
STAMP = EntryStamp("ana", datetime(2026, 12, 28, 9, 30, 15, 123456, tzinfo=UTC), "conferido")


def ingredient(id_: str, name: str | None = None, *, tenant: TenantId = T1) -> Ingredient:
    return Ingredient(IngredientId(id_), tenant, name or f"Insumo {id_}", Measure.KILOGRAM)


def at(id_: str, unit: UnitId = U1, tenant: TenantId = T1) -> StockAddress:
    return StockAddress(tenant, unit, IngredientId(id_))


def kg(text: str) -> Quantity:
    return Quantity(Decimal(text), Measure.KILOGRAM)


def receive(
    entries: StockEntryRepository, address: StockAddress, text: str, key: str | None = None
) -> StockEntry:
    return entries.record(address, lambda position: position.receive(kg(text), STAMP, key))


def lose(
    entries: StockEntryRepository, address: StockAddress, text: str, key: str | None = None
) -> StockEntry:
    return entries.record(address, lambda position: position.lose(kg(text), STAMP, key))


def count(entries: StockEntryRepository, address: StockAddress, text: str) -> StockEntry:
    return entries.record(address, lambda position: position.count(kg(text), STAMP))


def reverse(entries: StockEntryRepository, address: StockAddress, number: int) -> StockEntry:
    return entries.record_reversal(
        address, number, lambda position, history: position.reverse(history, STAMP)
    )


P1, P2 = ProductId("p1"), ProductId("p2")


def recipe(
    *items: tuple[str, str], version: int = 1, product: ProductId = P1, tenant: TenantId = T1
) -> Recipe:
    """A ficha com os pares (insumo, quantidade em kg)."""
    return Recipe(
        tenant, product, tuple(RecipeItem(IngredientId(id_), kg(q)) for id_, q in items), version
    )
