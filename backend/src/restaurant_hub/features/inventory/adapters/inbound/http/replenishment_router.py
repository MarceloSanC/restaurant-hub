"""Rotas do ponto de reposição e do aviso por e-mail (Stage 9.7, ADR 9.7.0001).

O mesmo adapter fino de `router.py`: valida os identificadores, autoriza a unidade do path, chama
um use case. O aviso não tem `user_id` no path: cada pessoa lê e muda só o seu.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import (
    CurrentActor,
    InventoryAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.inventory.adapters.inbound.http.replenishment_schemas import (
    ReorderPointResponse,
    SetReorderPointRequest,
    SetStockAlertRequest,
    StockAlertResponse,
)
from restaurant_hub.features.inventory.adapters.inbound.http.schemas import to_quantity
from restaurant_hub.features.inventory.application.dtos.replenishment import (
    ClearReorderPointCommand,
    GetStockAlertQuery,
    ListReorderPointsQuery,
    SetReorderPointCommand,
    SetStockAlertCommand,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
)
from restaurant_hub.features.inventory.application.use_cases.clear_reorder_point import (
    ClearReorderPointUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.get_stock_alert import (
    GetStockAlertUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.list_reorder_points import (
    ListReorderPointsUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.set_reorder_point import (
    SetReorderPointUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.set_stock_alert import (
    SetStockAlertUseCase,
)
from restaurant_hub.features.inventory.domain.value_objects.identifiers import (
    IngredientId,
    UnitId,
)

router = APIRouter(tags=["inventory"])

_UNIT = "unidade"
_INGREDIENT = "insumo"


def _get_clear_reorder_point() -> ClearReorderPointUseCase:
    not_wired("inventory_clear_reorder_point")


def _get_get_stock_alert() -> GetStockAlertUseCase:
    not_wired("inventory_get_stock_alert")


def _get_list_reorder_points() -> ListReorderPointsUseCase:
    not_wired("inventory_list_reorder_points")


def _get_set_reorder_point() -> SetReorderPointUseCase:
    not_wired("inventory_set_reorder_point")


def _get_set_stock_alert() -> SetStockAlertUseCase:
    not_wired("inventory_set_stock_alert")


@router.get("/units/{unit_id}/reorder-points", response_model=list[ReorderPointResponse])
def list_reorder_points(
    unit_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[ListReorderPointsUseCase, Depends(_get_list_reorder_points)],
    only_reached: bool = False,
) -> list[ReorderPointResponse]:
    """Os insumos com ponto; `only_reached=true` traz só os que precisam de reposição."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        ListReorderPointsQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            only_reached=only_reached,
        )
    )
    return [ReorderPointResponse.from_result(item) for item in result]


@router.put(
    "/units/{unit_id}/stock/{ingredient_id}/reorder-point", response_model=ReorderPointResponse
)
def set_reorder_point(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    ingredient_id: str,
    payload: SetReorderPointRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[SetReorderPointUseCase, Depends(_get_set_reorder_point)],
) -> ReorderPointResponse:
    """Define ou troca o ponto; a resposta já diz se ele foi atingido."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        SetReorderPointCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
            quantity=to_quantity(payload.quantity),
        )
    )
    return ReorderPointResponse.from_result(result)


@router.delete(
    "/units/{unit_id}/stock/{ingredient_id}/reorder-point",
    status_code=status.HTTP_204_NO_CONTENT,
)
def clear_reorder_point(
    unit_id: str,
    ingredient_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[ClearReorderPointUseCase, Depends(_get_clear_reorder_point)],
) -> None:
    """Tira o ponto; sem ponto, também 204."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    ingredient = validate_identifier(ingredient_id, entity=_INGREDIENT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    use_case.execute(
        ClearReorderPointCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            ingredient_id=IngredientId(ingredient),
        )
    )


@router.get("/units/{unit_id}/stock-alert", response_model=StockAlertResponse)
def get_stock_alert(
    unit_id: str,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[GetStockAlertUseCase, Depends(_get_get_stock_alert)],
) -> StockAlertResponse:
    """O e-mail de reposição desta unidade está ligado para mim?"""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        GetStockAlertQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit))
    )
    return StockAlertResponse.from_result(result)


@router.put("/units/{unit_id}/stock-alert", response_model=StockAlertResponse)
def set_stock_alert(
    unit_id: str,
    payload: SetStockAlertRequest,
    actor: CurrentActor,
    guard: InventoryAccessGuard,
    use_case: Annotated[SetStockAlertUseCase, Depends(_get_set_stock_alert)],
) -> StockAlertResponse:
    """Liga ou desliga o e-mail de reposição desta unidade para mim."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)
    result = use_case.execute(
        SetStockAlertCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            enabled=payload.enabled,
        )
    )
    return StockAlertResponse.from_result(result)
