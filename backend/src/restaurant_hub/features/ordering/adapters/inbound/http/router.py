"""Rotas HTTP do BC ordering para a equipe (Stage 11.2).

Adapter fino: valida identificadores, autoriza a permissão na unidade do path, converte o corpo,
chama **um** use case e mapeia o result. O tenant de todo command sai do escopo autorizado, nunca
da requisição (ADR 0.0.0005), e a unidade é a do path (ADR 3.6.0001).

Toda rota pede login. A do cliente, pelo código da mesa, é da Stage 11.4.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from restaurant_hub.features.ordering.adapters.inbound.http.dependencies import (
    CurrentActor,
    OrderingAccessGuard,
    not_wired,
    validate_identifier,
)
from restaurant_hub.features.ordering.adapters.inbound.http.schemas import (
    ChangeOrderStatusRequest,
    CreateTableRequest,
    DiningTableResponse,
    OrderResponse,
    PlaceOrderRequest,
    QueuedOrderResponse,
    TableOverviewResponse,
    TableServiceDetailResponse,
    TableServiceResponse,
    UpdateTableRequest,
    to_price,
)
from restaurant_hub.features.ordering.application.dtos.commands import (
    ChangeOrderStatusCommand,
    CloseTableServiceCommand,
    CreateTableCommand,
    OpenTableServiceCommand,
    OrderLine,
    PlaceOrderCommand,
    RotateTableCodeCommand,
    UpdateTableCommand,
)
from restaurant_hub.features.ordering.application.dtos.queries import (
    GetTableServiceQuery,
    ListKitchenQueueQuery,
    ListTablesQuery,
)
from restaurant_hub.features.ordering.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TABLES,
    PERMISSION_OPERATE_ORDERING,
)
from restaurant_hub.features.ordering.application.use_cases.change_order_status import (
    ChangeOrderStatusUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.close_table_service import (
    CloseTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.create_table import (
    CreateTableUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.get_table_service import (
    GetTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_kitchen_queue import (
    ListKitchenQueueUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.list_tables import (
    ListTablesUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.open_table_service import (
    OpenTableServiceUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.place_order import (
    PlaceOrderUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.rotate_table_code import (
    RotateTableCodeUseCase,
)
from restaurant_hub.features.ordering.application.use_cases.update_table import (
    UpdateTableUseCase,
)
from restaurant_hub.features.ordering.domain.value_objects.identifiers import (
    DiningTableId,
    OrderId,
    ProductId,
    TableServiceId,
    UnitId,
)

router = APIRouter(tags=["ordering"])

_UNIT = "unidade"
_TABLE = "mesa"
_SERVICE = "atendimento"
_ORDER = "pedido"


def _get_change_order_status() -> ChangeOrderStatusUseCase:
    not_wired("ordering_change_order_status")


def _get_close_table_service() -> CloseTableServiceUseCase:
    not_wired("ordering_close_table_service")


def _get_create_table() -> CreateTableUseCase:
    not_wired("ordering_create_table")


def _get_get_table_service() -> GetTableServiceUseCase:
    not_wired("ordering_get_table_service")


def _get_list_kitchen_queue() -> ListKitchenQueueUseCase:
    not_wired("ordering_list_kitchen_queue")


def _get_list_tables() -> ListTablesUseCase:
    not_wired("ordering_list_tables")


def _get_open_table_service() -> OpenTableServiceUseCase:
    not_wired("ordering_open_table_service")


def _get_place_order() -> PlaceOrderUseCase:
    not_wired("ordering_place_order")


def _get_rotate_table_code() -> RotateTableCodeUseCase:
    not_wired("ordering_rotate_table_code")


def _get_update_table() -> UpdateTableUseCase:
    not_wired("ordering_update_table")


# ---------------------------------------------------------------------------
# Mesas
# ---------------------------------------------------------------------------


@router.get(
    "/units/{unit_id}/tables",
    response_model=list[TableOverviewResponse],
)
def list_tables(
    unit_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[ListTablesUseCase, Depends(_get_list_tables)],
) -> list[TableOverviewResponse]:
    """As mesas da unidade, inclusive as desativadas, e quais estão ocupadas."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        ListTablesQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
        )
    )
    return [TableOverviewResponse.from_overview(item) for item in result]


@router.post(
    "/units/{unit_id}/tables",
    response_model=DiningTableResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_table(
    unit_id: str,
    payload: CreateTableRequest,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[CreateTableUseCase, Depends(_get_create_table)],
) -> DiningTableResponse:
    """Cadastra a mesa, já com o código do QR code."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_MANAGE_TABLES, unit_id=unit)
    result = use_case.execute(
        CreateTableCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            name=payload.name,
        )
    )
    return DiningTableResponse.from_result(result)


@router.patch(
    "/units/{unit_id}/tables/{table_id}",
    response_model=DiningTableResponse,
)
def update_table(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    table_id: str,
    payload: UpdateTableRequest,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[UpdateTableUseCase, Depends(_get_update_table)],
) -> DiningTableResponse:
    """Renomeia, desativa ou reativa a mesa."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    table = validate_identifier(table_id, entity=_TABLE)
    scope = guard.authorize(actor, PERMISSION_MANAGE_TABLES, unit_id=unit)
    result = use_case.execute(
        UpdateTableCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            table_id=DiningTableId(table),
            name=payload.name,
            active=payload.active,
        )
    )
    return DiningTableResponse.from_result(result)


