"""Rotas da lista do caixa, para a equipe (Stage 11.5, ADR 11.5.0001).

A lista mostra o pedido que não entrou no PDV, o que ficou sem certeza, o item sem código e o
cancelado que precisa sair de lá. Não há rota que envie na hora: quem envia é o comando agendado.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from restaurant_hub.features.ordering.adapters.inbound.http.dependencies import (
    CurrentActor,
    OrderingAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.ordering.adapters.inbound.http.till_schemas import (
    SeenTillOrderRequest,
    SettleTillOrderRequest,
    TillOrderResponse,
    TillSendingResponse,
)
from restaurant_hub.features.ordering.application.dtos.commands import (
    HoldTillOrderCommand,
    ResendTillOrderCommand,
    SettleTillOrderCommand,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetTillSendingQuery,
    ListTillOrdersQuery,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_OPERATE_ORDERING,
)
from restaurant_hub.features.ordering.application.use_cases.get_till_sending import (
    GetTillSendingUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.hold_till_order import (
    HoldTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_till_orders import (
    ListTillOrdersUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.resend_till_order import (
    ResendTillOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.settle_till_order import (
    SettleTillOrderUseCase,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import OrderId, UnitId

router = APIRouter(tags=["ordering"])

_UNIT = "unidade"
_ORDER = "pedido"


def _get_get_till_sending() -> GetTillSendingUseCase:
    not_wired("ordering_get_till_sending")


def _get_hold_till_order() -> HoldTillOrderUseCase:
    not_wired("ordering_hold_till_order")


def _get_list_till_orders() -> ListTillOrdersUseCase:
    not_wired("ordering_list_till_orders")


def _get_resend_till_order() -> ResendTillOrderUseCase:
    not_wired("ordering_resend_till_order")


def _get_settle_till_order() -> SettleTillOrderUseCase:
    not_wired("ordering_settle_till_order")


@router.get("/units/{unit_id}/till-orders", response_model=list[TillOrderResponse])
def list_till_orders(
    unit_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[ListTillOrdersUseCase, Depends(_get_list_till_orders)],
) -> list[TillOrderResponse]:
    """O que falta fazer no caixa, na ordem dos pedidos; vazia na unidade sem PDV ligado.

    Qual dos dois casos é a vazia, `till-sending` diz.
    """
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        ListTillOrdersQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit))
    )
    return [TillOrderResponse.from_result(item) for item in result]


@router.get("/units/{unit_id}/till-sending", response_model=TillSendingResponse)
def get_till_sending(
    unit_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[GetTillSendingUseCase, Depends(_get_get_till_sending)],
) -> TillSendingResponse:
    """Se os pedidos de mesa desta unidade vão sozinhos ao caixa; não diz por que não vão."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        GetTillSendingQuery(actor=actor, tenant_id=scope.tenant_id, unit_id=UnitId(unit))
    )
    return TillSendingResponse.from_result(result)


@router.post(
    "/units/{unit_id}/till-orders/{order_id}/settle", status_code=status.HTTP_204_NO_CONTENT
)
def settle_till_order(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    order_id: str,
    payload: SettleTillOrderRequest,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[SettleTillOrderUseCase, Depends(_get_settle_till_order)],
) -> None:
    """A pessoa fez no caixa o que `task` pedia; se o que falta já é outra coisa, 409."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    order = validate_identifier(order_id, entity=_ORDER)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    use_case.execute(
        SettleTillOrderCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            order_id=OrderId(order),
            task=payload.task,
            expected_version=payload.expected_version,
        )
    )


@router.post("/units/{unit_id}/till-orders/{order_id}/hold", status_code=status.HTTP_204_NO_CONTENT)
def hold_till_order(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    order_id: str,
    payload: SeenTillOrderRequest,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[HoldTillOrderUseCase, Depends(_get_hold_till_order)],
) -> None:
    """Tira da fila o pedido que alguém vai digitar, **antes de digitar**; com 409, não digite."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    order = validate_identifier(order_id, entity=_ORDER)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    use_case.execute(
        HoldTillOrderCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            order_id=OrderId(order),
            expected_version=payload.expected_version,
        )
    )


@router.post(
    "/units/{unit_id}/till-orders/{order_id}/resend", status_code=status.HTTP_204_NO_CONTENT
)
def resend_till_order(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    order_id: str,
    payload: SeenTillOrderRequest,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[ResendTillOrderUseCase, Depends(_get_resend_till_order)],
) -> None:
    """Envia de novo o que falhou ou ficou sem certeza, **depois de olhar o caixa**."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    order = validate_identifier(order_id, entity=_ORDER)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    use_case.execute(
        ResendTillOrderCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            order_id=OrderId(order),
            expected_version=payload.expected_version,
        )
    )
