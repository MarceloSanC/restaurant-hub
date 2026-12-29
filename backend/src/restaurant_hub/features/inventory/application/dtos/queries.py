"""Queries do BC inventory."""

from dataclasses import dataclass

from restaurant_hub.features.inventory.application.ports.out.access_guard import Actor
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    ProductId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class ListStockQuery:
    """O estoque da unidade: todo insumo do restaurante, com o saldo nela."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId


@dataclass(frozen=True)
class ListStockEntriesQuery:
    """O histórico de um insumo na unidade, do mais recente para o mais antigo.

    Attributes:
        before: só os lançamentos de número menor (a página seguinte); `None` é a primeira.
        limit: quantos, de 1 a 200.
    """

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId
    before: int | None
    limit: int


# Stage 9.5 — ficha técnica.


@dataclass(frozen=True)
class GetRecipeQuery:
    """A ficha técnica de um produto."""

    actor: Actor
    tenant_id: TenantId
    product_id: ProductId


@dataclass(frozen=True)
class ListProductsWithoutRecipeQuery:
    """Os produtos ativos do restaurante que ainda não têm ficha."""

    actor: Actor
    tenant_id: TenantId
