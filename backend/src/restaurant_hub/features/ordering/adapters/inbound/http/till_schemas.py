"""Schemas da lista do caixa (Stage 11.5). Preço e total viajam como texto, como em `schemas.py`."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from restaurant_hub.features.ordering.application.dtos.results import (
    TillOrderItemResult,
    TillOrderResult,
    TillSendingResult,
)
from restaurant_hub.features.ordering.domain.value_objects.order_status import OrderStatus
from restaurant_hub.features.ordering.domain.value_objects.till import (
    TillProblem,
    TillState,
    TillTask,
)


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SettleTillOrderRequest(_Request):
    """O que a pessoa fez no caixa, sobre a versão que ela viu."""

    task: TillTask
    expected_version: Annotated[int, Field(strict=True)]


class SeenTillOrderRequest(_Request):
    """A versão que a pessoa viu, para tirar da fila ou enviar de novo."""

    expected_version: Annotated[int, Field(strict=True)]


class TillSendingResponse(BaseModel):
    """`sends_orders` falso: a unidade não envia, e cada pedido se digita no caixa."""

    sends_orders: bool

    @classmethod
    def from_result(cls, result: TillSendingResult) -> "TillSendingResponse":
        """Result → resposta."""
        return cls(sends_orders=result.sends_orders)


class TillOrderItemResponse(BaseModel):
    """Um item como se digita; `pos_code` nulo é produto sem código do caixa."""

    name: str
    pos_code: str | None
    unit_price: str
    quantity: int
    total: str
    left_out: bool

    @classmethod
    def from_result(cls, result: TillOrderItemResult) -> "TillOrderItemResponse":
        """Result → resposta."""
        return cls(
            name=result.name,
            pos_code=result.pos_code,
            unit_price=str(result.unit_price),
            quantity=result.quantity,
            total=str(result.total),
            left_out=result.left_out,
        )


class TillOrderResponse(BaseModel):
    """Um pedido que não está no caixa como devia.

    `task` nulo é o que só espera a próxima tentativa, em `next_attempt_at`; sem `problem`, é o que
    já devia ter saído. Em `type_items`, só os itens com `left_out` faltam lá.
    """

    order_id: str
    service_id: str
    table_name: str
    placed_at: datetime
    order_status: OrderStatus
    items: list[TillOrderItemResponse]
    total: str
    state: TillState
    task: TillTask | None
    problem: TillProblem | None
    attempts: int
    next_attempt_at: datetime | None
    till_order_id: str | None
    version: int

    @classmethod
    def from_result(cls, result: TillOrderResult) -> "TillOrderResponse":
        """Result → resposta."""
        return cls(
            order_id=result.order_id,
            service_id=result.service_id,
            table_name=result.table_name,
            placed_at=result.placed_at,
            order_status=OrderStatus(result.order_status),
            items=[TillOrderItemResponse.from_result(item) for item in result.items],
            total=str(result.total),
            state=TillState(result.state),
            task=None if result.task is None else TillTask(result.task),
            problem=None if result.problem is None else TillProblem(result.problem),
            attempts=result.attempts,
            next_attempt_at=result.next_attempt_at,
            till_order_id=result.till_order_id,
            version=result.version,
        )
