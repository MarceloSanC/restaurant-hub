"""Domínio ↔ linha das tabelas de inventory; a reidratação passa pelos construtores."""

from datetime import UTC
from typing import Any

from sqlalchemy import Row

from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.stock_entry import (
    EntryKind,
    EntryStamp,
    StockEntry,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)
from restaurant_hub.features.inventory.domain.value_objects.measure import Measure
from restaurant_hub.features.inventory.domain.value_objects.stock_address import StockAddress


def ingredient_to_row(ingredient: Ingredient) -> dict[str, Any]:
    """`Ingredient` → colunas de `ingredients`."""
    return {
        "id": ingredient.id,
        "tenant_id": ingredient.tenant_id,
        "name": ingredient.name,
        "measure": ingredient.measure.value,
    }


def row_to_ingredient(row: Row[Any]) -> Ingredient:
    """Linha de `ingredients` → `Ingredient`."""
    return Ingredient(
        id=IngredientId(row.id),
        tenant_id=TenantId(row.tenant_id),
        name=row.name,
        measure=Measure(row.measure),
    )


def entry_to_row(entry: StockEntry) -> dict[str, Any]:
    """`StockEntry` → colunas de `stock_entries`."""
    return {
        "tenant_id": entry.address.tenant_id,
        "unit_id": entry.address.unit_id,
        "ingredient_id": entry.address.ingredient_id,
        "number": entry.number,
        "kind": entry.kind.value,
        "delta": entry.delta,
        "balance_after": entry.balance_after,
        "recorded_by": entry.stamp.recorded_by,
        "recorded_at": entry.stamp.recorded_at,
        "note": entry.stamp.note,
        "reverses": entry.reverses,
    }


def row_to_entry(row: Row[Any]) -> StockEntry:
    """Linha de `stock_entries` → `StockEntry`, com o instante em UTC."""
    return StockEntry(
        address=StockAddress(
            TenantId(row.tenant_id), UnitId(row.unit_id), IngredientId(row.ingredient_id)
        ),
        number=row.number,
        kind=EntryKind(row.kind),
        delta=row.delta,
        balance_after=row.balance_after,
        # O psycopg devolve `timestamptz` no fuso da sessão.
        stamp=EntryStamp(row.recorded_by, row.recorded_at.astimezone(UTC), row.note),
        reverses=row.reverses,
    )
