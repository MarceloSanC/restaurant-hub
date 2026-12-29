"""Results do BC delivery, em primitivos. O dado pessoal fica fora do `repr` (ADR 12.1.0002)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from restaurant_hub.features.delivery.domain.entities.courier import Courier
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.entities.delivery_run import DeliveryRun
from restaurant_hub.features.delivery.domain.services.map_link import map_link
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy


@dataclass(frozen=True)
class CourierResult:
    """O cadastro de um entregador."""

    courier_id: str
    name: str = field(repr=False)
    phone: str = field(repr=False)
    active: bool
    version: int


@dataclass(frozen=True)
class CustomerResult:
    """Quem recebe a entrega."""

    name: str = field(repr=False)
    address: str = field(repr=False)
    phone: str | None = field(repr=False)


@dataclass(frozen=True)
class DeliveryResult:
    """Uma entrega; `customer` ausente é o dado que já venceu o prazo de guarda."""

    delivery_id: str
    status: DeliveryStatus
    customer: CustomerResult | None
    amount_due: Decimal
    note: str | None = field(repr=False)
    courier_id: str | None
    not_delivered_reason: NotDeliveredReason | None
    created_at: datetime
    dispatched_at: datetime | None
    finished_at: datetime | None
    version: int


@dataclass(frozen=True)
class DeliveryDayResult:
    """As entregas de um dia, e que dia é.

    `open_from_previous_days` só vem na lista de hoje; o total conta também as que não couberam.
    """

    day: date
    deliveries: tuple[DeliveryResult, ...]
    open_from_previous_days: tuple[DeliveryResult, ...] = ()
    open_from_previous_days_total: int = 0


@dataclass(frozen=True)
class RunStopResult:
    """Uma parada: a entrega como está agora e o que houve com ela **nesta** saída.

    `map_url` ausente é o endereço que já venceu o prazo de guarda.
    """

    delivery: DeliveryResult
    map_url: str | None = field(repr=False)
    outcome: DeliveryStatus | None
    not_delivered_reason: NotDeliveredReason | None
    finished_at: datetime | None
    settled_by: SettledBy | None


@dataclass(frozen=True)
class RunResult:
    """Uma saída, com as paradas na ordem."""

    run_id: str
    status: RunStatus
    courier_id: str
    stops: tuple[RunStopResult, ...]
    created_at: datetime
    departed_at: datetime | None
    finished_at: datetime | None
    version: int


@dataclass(frozen=True)
class RunDayResult:
    """As saídas abertas num dia, e que dia é; o resto, como em `DeliveryDayResult`."""

    day: date
    runs: tuple[RunResult, ...]
    open_from_previous_days: tuple[RunResult, ...] = ()
    open_from_previous_days_total: int = 0


@dataclass(frozen=True)
class IssuedCourierLinkResult:
    """O link recém-gerado: é a única vez que o valor existe fora do celular do entregador."""

    courier_token: str = field(repr=False)
    issued_at: datetime


@dataclass(frozen=True)
class CourierLinkResult:
    """Desde quando o link da saída vale; `None` se nenhum vale."""

    issued_at: datetime | None


@dataclass(frozen=True)
class CourierOutcomeResult:
    """O desfecho gravado na parada, sem dado do cliente: a saída pode ter encerrado com ele."""

    delivery_id: str
    outcome: DeliveryStatus
    not_delivered_reason: NotDeliveredReason | None
    finished_at: datetime
    run_finished: bool


def to_courier_result(courier: Courier) -> CourierResult:
    """Projeta o entregador."""
    return CourierResult(
        courier_id=str(courier.id),
        name=courier.name,
        phone=courier.phone.value,
        active=courier.active,
        version=courier.version,
    )


def to_delivery_result(delivery: Delivery) -> DeliveryResult:
    """Projeta a entrega."""
    customer = delivery.customer
    return DeliveryResult(
        delivery_id=str(delivery.id),
        status=delivery.status,
        customer=None
        if customer is None
        else CustomerResult(
            name=customer.name,
            address=customer.address,
            phone=customer.phone.value if customer.phone is not None else None,
        ),
        amount_due=delivery.amount_due.value,
        note=delivery.note,
        courier_id=delivery.courier_id,
        not_delivered_reason=delivery.not_delivered_reason,
        created_at=delivery.created_at,
        dispatched_at=delivery.dispatched_at,
        finished_at=delivery.finished_at,
        version=delivery.version,
    )


def to_run_result(run: DeliveryRun, deliveries: Mapping[DeliveryId, Delivery]) -> RunResult:
    """Projeta a saída; `deliveries` tem ao menos as entregas dela."""
    stops = []
    for stop in run.stops:
        delivery = deliveries[stop.delivery_id]
        stops.append(
            RunStopResult(
                delivery=to_delivery_result(delivery),
                map_url=map_link(delivery.customer.address) if delivery.customer else None,
                outcome=stop.outcome,
                not_delivered_reason=stop.not_delivered_reason,
                finished_at=stop.finished_at,
                settled_by=stop.settled_by,
            )
        )
    return RunResult(
        run_id=str(run.id),
        status=run.status,
        courier_id=str(run.courier_id),
        stops=tuple(stops),
        created_at=run.created_at,
        departed_at=run.departed_at,
        finished_at=run.finished_at,
        version=run.version,
    )


def to_courier_outcome_result(run: DeliveryRun, delivery_id: DeliveryId) -> CourierOutcomeResult:
    """Projeta a parada, que tem de ter desfecho."""
    stop = run.stop_of(delivery_id)
    if stop is None or stop.outcome is None or stop.finished_at is None:
        raise RuntimeError("parada sem desfecho depois de gravada")
    return CourierOutcomeResult(
        delivery_id=str(delivery_id),
        outcome=stop.outcome,
        not_delivered_reason=stop.not_delivered_reason,
        finished_at=stop.finished_at,
        run_finished=run.status is RunStatus.FINISHED,
    )
