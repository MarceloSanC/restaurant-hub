"""Entidade `DeliveryRun`: a saída de um entregador com as paradas em ordem (ADR 12.3.0001).

A parada aponta para a entrega e, quando ela tem desfecho, **copia** o que aconteceu nesta saída:
a entrega pode voltar a pendente e ir em outra, e o que houve aqui não muda. Quem decide o
desfecho é a `Delivery`; a saída só o registra, e por isso os dois não discordam.
"""

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from restaurant_hub.features.delivery.domain.entities.courier import FIRST_VERSION, Courier
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    DeliveryNotInRunError,
    EmptyRunError,
    InvalidDeliveryRecordError,
    InvalidRunStatusError,
    InvalidRunStopsError,
    StopAlreadySettledError,
)
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    RunId,
    TenantId,
    UnitId,
    require_identifier,
)
from restaurant_hub.features.delivery.domain.value_objects.run_status import RunStatus
from restaurant_hub.features.delivery.domain.value_objects.settled_by import SettledBy

MAX_RUN_STOPS: Final = 50


@dataclass(frozen=True)
class RunStop:
    """Uma parada; sem `outcome` enquanto a entrega não tem desfecho nesta saída.

    `settled_by` diz por onde o desfecho foi marcado, e existe se, e só se, ele existe.
    """

    delivery_id: DeliveryId
    outcome: DeliveryStatus | None = None
    not_delivered_reason: NotDeliveredReason | None = None
    finished_at: datetime | None = None
    settled_by: SettledBy | None = None

    def __post_init__(self) -> None:
        require_identifier(self.delivery_id, "entrega da parada")
        coherent = (
            (self.outcome is None or self.outcome.is_finished)
            and (self.outcome is None) == (self.finished_at is None) == (self.settled_by is None)
            and (self.outcome is DeliveryStatus.NOT_DELIVERED)
            == (self.not_delivered_reason is not None)
        )
        if not coherent:
            raise InvalidDeliveryRecordError("desfecho da parada incompleto")

    def was_settled_as(self, reason: NotDeliveredReason | None) -> bool:
        """`True` se a parada já tem este desfecho; `reason` ausente é "entregue"."""
        return self.outcome is not None and self.not_delivered_reason is reason


