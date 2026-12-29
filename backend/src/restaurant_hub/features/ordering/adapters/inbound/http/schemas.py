"""Schemas Pydantic de request e response, e o conversor de preço — BC ordering.

**Preço e total viajam como texto**, nos dois sentidos (`"89.90"`), como a quantidade de estoque: um
número JSON passa por ponto flutuante em quase todo cliente. Número no lugar do texto é 422.

Os requests recusam campo desconhecido, e nenhum aceita restaurante, unidade ou autor.
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Final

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
from restaurant_hub.features.ordering.domain.exceptions.errors import InvalidPriceError
from restaurant_hub.features.ordering.domain.value_objects.order_author import AuthorKind
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus

# Só dígitos ASCII, ponto decimal e sinal. `Decimal()` aceitaria também `1_000`, `1e3`, `NaN` e
# dígitos de outros alfabetos.
_DECIMAL_TEXT: Final = re.compile(r"-?[0-9]{1,20}(\.[0-9]{1,20})?")


def to_price(raw: str) -> Decimal:
    """Texto → `Decimal`; casas, sinal e teto são do domínio.

    Raises:
        InvalidPriceError: não é um número decimal com ponto (422).
    """
    if _DECIMAL_TEXT.fullmatch(raw) is None:
        raise InvalidPriceError("use só dígitos e ponto decimal, como 89.90")
    return Decimal(raw)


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
    """Um item do pedido; `name` e `unit_price` passam a vir do cardápio na Stage 11.4."""

    product_id: str
    name: str
    unit_price: str
    quantity: Annotated[int, Field(strict=True)]
    note: str | None = None


class PlaceOrderRequest(_Request):
    """O que a mesa pediu desta vez."""

    items: list[OrderItemRequest]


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


class QueuedOrderResponse(BaseModel):
    """Um pedido na fila da cozinha e a mesa a que vai."""

    table_name: str
    order: OrderResponse

    @classmethod
    def from_result(cls, result: QueuedOrderResult) -> "QueuedOrderResponse":
        """Result → resposta."""
        return cls(table_name=result.table_name, order=OrderResponse.from_result(result.order))


class TableServiceDetailResponse(BaseModel):
    """O atendimento com os pedidos; `total` é a conta, sem os cancelados."""

    service: TableServiceResponse
    table_name: str
    orders: list[OrderResponse]
    total: str

    @classmethod
    def from_result(cls, result: TableServiceDetailResult) -> "TableServiceDetailResponse":
        """Result → resposta."""
        return cls(
            service=TableServiceResponse.from_result(result.service),
            table_name=result.table_name,
            orders=[OrderResponse.from_result(order) for order in result.orders],
            total=str(result.total),
        )
