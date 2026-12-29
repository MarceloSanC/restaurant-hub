"""Rota da importação dos pedidos do PDV (Stage 12.5), na forma das de `router.py`."""

from typing import Annotated

from fastapi import APIRouter, Depends

from restaurant_hub.features.delivery.adapters.inbound.http.dependencies import (
    CurrentActor,
    DeliveryAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.delivery.adapters.inbound.http.pos_import_schemas import (
    ImportPosOrdersRequest,
    PosOrdersImportResponse,
)
from restaurant_hub.features.delivery.application.dtos.pos_import import ImportPosOrdersCommand
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
)
from restaurant_hub.features.delivery.application.use_cases.import_pos_orders import (
    ImportPosOrdersUseCase,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import UnitId

router = APIRouter(tags=["delivery"])


def _get_import_pos_orders() -> ImportPosOrdersUseCase:
    not_wired("delivery_import_pos_orders")


@router.post("/units/{unit_id}/deliveries/pos-import", response_model=PosOrdersImportResponse)
def import_pos_orders(
    unit_id: str,
    payload: ImportPosOrdersRequest,
    actor: CurrentActor,
    guard: DeliveryAccessGuard,
    use_case: Annotated[ImportPosOrdersUseCase, Depends(_get_import_pos_orders)],
) -> PosOrdersImportResponse:
    """Traz do PDV os pedidos de entrega própria do dia; repetir não duplica nem desfaz nada."""
    unit = validate_identifier(unit_id, entity="unidade")
    scope = guard.authorize(actor, PERMISSION_MANAGE_DELIVERIES, unit_id=unit)
    result = use_case.execute(
        ImportPosOrdersCommand(
            actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit), day=payload.day
        )
    )
    return PosOrdersImportResponse.from_result(result)
