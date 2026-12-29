"""Schemas das rotas sem login: o que o cliente na mesa manda e vê (ADR 11.4.0001 §5).

As respostas são declaradas campo a campo, sem herdar das da equipe: nelas não há restaurante,
unidade, id de mesa ou de pedido, autor, nem quem mudou o estado. Os preços viajam como texto, como
em `schemas.py`.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from restaurant_hub.features.ordering.application.dtos.results import (
    CustomerMenuResult,
    CustomerOrderItemResult,
    CustomerOrderResult,
    CustomerOrdersResult,
)
from restaurant_hub.features.ordering.application.ports.out.menu import MenuGroup, MenuProduct
from restaurant_hub.features.ordering.domain.entities.order import MAX_ORDER_ITEMS
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.shared.application.input_limits import MAX_ID_LENGTH


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CustomerOrderItemRequest(_Request):
    """Um item; nome e preço são os do cardápio, e mandá-los é erro."""

    product_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    quantity: Annotated[int, Field(strict=True)]
    note: str | None = None


class PlaceCustomerOrderRequest(_Request):
    """O pedido do cliente.

    `visit_id` é o que o cardápio informou. `request_id` é um UUID sorteado no celular para este
    envio: repetir o envio com o mesmo valor não cria outro pedido.
    """

    visit_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    request_id: UUID
    items: Annotated[list[CustomerOrderItemRequest], Field(max_length=MAX_ORDER_ITEMS)]


class CustomerMenuProductResponse(BaseModel):
    """Um produto à venda; o esgotado aparece, e pedi-lo é recusado."""

    product_id: str
    name: str
    description: str | None
    price: str
    sold_out: bool

    @classmethod
    def from_product(cls, product: MenuProduct) -> "CustomerMenuProductResponse":
        """Produto do cardápio → resposta."""
        return cls(
            product_id=product.product_id,
            name=product.name,
            description=product.description,
            price=str(product.price),
            sold_out=product.sold_out,
        )


class CustomerMenuGroupResponse(BaseModel):
    """Um grupo do cardápio; `name` nulo reúne os produtos sem grupo."""

    name: str | None
    products: list[CustomerMenuProductResponse]

    @classmethod
    def from_group(cls, group: MenuGroup) -> "CustomerMenuGroupResponse":
        """Grupo do cardápio → resposta."""
        return cls(
            name=group.name,
            products=[CustomerMenuProductResponse.from_product(p) for p in group.products],
        )


class CustomerMenuResponse(BaseModel):
    """O cardápio; `visit_id` é nulo enquanto a equipe não abre a mesa, e então não se pede."""

    table_name: str
    visit_id: str | None
    groups: list[CustomerMenuGroupResponse]

    @classmethod
    def from_result(cls, result: CustomerMenuResult) -> "CustomerMenuResponse":
        """Result → resposta."""
        return cls(
            table_name=result.table_name,
            visit_id=result.visit_id,
            groups=[CustomerMenuGroupResponse.from_group(group) for group in result.groups],
        )


class CustomerOrderItemResponse(BaseModel):
    """Um item, com o nome e o preço do instante do pedido."""

    name: str
    unit_price: str
    quantity: int
    note: str | None
    total: str

    @classmethod
    def from_result(cls, result: CustomerOrderItemResult) -> "CustomerOrderItemResponse":
        """Result → resposta."""
        return cls(
            name=result.name,
            unit_price=str(result.unit_price),
            quantity=result.quantity,
            note=result.note,
            total=str(result.total),
        )


class CustomerOrderResponse(BaseModel):
    """Um pedido da mesa e em que pé ele está."""

    items: list[CustomerOrderItemResponse]
    total: str
    placed_at: datetime
    status: OrderStatus

    @classmethod
    def from_result(cls, result: CustomerOrderResult) -> "CustomerOrderResponse":
        """Result → resposta."""
        return cls(
            items=[CustomerOrderItemResponse.from_result(item) for item in result.items],
            total=str(result.total),
            placed_at=result.placed_at,
            status=OrderStatus(result.status),
        )


class CustomerOrdersResponse(BaseModel):
    """Os pedidos do atendimento aberto; `total` é a conta, sem os cancelados."""

    table_name: str
    visit_id: str | None
    orders: list[CustomerOrderResponse]
    total: str

    @classmethod
    def from_result(cls, result: CustomerOrdersResult) -> "CustomerOrdersResponse":
        """Result → resposta."""
        return cls(
            table_name=result.table_name,
            visit_id=result.visit_id,
            orders=[CustomerOrderResponse.from_result(order) for order in result.orders],
            total=str(result.total),
        )
