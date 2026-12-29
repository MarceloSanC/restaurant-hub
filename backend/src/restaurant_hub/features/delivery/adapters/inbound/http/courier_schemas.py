"""Schemas das rotas sem login: o que o entregador manda e vê pelo link (ADR 12.4.0001 §3).

As respostas são declaradas campo a campo, sem herdar das da equipe: nelas não há restaurante,
unidade, saída, entregador nem versão. O valor a receber viaja como texto, como em `schemas.py`.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from restaurant_hub.features.delivery.adapters.inbound.http.schemas import CustomerResponse
from restaurant_hub.features.delivery.application.dtos.results import (
    CourierOutcomeResult,
    RunResult,
    RunStopResult,
)
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeliveredRequest(_Request):
    """A parada foi entregue."""

    outcome: Literal[DeliveryStatus.DELIVERED]


class NotDeliveredRequest(_Request):
    """A parada não foi entregue, e por quê."""

    outcome: Literal[DeliveryStatus.NOT_DELIVERED]
    reason: NotDeliveredReason


CourierOutcomeRequest = Annotated[
    DeliveredRequest | NotDeliveredRequest, Field(discriminator="outcome")
]


class CourierStopResponse(BaseModel):
    """Uma parada; `customer`, `note` e `map_url` nulos são o dado que venceu o prazo de guarda."""

    delivery_id: str
    customer: CustomerResponse | None
    amount_due: str
    note: str | None
    map_url: str | None
    outcome: DeliveryStatus | None
    not_delivered_reason: NotDeliveredReason | None

    @classmethod
    def from_result(cls, result: RunStopResult) -> "CourierStopResponse":
        """Result → resposta."""
        customer = result.delivery.customer
        return cls(
            delivery_id=result.delivery.delivery_id,
            customer=None
            if customer is None
            else CustomerResponse(
                name=customer.name, address=customer.address, phone=customer.phone
            ),
            amount_due=str(result.delivery.amount_due),
            note=result.delivery.note,
            map_url=result.map_url,
            outcome=result.outcome,
            not_delivered_reason=result.not_delivered_reason,
        )


class CourierRunResponse(BaseModel):
    """A saída do link, com as paradas na ordem; só se marca desfecho com ela `en_route`."""

    status: RunStatus
    stops: list[CourierStopResponse]

    @classmethod
    def from_result(cls, result: RunResult) -> "CourierRunResponse":
        """Result → resposta."""
        return cls(
            status=result.status,
            stops=[CourierStopResponse.from_result(stop) for stop in result.stops],
        )


class CourierOutcomeResponse(BaseModel):
    """O desfecho gravado, sem dado do cliente; com `run_finished`, o link não abre mais nada."""

    delivery_id: str
    outcome: DeliveryStatus
    not_delivered_reason: NotDeliveredReason | None
    finished_at: datetime
    run_finished: bool

    @classmethod
    def from_result(cls, result: CourierOutcomeResult) -> "CourierOutcomeResponse":
        """Result → resposta."""
        return cls(
            delivery_id=result.delivery_id,
            outcome=result.outcome,
            not_delivered_reason=result.not_delivered_reason,
            finished_at=result.finished_at,
            run_finished=result.run_finished,
        )
