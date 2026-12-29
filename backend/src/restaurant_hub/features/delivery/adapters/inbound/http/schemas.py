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
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from restaurant_hub.features.delivery.application.dtos.commands import DeliveryDetails
from restaurant_hub.features.delivery.application.dtos.results import (
    CourierLinkResult,
    CourierResult,
    DeliveryDayResult,
    DeliveryResult,
    IssuedCourierLinkResult,
    RunDayResult,
    RunResult,
    RunStopResult,
)
from restaurant_hub.features.delivery.domain.exceptions.errors import InvalidAmountDueError
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy
from restaurant_hub.shared.application.input_limits import MAX_ID_LENGTH, MAX_LIST_ITEMS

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


class _KeyedRequest(_Request):
    """O que cria. `request_id` é um UUID sorteado por quem envia, para este envio: repeti-lo com o
    mesmo valor devolve o que já foi criado. Sem ele, cada envio cria outro.
    """

    request_id: UUID | None = None

    @property
    def request_key(self) -> str | None:
        """A chave do envio, na forma em que se grava."""
        return None if self.request_id is None else str(self.request_id)


class CreateCourierRequest(_KeyedRequest):
    """Cadastro de entregador, que nasce ativo. `request_id` é um UUID deste envio: repeti-lo
    devolve o entregador já cadastrado.
    """

    name: str
    phone: str


class UpdateCourierRequest(_Request):
    """O cadastro inteiro; `active: false` desativa, sem apagar o histórico."""

    name: str
    phone: str
    active: StrictBool
    expected_version: ExpectedVersion


class _DeliveryRequest(_Request):
    """Os dados de uma entrega, ao criar e ao corrigir."""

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


class CreateDeliveryRequest(_DeliveryRequest, _KeyedRequest):
    """Uma entrega digitada; `amount_due` é o que cobrar na porta (`"0"` se já foi pago).
    `request_id` é um UUID deste envio: repeti-lo devolve a entrega já criada.
    """


class UpdateDeliveryRequest(_DeliveryRequest):
    """Os dados inteiros da entrega, corrigidos; telefone ou observação ausente é apagado."""

    expected_version: ExpectedVersion


class DispatchDeliveryRequest(_Request):
    """Saída para entrega, com quem leva."""

    courier_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    expected_version: ExpectedVersion


class CompleteDeliveryRequest(_Request):
    """Entrega feita."""

    expected_version: ExpectedVersion


class FailDeliveryRequest(_Request):
    """Entrega que não aconteceu, e por quê."""

    reason: NotDeliveredReason
    expected_version: ExpectedVersion


class StopRequest(_Request):
    """Uma entrega da saída, na versão que a pessoa viu."""

    delivery_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    expected_version: ExpectedVersion


class CreateRunRequest(_Request):
    """Uma saída em montagem: quem leva e as entregas, na ordem das paradas."""

    courier_id: Annotated[str, Field(max_length=MAX_ID_LENGTH)]
    stops: Annotated[list[StopRequest], Field(max_length=MAX_LIST_ITEMS)]


class UpdateRunRequest(CreateRunRequest):
    """O entregador e as paradas inteiros: reordena, inclui e retira de uma vez."""

    expected_version: ExpectedVersion


class DepartRunRequest(_Request):
    """A saída sai."""

    expected_version: ExpectedVersion


class CancelRunRequest(_Request):
    """A saída não vai sair."""

    expected_version: ExpectedVersion


class FailStopRequest(_Request):
    """A parada que não foi entregue, e por quê."""

    reason: NotDeliveredReason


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
    """As entregas digitadas num dia da unidade; `day` diz qual, no calendário dela.

    `open_from_previous_days` só vem preenchida na lista de hoje: as digitadas antes que ainda não
    terminaram, no máximo as 50 mais recentes. O total conta todas.
    """

    day: date
    deliveries: list[DeliveryResponse]
    open_from_previous_days: list[DeliveryResponse]
    open_from_previous_days_total: int

    @classmethod
    def from_result(cls, result: DeliveryDayResult) -> "DeliveryDayResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            deliveries=[DeliveryResponse.from_result(item) for item in result.deliveries],
            open_from_previous_days=[
                DeliveryResponse.from_result(item) for item in result.open_from_previous_days
            ],
            open_from_previous_days_total=result.open_from_previous_days_total,
        )


class RunStopResponse(BaseModel):
    """Uma parada. `delivery` é a entrega como está agora; `outcome`, o que houve nesta saída.

    `map_url` abre a rota no Google Maps e leva só o endereço; nulo se ele já foi apagado.
    `settled_by` diz se quem marcou foi a equipe ou o link do entregador, que não é uma conta.
    """

    delivery: DeliveryResponse
    map_url: str | None
    outcome: DeliveryStatus | None
    not_delivered_reason: NotDeliveredReason | None
    finished_at: datetime | None
    settled_by: SettledBy | None

    @classmethod
    def from_result(cls, result: RunStopResult) -> "RunStopResponse":
        """Result → resposta."""
        return cls(
            delivery=DeliveryResponse.from_result(result.delivery),
            map_url=result.map_url,
            outcome=result.outcome,
            not_delivered_reason=result.not_delivered_reason,
            finished_at=result.finished_at,
            settled_by=result.settled_by,
        )


class RunResponse(BaseModel):
    """Uma saída, com as paradas na ordem de entrega."""

    run_id: str
    status: RunStatus
    courier_id: str
    stops: list[RunStopResponse]
    created_at: datetime
    departed_at: datetime | None
    finished_at: datetime | None
    version: int

    @classmethod
    def from_result(cls, result: RunResult) -> "RunResponse":
        """Result → resposta."""
        return cls(
            run_id=result.run_id,
            status=result.status,
            courier_id=result.courier_id,
            stops=[RunStopResponse.from_result(stop) for stop in result.stops],
            created_at=result.created_at,
            departed_at=result.departed_at,
            finished_at=result.finished_at,
            version=result.version,
        )


class RunDayResponse(BaseModel):
    """As saídas abertas num dia da unidade; `day` diz qual, no calendário dela.

    `open_from_previous_days` só vem preenchida na lista de hoje: as de dias anteriores ainda em
    montagem ou em rota, no máximo as 50 mais recentes. O total conta todas.
    """

    day: date
    runs: list[RunResponse]
    open_from_previous_days: list[RunResponse]
    open_from_previous_days_total: int

    @classmethod
    def from_result(cls, result: RunDayResult) -> "RunDayResponse":
        """Result → resposta."""
        return cls(
            day=result.day,
            runs=[RunResponse.from_result(run) for run in result.runs],
            open_from_previous_days=[
                RunResponse.from_result(run) for run in result.open_from_previous_days
            ],
            open_from_previous_days_total=result.open_from_previous_days_total,
        )


class IssuedCourierLinkResponse(BaseModel):
    """O link recém-gerado do entregador. O valor só sai aqui: perdido, gera-se outro.

    A marca `x-credential` tira a resposta de todo cache (issue #61).
    """

    courier_token: Annotated[str, Field(json_schema_extra={"x-credential": True})]
    issued_at: datetime

    @classmethod
    def from_result(cls, result: IssuedCourierLinkResult) -> "IssuedCourierLinkResponse":
        """Result → resposta."""
        return cls(courier_token=result.courier_token, issued_at=result.issued_at)


class CourierLinkResponse(BaseModel):
    """Desde quando o link da saída vale; nulo se nenhum vale."""

    issued_at: datetime | None

    @classmethod
    def from_result(cls, result: CourierLinkResult) -> "CourierLinkResponse":
        """Result → resposta."""
        return cls(issued_at=result.issued_at)
