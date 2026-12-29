"""Entidade `Delivery`: uma entrega própria da unidade e os seus estados (ADR 12.1.0001).

As transições são métodos daqui e **não recebem quem age**: a saída (`DeliveryRun`, Stage 12.3) e o
link do entregador (12.4) usam as mesmas, cada um com a sua autorização. Cada mudança devolve nova
instância na versão seguinte.

`customer` ausente é a entrega cujo prazo de guarda venceu (ADR 12.1.0002), e não uma entrega sem
cliente: quem cria sempre o informa.
"""

import dataclasses
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final

from restaurant_hub.features.delivery.domain.entities.courier import FIRST_VERSION, Courier
from restaurant_hub.features.delivery.domain.exceptions.errors import (
    CustomerDataErasedError,
    DeliveryAlreadyFinishedError,
    InvalidDeliveryNoteError,
    InvalidDeliveryRecordError,
    InvalidDeliveryTransitionError,
)
from restaurant_hub.features.delivery.domain.value_objects._text import text_defect
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import (
    CourierId,
    DeliveryId,
    TenantId,
    UnitId,
    require_identifier,
)

MAX_NOTE_LENGTH: Final = 500


@dataclass(frozen=True, eq=False)
class Delivery:
    """Uma entrega da unidade. Igualdade por identidade.

    Attributes:
        customer: quem recebe; `None` depois que o prazo de guarda venceu.
        amount_due: o que cobrar na porta.
        note: observação livre, apagada junto com o cliente.
        created_at: quando foi digitada; decide o dia dela e o prazo de guarda.
        courier_id: quem leva ou levou; `None` se não saiu nesta tentativa.
        dispatched_at: quando saiu.
        finished_at: quando foi encerrada.
        not_delivered_reason: só na não entregue.
        version: a versão gravada, para a mudança concorrente.
    """

    id: DeliveryId
    tenant_id: TenantId
    unit_id: UnitId
    customer: Customer | None = field(repr=False)
    amount_due: AmountDue
    created_at: datetime
    note: str | None = field(default=None, repr=False)
    status: DeliveryStatus = DeliveryStatus.PENDING
    courier_id: CourierId | None = None
    dispatched_at: datetime | None = None
    finished_at: datetime | None = None
    not_delivered_reason: NotDeliveredReason | None = None
    version: int = FIRST_VERSION

    def __post_init__(self) -> None:
        require_identifier(self.id, "entrega")
        require_identifier(self.tenant_id, "restaurante da entrega")
        require_identifier(self.unit_id, "unidade da entrega")
        if self.note is not None:
            defect = text_defect(self.note, MAX_NOTE_LENGTH)
            if defect is not None:
                raise InvalidDeliveryNoteError(defect)
        inconsistency = self._inconsistency()
        if inconsistency is not None:
            raise InvalidDeliveryRecordError(inconsistency)

    def _inconsistency(self) -> str | None:
        """O que nenhuma operação produz; só uma linha adulterada ou um defeito chega aqui."""
        rules = (
            (self.version >= FIRST_VERSION, "versão da entrega menor que 1"),
            (self.customer is not None or self.note is None, "observação sem cliente"),
            (
                (self.courier_id is None) == (self.dispatched_at is None),
                "entregador e hora da saída vêm juntos",
            ),
            (
                self.status is not DeliveryStatus.PENDING or self.courier_id is None,
                "pendente com entregador",
            ),
            (
                self.status not in (DeliveryStatus.EN_ROUTE, DeliveryStatus.DELIVERED)
                or self.courier_id is not None,
                "saiu sem entregador",
            ),
            (
                self.status.is_finished == (self.finished_at is not None),
                "hora do encerramento só na encerrada",
            ),
            (
                (self.status is DeliveryStatus.NOT_DELIVERED)
                == (self.not_delivered_reason is not None),
                "motivo só na não entregue",
            ),
        )
        return next((message for holds, message in rules if not holds), None)

    def edit(self, *, customer: Customer, amount_due: AmountDue, note: str | None) -> "Delivery":
        """A mesma entrega com os dados corrigidos, enquanto não foi encerrada.

        Raises:
            DeliveryAlreadyFinishedError: já foi encerrada.
        """
        if self.status.is_finished:
            raise DeliveryAlreadyFinishedError
        return dataclasses.replace(
            self, customer=customer, amount_due=amount_due, note=note, version=self.version + 1
        )

    def include_in_run(self) -> "Delivery":
        """Pendente ou não entregue → pendente, para entrar numa saída (ADR 12.3.0001).

        A não entregue volta a pendente para a nova tentativa; o que houve na anterior fica na
        parada da outra saída. **A versão sobe também na pendente**: quem ia cancelá-la sem saber
        da saída é recusado e olha de novo.

        Raises:
            InvalidDeliveryTransitionError: está em rota ou já foi entregue.
            CustomerDataErasedError: o prazo de guarda venceu e o endereço foi apagado.
        """
        self._require(DeliveryStatus.PENDING, DeliveryStatus.PENDING, DeliveryStatus.NOT_DELIVERED)
        self._require_customer()
        return dataclasses.replace(
            self,
            status=DeliveryStatus.PENDING,
            courier_id=None,
            dispatched_at=None,
            finished_at=None,
            not_delivered_reason=None,
            version=self.version + 1,
        )

    def dispatch(self, courier: Courier, at: datetime) -> "Delivery":
        """Pendente → em rota, com o entregador.

        Raises:
            InvalidDeliveryTransitionError: não está pendente.
            CustomerDataErasedError: o prazo de guarda venceu e o endereço foi apagado.
            InactiveCourierError: o entregador está desativado.
        """
        self._require(DeliveryStatus.EN_ROUTE, DeliveryStatus.PENDING)
        self._require_customer()
        courier.require_active()
        return dataclasses.replace(
            self,
            status=DeliveryStatus.EN_ROUTE,
            courier_id=courier.id,
            dispatched_at=at,
            version=self.version + 1,
        )

    def complete(self, at: datetime) -> "Delivery":
        """Em rota → entregue.

        Raises:
            InvalidDeliveryTransitionError: não está em rota.
        """
        self._require(DeliveryStatus.DELIVERED, DeliveryStatus.EN_ROUTE)
        return dataclasses.replace(
            self, status=DeliveryStatus.DELIVERED, finished_at=at, version=self.version + 1
        )

    def fail(self, reason: NotDeliveredReason, at: datetime) -> "Delivery":
        """Pendente ou em rota → não entregue, com o motivo.

        Raises:
            InvalidDeliveryTransitionError: já foi encerrada.
        """
        self._require(DeliveryStatus.NOT_DELIVERED, DeliveryStatus.PENDING, DeliveryStatus.EN_ROUTE)
        return dataclasses.replace(
            self,
            status=DeliveryStatus.NOT_DELIVERED,
            finished_at=at,
            not_delivered_reason=reason,
            version=self.version + 1,
        )

    def _require_customer(self) -> None:
        if self.customer is None:
            raise CustomerDataErasedError

    def _require(self, target: DeliveryStatus, *allowed: DeliveryStatus) -> None:
        if self.status not in allowed:
            raise InvalidDeliveryTransitionError(self.status.value, target.value)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Delivery):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
