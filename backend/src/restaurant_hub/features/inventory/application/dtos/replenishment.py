"""Commands, queries e results do ponto de reposição e do aviso (Stage 9.7)."""

from dataclasses import dataclass
from decimal import Decimal

from restaurant_hub.features.inventory.application.dtos.results import (
    IngredientResult,
    to_ingredient_result,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import Actor
from restaurant_hub.features.inventory.domain.entities.ingredient import Ingredient
from restaurant_hub.features.inventory.domain.entities.reorder_point import ReorderPoint
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    TenantId,
    UnitId,
)


@dataclass(frozen=True)
class SetReorderPointCommand:
    """Definir, ou trocar, o ponto de reposição do insumo na unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId
    quantity: Decimal


@dataclass(frozen=True)
class ClearReorderPointCommand:
    """Tirar o ponto do insumo na unidade."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    ingredient_id: IngredientId


@dataclass(frozen=True)
class ListReorderPointsQuery:
    """Os insumos com ponto na unidade; com `only_reached`, só os que precisam de reposição."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    only_reached: bool


@dataclass(frozen=True)
class SetStockAlertCommand:
    """Ligar ou desligar o e-mail de reposição da unidade para o próprio ator."""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId
    enabled: bool


@dataclass(frozen=True)
class GetStockAlertQuery:
    """O ator recebe o e-mail de reposição da unidade?"""

    actor: Actor
    tenant_id: TenantId
    unit_id: UnitId


@dataclass(frozen=True)
class ReorderPointResult:
    """Um insumo com ponto de reposição, na escala da unidade de medida.

    Attributes:
        reorder_point: o ponto.
        balance: o saldo na unidade; zero quando nunca houve lançamento.
        shortfall: quanto falta para voltar ao ponto; zero no ponto ou acima dele.
        reached: o saldo está no ponto ou abaixo dele.
    """

    ingredient: IngredientResult
    reorder_point: Decimal
    balance: Decimal
    shortfall: Decimal
    reached: bool


@dataclass(frozen=True)
class StockAlertResult:
    """O aviso da unidade para a conta que perguntou."""

    enabled: bool


def to_stock_alert_result(enabled: bool) -> StockAlertResult:
    """A escolha da conta → result."""
    return StockAlertResult(enabled=enabled)


def to_reorder_point_result(
    ingredient: Ingredient, point: ReorderPoint, balance: Decimal
) -> ReorderPointResult:
    """O insumo, o ponto e o saldo → result."""
    measure = ingredient.measure
    return ReorderPointResult(
        ingredient=to_ingredient_result(ingredient),
        reorder_point=point.quantity.amount,
        balance=measure.at_scale(balance),
        shortfall=measure.at_scale(point.shortfall(balance)),
        reached=point.reached(balance),
    )