@router.post(
    "/units/{unit_id}/tables/{table_id}/code",
    response_model=DiningTableResponse,
)
def rotate_table_code(
    unit_id: str,
    table_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[RotateTableCodeUseCase, Depends(_get_rotate_table_code)],
) -> DiningTableResponse:
    """Troca o código da mesa; o QR code impresso deixa de valer."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    table = validate_identifier(table_id, entity=_TABLE)
    scope = guard.authorize(actor, PERMISSION_MANAGE_TABLES, unit_id=unit)
    result = use_case.execute(
        RotateTableCodeCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            table_id=DiningTableId(table),
        )
    )
    return DiningTableResponse.from_result(result)


# ---------------------------------------------------------------------------
# Atendimento
# ---------------------------------------------------------------------------


@router.post(
    "/units/{unit_id}/tables/{table_id}/services",
    response_model=TableServiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def open_table_service(
    unit_id: str,
    table_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[OpenTableServiceUseCase, Depends(_get_open_table_service)],
) -> TableServiceResponse:
    """Abre o atendimento da mesa; se já há um aberto, 409."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    table = validate_identifier(table_id, entity=_TABLE)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        OpenTableServiceCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            table_id=DiningTableId(table),
        )
    )
    return TableServiceResponse.from_result(result)


@router.get(
    "/units/{unit_id}/table-services/{service_id}",
    response_model=TableServiceDetailResponse,
)
def get_table_service(
    unit_id: str,
    service_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[GetTableServiceUseCase, Depends(_get_get_table_service)],
) -> TableServiceDetailResponse:
    """O atendimento, os pedidos dele e o total da conta."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    service = validate_identifier(service_id, entity=_SERVICE)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        GetTableServiceQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            service_id=TableServiceId(service),
        )
    )
    return TableServiceDetailResponse.from_result(result)


@router.post(
    "/units/{unit_id}/table-services/{service_id}/close",
    response_model=TableServiceResponse,
)
def close_table_service(
    unit_id: str,
    service_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[CloseTableServiceUseCase, Depends(_get_close_table_service)],
) -> TableServiceResponse:
    """Encerra o atendimento; com pedido por entregar, 409."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    service = validate_identifier(service_id, entity=_SERVICE)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        CloseTableServiceCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            service_id=TableServiceId(service),
        )
    )
    return TableServiceResponse.from_result(result)


# ---------------------------------------------------------------------------
# Pedidos e fila da cozinha
# ---------------------------------------------------------------------------


@router.post(
    "/units/{unit_id}/table-services/{service_id}/orders",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
)
def place_order(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    service_id: str,
    payload: PlaceOrderRequest,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[PlaceOrderUseCase, Depends(_get_place_order)],
) -> OrderResponse:
    """Lança um pedido em nome do atendente."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    service = validate_identifier(service_id, entity=_SERVICE)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        PlaceOrderCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            service_id=TableServiceId(service),
            lines=tuple(
                OrderLine(
                    product_id=ProductId(item.product_id),
                    name=item.name,
                    unit_price=to_price(item.unit_price),
                    quantity=item.quantity,
                    note=item.note,
                )
                for item in payload.items
            ),
        )
    )
    return OrderResponse.from_result(result)


@router.get(
    "/units/{unit_id}/kitchen-queue",
    response_model=list[QueuedOrderResponse],
)
def list_kitchen_queue(
    unit_id: str,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[ListKitchenQueueUseCase, Depends(_get_list_kitchen_queue)],
) -> list[QueuedOrderResponse]:
    """Os pedidos por entregar da unidade, do mais antigo para o mais novo."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        ListKitchenQueueQuery(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
        )
    )
    return [QueuedOrderResponse.from_result(item) for item in result]


@router.patch(
    "/units/{unit_id}/orders/{order_id}",
    response_model=OrderResponse,
)
def change_order_status(  # noqa: PLR0913 — endereço (2) + corpo + ator, guard e use case
    unit_id: str,
    order_id: str,
    payload: ChangeOrderStatusRequest,
    actor: CurrentActor,
    guard: OrderingAccessGuard,
    use_case: Annotated[ChangeOrderStatusUseCase, Depends(_get_change_order_status)],
) -> OrderResponse:
    """Passa o pedido adiante ou o cancela; se outra pessoa o mudou antes, 409."""
    unit = validate_identifier(unit_id, entity=_UNIT)
    order = validate_identifier(order_id, entity=_ORDER)
    scope = guard.authorize(actor, PERMISSION_OPERATE_ORDERING, unit_id=unit)
    result = use_case.execute(
        ChangeOrderStatusCommand(
            actor=actor,
            tenant_id=scope.tenant_id,
            unit_id=UnitId(unit),
            order_id=OrderId(order),
            status=payload.status,
            expected_version=payload.expected_version,
        )
    )
    return OrderResponse.from_result(result)
