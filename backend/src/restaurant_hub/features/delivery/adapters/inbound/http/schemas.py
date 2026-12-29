"""Schemas Pydantic de request e response, e o conversor de valor — BC delivery.

**Dinheiro viaja como texto**, nos dois sentidos (`"45.90"`), como o preço do cardápio: um número
JSON passa por ponto flutuante em quase todo cliente. Número no lugar do texto é 422.

Toda escrita sobre algo que já existe leva a versão que o editor viu (ADR 12.1.0001). Os requests
recusam campo desconhecido, e nenhum aceita restaurante ou unidade.
"""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from restaurant_hub.features.delivery.application.dtos.commands import DeliveryDetails
from restaurant_hub.features.delivery.application.dtos.results import (
    CourierResult,
    DeliveryDayResult,
    DeliveryResult,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidAmountDueError
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)

# O maior número que a coluna `INTEGER` guarda; acima dele o driver levantaria `DataError`.
MAX_VERSION: Final = 2**31 - 1

ExpectedVersion = Annotated[StrictInt, Field(ge=1, le=MAX_VERSION)]

# Só dígitos ASCII, ponto decimal e sinal. `Decimal()` aceitaria também `1_000`, `1e3`, `NaN`,
# espaço em volta e dígitos de outros alfabetos.
_DECIMAL_TEXT: Final = re.compile(r"-?[0-9]{1,20}(\.[0-9]{1,20})?")


def to_amount(raw: str) -> Decimal:
    """Texto → `Decimal`; casas, sinal e teto são do domínio.

    Raises:
        InvalidAmountDueError: não é um número decimal com ponto (422).
    """
    if _DECIMAL_TEXT.fullmatch(raw) is None:
        raise InvalidAmountDueError("deve ter só dígitos e ponto decimal, como 45.90")
    return Decimal(raw)


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateCourierRequest(_Request):
    """Cadastro de entregador, que nasce ativo."""

    name: str
    phone: str


class UpdateCourierRequest(_Request):
    """O cadastro inteiro; `active: false` desativa, sem apagar o histórico."""

    name: str
    phone: str
    active: StrictBool
    expected_version: ExpectedVersion


class CreateDeliveryRequest(_Request):
    """Uma entrega digitada; `amount_due` é o que cobrar na porta (`"0"` se já foi pago)."""

    customer_name: str
    address: str
    customer_phone: str | None = None
    amount_due: str
    note: str | None = None

    def to_details(self) -> DeliveryDetails:
        """Request → o que o command leva."""
        return DeliveryDetails(
            customer_name=self.customer_name,
            address=self.address,
            customer_phone=self.customer_phone,
            amount_due=to_amount(self.amount_due),
            note=self.note,
        )


class UpdateDeliveryRequest(CreateDeliveryRequest):
    """Os dados inteiros da entrega, corrigidos; telefone ou observação ausente é apagado."""

    expected_version: ExpectedVersion


class DispatchDeliveryRequest(_Request):
    """Saída para entrega, com quem leva."""

    courier_id: str
    expected_version: ExpectedVersion


class CompleteDeliveryRequest(_Request):
    """Entrega feita."""

    expected_version: ExpectedVersion


class FailDeliveryRequest(_Request):
    """Entrega que não aconteceu, e por quê."""

    reason: NotDeliveredReason
    expected_version: ExpectedVersion


class CourierResponse(BaseModel):
    """O cadastro de um entregador."""

    courier_id: str
    name: str
    phone: str
    active: bool
    version: int

    @classmethod
    def from_result(cls, result: CourierResult) -> "CourierResponse":
        """Result → resposta."""
        return cls(
            courier_id=result.courier_id,
            name=result.name,
            phone=result.phone,
            active=result.active,
            version=result.version,
        )


class CustomerResponse(BaseModel):
    """Quem recebe a entrega."""

    name: str
    address: str
    phone: str | None


class DeliveryResponse(BaseModel):
    """Uma entrega; `customer` nulo é o dado apagado pelo prazo de guarda."""

    delivery_id: str
    status: DeliveryStatus
    customer: CustomerResponse | None
    amount_due: str
    note: str | None
    courier_id: str | None
    not_delivered_reason: NotDeliveredReason | None
    created_at: datetime
    dispatched_at: datetime | None
    finished_at: datetime | None
    version: int

    @classmethod
    def from_result(cls, result: DeliveryResult) -> "DeliveryResponse":
        """Result → resposta."""
        customer = result.customer
        return cls(
            delivery_id=result.delivery_id,
            status=result.status,
            customer=None
            if customer is None
            else CustomerResponse(
                name=customer.name, address=customer.address, phone=customer.phone
            ),
            amount_due=str(result.amount_due),
            note=result.note,
            courier_id=result.courier_id,
            not_delivered_reason=result.not_delivered_reason,
            created_at=result.created_at,
            dispatched_at=result.dispatched_at,
            finished_at=result.finished_at,
            version=result.version,
        )


class DeliveryDayResponse(BaseModel):
    """As entregas digitadas num dia da unidade; `day` diz qual, no calendário dela."""

    day: date
    deliveries: list[DeliveryResponse]

    @classmethod
    def from_result(cls, result: DeliveryDayResult) -> "DeliveryDayResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            deliveries=[DeliveryResponse.from_result(item) for item in result.deliveries],
        )
