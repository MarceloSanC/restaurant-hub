"""Rotas da baixa pela venda do dia (Stage 9.6), num router próprio, como o da nota de compra.

A baixa é um recurso por unidade e dia, sem corpo: `PUT` a faz e a refaz, e repetir dá no mesmo;
`GET` mostra o que está baixado ao lado do que seria baixado agora, e serve de prévia.

O dia do path é tipado, e a validação dele só responde depois das dependências. Por isso a
autorização é uma delas, como em pos: quem não tem acesso recebe 403, com qualquer dia.
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import (
    CurrentActor,
    InventoryAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.inventory.adapters.inbound.http.sales_depletion_schemas import (
    ConsultedSalesDepletionResponse,
    SalesDayPath,
    SalesDepletionResponse,
)
from restaurant_hub.features.inventory.application.dtos.sales_depletion import (
    DepleteSalesDayCommand,
    GetSalesDepletionQuery,
)
from restaurant_hub.features.inventory.application.ports.out.access_guard import (
    PERMISSION_MANAGE_STOCK,
    AuthorizedScope,
)
from restaurant_hub.features.inventory.application.use_cases.deplete_sales_day import (
    DepleteSalesDayUseCase,
)
from restaurant_hub.features.inventory.application.use_cases.get_sales_depletion import (
    GetSalesDepletionUseCase,
)

router = APIRouter()


def _stock_scope(unit_id: str, actor: CurrentActor, guard: InventoryAccessGuard) -> AuthorizedScope:
    """O escopo do estoque na unidade do path."""
    unit = validate_identifier(unit_id, entity="unidade")
    return guard.authorize(actor, PERMISSION_MANAGE_STOCK, unit_id=unit)


StockScope = Annotated[AuthorizedScope, Depends(_stock_scope)]


def _get_deplete_sales_day() -> DepleteSalesDayUseCase:
    not_wired("inventory_deplete_sales_day")


def _get_get_sales_depletion() -> GetSalesDepletionUseCase:
    not_wired("inventory_get_sales_depletion")


@router.put("/units/{unit_id}/sales-depletions/{day}", response_model=SalesDepletionResponse)
def deplete_sales_day(
    day: SalesDayPath,
    actor: CurrentActor,
    scope: StockScope,
    use_case: Annotated[DepleteSalesDayUseCase, Depends(_get_deplete_sales_day)],
) -> SalesDepletionResponse:
    """Baixa a venda do dia, ou refaz a baixa com a venda e as fichas de agora, sem somar."""
    result = use_case.execute(
        DepleteSalesDayCommand(
            actor=actor, tenant_id=scope.tenant_id, unit_id=scope.unit_id, day=day
        )
    )
    return SalesDepletionResponse.from_result(result)


@router.get(
    "/units/{unit_id}/sales-depletions/{day}", response_model=ConsultedSalesDepletionResponse
)
def get_sales_depletion(
    day: SalesDayPath,
    actor: CurrentActor,
    scope: StockScope,
    use_case: Annotated[GetSalesDepletionUseCase, Depends(_get_get_sales_depletion)],
) -> ConsultedSalesDepletionResponse:
    """O que o dia baixou e o que falta refazer; 404 se a venda do dia não foi importada."""
    result = use_case.execute(
        GetSalesDepletionQuery(
            actor=actor, tenant_id=scope.tenant_id, unit_id=scope.unit_id, day=day
        )
    )
    return ConsultedSalesDepletionResponse.from_result(result)