@dataclass(frozen=True, eq=False)
class DeliveryRun:
    """Uma saída da unidade. Igualdade por identidade.

    Attributes:
        stops: as paradas, na ordem de entrega.
        created_at: quando foi aberta; decide o dia dela.
        departed_at: quando saiu; `None` na que está em montagem e na cancelada.
        finished_at: quando encerrou ou foi cancelada.
        version: a versão gravada, para a mudança concorrente.
    """

    id: RunId
    tenant_id: TenantId
    unit_id: UnitId
    courier_id: CourierId
    created_at: datetime
    stops: tuple[RunStop, ...]
    status: RunStatus = RunStatus.PLANNED
    departed_at: datetime | None = None
    finished_at: datetime | None = None
    version: int = FIRST_VERSION

    def __post_init__(self) -> None:
        require_identifier(self.id, "saída")
        require_identifier(self.tenant_id, "restaurante da saída")
        require_identifier(self.unit_id, "unidade da saída")
        require_identifier(self.courier_id, "entregador da saída")
        if len(self.stops) > MAX_RUN_STOPS:
            raise InvalidRunStopsError(f"passam do limite de {MAX_RUN_STOPS}")
        if len(set(self.delivery_ids)) != len(self.stops):
            raise InvalidRunStopsError("a mesma entrega aparece duas vezes")
        inconsistency = self._inconsistency()
        if inconsistency is not None:
            raise InvalidDeliveryRecordError(inconsistency)

    def _inconsistency(self) -> str | None:
        """O que nenhuma operação produz; só uma linha adulterada ou um defeito chega aqui."""
        left = self.status in (RunStatus.EN_ROUTE, RunStatus.FINISHED)
        pending = [stop for stop in self.stops if stop.outcome is None]
        rules = (
            (self.version >= FIRST_VERSION, "versão da saída menor que 1"),
            (left == (self.departed_at is not None), "hora da saída só na que saiu"),
            (
                self.status.is_open == (self.finished_at is None),
                "hora do encerramento só na encerrada ou cancelada",
            ),
            (left or len(pending) == len(self.stops), "desfecho em saída que não saiu"),
            (
                not left or bool(pending) == (self.status is RunStatus.EN_ROUTE),
                "a saída encerra com o último desfecho",
            ),
            (not left or bool(self.stops), "saiu sem parada"),
        )
        return next((message for holds, message in rules if not holds), None)

    @classmethod
    def plan(
        cls, run_id: RunId, courier: Courier, delivery_ids: Sequence[DeliveryId], at: datetime
    ) -> "DeliveryRun":
        """Uma saída em montagem, da unidade do entregador.

        Raises:
            InactiveCourierError: o entregador está desativado.
            InvalidRunStopsError: entrega repetida ou paradas demais.
        """
        courier.require_active()
        return cls(
            id=run_id,
            tenant_id=courier.tenant_id,
            unit_id=courier.unit_id,
            courier_id=courier.id,
            created_at=at,
            stops=tuple(RunStop(delivery_id) for delivery_id in delivery_ids),
        )

    @property
    def delivery_ids(self) -> tuple[DeliveryId, ...]:
        """As entregas, na ordem das paradas."""
        return tuple(stop.delivery_id for stop in self.stops)

    def stop_of(self, delivery_id: DeliveryId) -> RunStop | None:
        """A parada da entrega, ou `None` se ela não é desta saída."""
        return next((stop for stop in self.stops if stop.delivery_id == delivery_id), None)

    def replan(self, courier: Courier, delivery_ids: Sequence[DeliveryId]) -> "DeliveryRun":
        """A saída com o entregador e as paradas substituídos, antes de sair.

        Raises:
            InvalidRunStatusError: não está mais em montagem.
            InactiveCourierError: o entregador está desativado.
            InvalidRunStopsError: entrega repetida ou paradas demais.
        """
        self._require(RunStatus.PLANNED)
        courier.require_active()
        return self._next(
            courier_id=courier.id,
            stops=tuple(RunStop(delivery_id) for delivery_id in delivery_ids),
        )

    def depart(self, courier: Courier, at: datetime) -> "DeliveryRun":
        """Em montagem → em rota; quem põe cada entrega em rota é a `Delivery`.

        Raises:
            InvalidRunStatusError: não está em montagem.
            InactiveCourierError: o entregador foi desativado desde a montagem.
            EmptyRunError: não tem parada.
        """
        self._require(RunStatus.PLANNED)
        courier.require_active()
        if not self.stops:
            raise EmptyRunError
        return self._next(status=RunStatus.EN_ROUTE, courier_id=courier.id, departed_at=at)

    def cancel(self, at: datetime) -> "DeliveryRun":
        """Em montagem → cancelada; as entregas ficam pendentes e livres.

        Raises:
            InvalidRunStatusError: não está em montagem.
        """
        self._require(RunStatus.PLANNED)
        return self._next(status=RunStatus.CANCELLED, finished_at=at)

    def require_awaiting(self, delivery_id: DeliveryId) -> None:
        """Recusa a parada que não está à espera de desfecho.

        Raises:
            DeliveryNotInRunError: a entrega não é parada desta saída.
            StopAlreadySettledError: a parada já tem desfecho.
            InvalidRunStatusError: a saída não está em rota.
        """
        stop = self.stop_of(delivery_id)
        if stop is None:
            raise DeliveryNotInRunError(delivery_id)
        if stop.outcome is not None:
            raise StopAlreadySettledError(delivery_id)
        self._require(RunStatus.EN_ROUTE)

    def record(self, delivery: Delivery, by: SettledBy) -> "DeliveryRun":
        """A saída depois do desfecho de uma entrega dela, marcado por `by`.

        Em rota, a parada guarda o desfecho, e o último encerra a saída. Em montagem, a entrega
        foi cancelada antes de sair, e a parada some.

        Raises:
            DeliveryNotInRunError, StopAlreadySettledError, InvalidRunStatusError: a parada não
                está à espera de desfecho.
        """
        if self.status is RunStatus.PLANNED and delivery.id in self.delivery_ids:
            return self._next(
                stops=tuple(stop for stop in self.stops if stop.delivery_id != delivery.id)
            )
        self.require_awaiting(delivery.id)
        settled = RunStop(
            delivery_id=delivery.id,
            outcome=delivery.status,
            not_delivered_reason=delivery.not_delivered_reason,
            finished_at=delivery.finished_at,
            settled_by=by,
        )
        stops = tuple(settled if s.delivery_id == delivery.id else s for s in self.stops)
        if any(stop.outcome is None for stop in stops):
            return self._next(stops=stops)
        return self._next(stops=stops, status=RunStatus.FINISHED, finished_at=delivery.finished_at)

    def _next(self, **changes: object) -> "DeliveryRun":
        return dataclasses.replace(self, version=self.version + 1, **changes)  # type: ignore[arg-type]

    def _require(self, required: RunStatus) -> None:
        if self.status is not required:
            raise InvalidRunStatusError(self.status.value, required.value)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DeliveryRun):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
