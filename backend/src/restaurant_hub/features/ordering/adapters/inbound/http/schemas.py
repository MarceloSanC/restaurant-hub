"""Schemas Pydantic de request e response da equipe — BC ordering.

**Preço e total viajam como texto** (`"89.90"`), como a quantidade de estoque: um número JSON passa
por ponto flutuante em quase todo cliente.

Os requests recusam campo desconhecido, e nenhum aceita restaurante, unidade, autor, nome de
produto ou preço.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from restaurant_hub.features.ordering.application.dtos.results import (
    DiningTableResult,
    OrderItemResult,
    OrderResult,
    QueuedOrderResult,
    TableOverviewResult,
    TableServiceDetailResult,
    TableServiceResult,
)
from restaurant_hub.features.ordering.domain.value_objects.order_author import AuthorKind
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.shared.application.input_limits import MAX_ID_LENGTH, MAX_LIST_ITEMS


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateTableRequest(_Request):
    """Cadastro de mesa; o código é sorteado aqui."""

    name: str


class UpdateTableRequest(_Request):
    """O que muda na mesa; campo ausente ou nulo fica como está."""

    name: str | None = None
    active: Annotated[bool | None, Field(strict=True)] = None


class OrderItemRequest(_Request):
    """Um item do pedido; o nome e o preço são os do cardápio."""

    product_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    quantity: Annotated[int, Field(strict=True)]
    note: str | None = None


class PlaceOrderRequest(_Request):
    """O que a mesa pediu desta vez.

    `request_id` é um UUID sorteado na tela para este envio: repeti-lo com o mesmo valor devolve o
    pedido já lançado. Sem ele, cada envio é um pedido.
    """

    items: Annotated[list[OrderItemRequest], Field(max_length=MAX_LIST_ITEMS)]
    request_id: UUID | None = None


class ChangeOrderStatusRequest(_Request):
    """O estado novo, sobre a versão que a pessoa viu."""

    status: OrderStatus
    expected_version: Annotated[int, Field(strict=True)]


class DiningTableResponse(BaseModel):
    """A mesa; `code` é o que o QR code dela carrega."""

    table_id: str
    name: str
    code: str
    active: bool

    @classmethod
    def from_result(cls, result: DiningTableResult) -> "DiningTableResponse":
        """Result → resposta."""
        return cls(
            table_id=result.table_id, name=result.name, code=result.code, active=result.active
        )


class TableServiceResponse(BaseModel):
    """O atendimento; `closed_by` e `closed_at` nulos enquanto aberto."""

    service_id: str
    table_id: str
    opened_by: str
    opened_at: datetime
    closed_by: str | None
    closed_at: datetime | None

    @classmethod
    def from_result(cls, result: TableServiceResult) -> "TableServiceResponse":
        """Result → resposta."""
        return cls(
            service_id=result.service_id,
            table_id=result.table_id,
            opened_by=result.opened_by,
            opened_at=result.opened_at,
            closed_by=result.closed_by,
            closed_at=result.closed_at,
        )


class TableOverviewResponse(DiningTableResponse):
    """A mesa na lista da unidade, com o atendimento aberto nela, se houver."""

    open_service: TableServiceResponse | None

    @classmethod
    def from_overview(cls, result: TableOverviewResult) -> "TableOverviewResponse":
        """Result → resposta."""
        service = result.open_service
        return cls(
            table_id=result.table.table_id,
            name=result.table.name,
            code=result.table.code,
            active=result.table.active,
            open_service=None if service is None else TableServiceResponse.from_result(service),
        )


class OrderItemResponse(BaseModel):
    """Um item, com o nome e o preço do instante do pedido."""

    product_id: str
    name: str
    unit_price: str
    quantity: int
    note: str | None
    total: str

    @classmethod
    def from_result(cls, result: OrderItemResult) -> "OrderItemResponse":
        """Result → resposta."""
        return cls(
            product_id=result.product_id,
            name=result.name,
            unit_price=str(result.unit_price),
            quantity=result.quantity,
            note=result.note,
            total=str(result.total),
        )


class OrderResponse(BaseModel):
    """Um pedido; `author_id` é nulo quando quem pediu foi a mesa."""

    order_id: str
    service_id: str
    table_id: str
    author_kind: AuthorKind
    author_id: str | None
    items: list[OrderItemResponse]
    total: str
    placed_at: datetime
    status: OrderStatus
    status_changed_by: str | None
    status_changed_at: datetime | None
    version: int

    @classmethod
    def from_result(cls, result: OrderResult) -> "OrderResponse":
        """Result → resposta."""
        return cls(
            order_id=result.order_id,
            service_id=result.service_id,
            table_id=result.table_id,
            author_kind=AuthorKind(result.author_kind),
            author_id=result.author_id,
            items=[OrderItemResponse.from_result(item) for item in result.items],
            total=str(result.total),
            placed_at=result.placed_at,
            status=OrderStatus(result.status),
            status_changed_by=result.status_changed_by,
            status_changed_at=result.status_changed_at,
            version=result.version,
        )


class ListedOrderResponse(OrderResponse):
    """Um pedido lido; `author_name` é nulo quando foi a mesa ou a conta não tem nome."""

    author_name: str | None = None

    @classmethod
    def from_result(cls, result: OrderResult) -> "ListedOrderResponse":
        """Result → resposta."""
        order = OrderResponse.from_result(result)
        return cls(**order.model_dump(), author_name=result.author_name)


class QueuedOrderResponse(BaseModel):
    """Um pedido na fila da cozinha e a mesa a que vai."""

    table_name: str
    order: ListedOrderResponse

    @classmethod
    def from_result(cls, result: QueuedOrderResult) -> "QueuedOrderResponse":
        """Result → resposta."""
        return cls(
            table_name=result.table_name, order=ListedOrderResponse.from_result(result.order)
        )


class TableServiceDetailResponse(BaseModel):
    """O atendimento com os pedidos; `total` é a conta, sem os cancelados."""

    service: TableServiceResponse
    table_name: str
    orders: list[ListedOrderResponse]
    total: str

    @classmethod
    def from_result(cls, result: TableServiceDetailResult) -> "TableServiceDetailResponse":
        """Result → resposta."""
        return cls(
            service=TableServiceResponse.from_result(result.service),
            table_name=result.table_name,
            orders=[ListedOrderResponse.from_result(order) for order in result.orders],
            total=str(result.total),
        )
