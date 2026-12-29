"""Use case: trazer do PDV os pedidos de entrega própria de um dia (Stage 12.5, ADR 12.5.0001)."""

from datetime import date, datetime, timedelta, tzinfo

from restaurant_hub.features.delivery.application.dtos.pos_import import (
    ImportPosOrdersCommand,
    PosOrdersImportResult,
    SkippedOrderReason,
    SkippedOrderResult,
)
from restaurant_hub.features.delivery.application.dtos.results import to_delivery_result
from restaurant_hub.features.delivery.application.errors import InvalidImportDayError
from restaurant_hub.features.delivery.application.ports.out.access_guard import (
    PERMISSION_MANAGE_DELIVERIES,
    AccessGuard,
)
from restaurant_hub.features.delivery.application.ports.out.pos_order_reader import (
    PosOrder,
    PosOrderReader,
    PosOrderState,
)
from restaurant_hub.features.delivery.application.ports.out.pos_order_repository import (
    ArrivedOrder,
    PosOrderRepository,
)
from restaurant_hub.features.delivery.application.ports.out.unit_timezone_reader import (
    UnitTimezoneReader,
)
from restaurant_hub.features.delivery.application.use_cases._day import day_window
from restaurant_hub.features.delivery.application.use_cases._pos_orders import (
    customer_name_of,
    note_of,
    phone_of,
    skip_reason,
)
from restaurant_hub.features.delivery.domain.entities.delivery import Delivery
from restaurant_hub.features.delivery.domain.exceptions.errors import DeliveryError
from restaurant_hub.features.delivery.domain.services.unit_day import day_of
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import Customer
from restaurant_hub.features.delivery.domain.value_objects.delivery_status import (
    DeliveryStatus,
    NotDeliveredReason,
)
from restaurant_hub.features.delivery.domain.value_objects.identifiers import DeliveryId
from restaurant_hub.shared.application.ports.out.clock import Clock
from restaurant_hub.shared.application.ports.out.id_generator import IdGenerator

_LEFT = (DeliveryStatus.EN_ROUTE, DeliveryStatus.DELIVERED)


class ImportPosOrdersUseCase:
    """Lê o dia inteiro no PDV e só então grava, de uma vez."""

    def __init__(  # noqa: PLR0913 — os colaboradores da importação
        self,
        pos: PosOrderReader,
        orders: PosOrderRepository,
        timezones: UnitTimezoneReader,
        ids: IdGenerator,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._pos = pos
        self._orders = orders
        self._timezones = timezones
        self._ids = ids
        self._clock = clock
        self._guard = guard

    def execute(self, command: ImportPosOrdersCommand) -> PosOrdersImportResult:
        """Cria uma entrega pendente por pedido novo e encerra a pendente do que foi cancelado.

        O pedido que já veio não muda aqui, ainda que tenha mudado no PDV. A entrega conta como
        digitada agora: é daqui que correm o dia dela e o prazo de guarda.

        Raises:
            InvalidImportDayError: o dia não é hoje nem ontem na unidade.
            UnitTimezoneUnavailableError: a unidade não tem fuso utilizável.
            PosKeysNeededError, PosShopNeededError: falta ligar o PDV; nada foi gravado.
            PosUnavailableError, PosUnexpectedAnswerError: o PDV falhou; nada foi gravado.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize(
            command.actor,
            PERMISSION_MANAGE_DELIVERIES,
            tenant_id=command.tenant_id,
            unit_id=command.unit_id,
        )
        tenant_id, unit_id = command.tenant_id, command.unit_id
        zone = self._timezones.timezone_of(tenant_id, unit_id)
        now = self._clock.now()
        _require_recent(command.day, day_of(now, zone))
        day, start, end = day_window(command.day, zone, now)

        read = self._pos.list_orders(tenant_id, unit_id, start, end, zone)

        cancelled = [order.order_id for order in read if order.state is PosOrderState.CANCELLED]
        known = self._orders.list_known(tenant_id, unit_id, [order.order_id for order in read])
        arrived: list[ArrivedOrder] = []
        skipped: list[SkippedOrderResult] = []
        for order in read:
            if order.order_id in known or order.state is PosOrderState.CANCELLED:
                continue
            # Um microssegundo a mais por pedido: a lista do dia fica na ordem do PDV.
            typed_at = now + timedelta(microseconds=len(arrived))
            made = self._delivery_of(command, order, zone, typed_at)
            if isinstance(made, Delivery):
                arrived.append(ArrivedOrder(order.order_id, made))
            else:
                skipped.append(
                    SkippedOrderResult(order.order_id, order.ordered_at, order.customer_name, made)
                )

        def cancel(delivery: Delivery) -> Delivery | None:
            if delivery.status is not DeliveryStatus.PENDING:
                return None
            return delivery.fail(NotDeliveredReason.CANCELLED, now)

        outcome = self._orders.apply_import(tenant_id, unit_id, arrived, cancelled, cancel)
        return PosOrdersImportResult(
            day=day,
            imported=tuple(to_delivery_result(item) for item in outcome.imported),
            cancelled=tuple(to_delivery_result(item) for item in outcome.cancelled),
            cancelled_after_leaving=tuple(
                to_delivery_result(item) for item in outcome.untouched if item.status in _LEFT
            ),
            skipped=tuple(skipped),
        )

    def _delivery_of(
        self, command: ImportPosOrdersCommand, order: PosOrder, zone: tzinfo, at: datetime
    ) -> Delivery | SkippedOrderReason:
        reason = skip_reason(order)
        if reason is not None:
            return reason
        try:
            return Delivery(
                id=DeliveryId(str(self._ids.next_id())),
                tenant_id=command.tenant_id,
                unit_id=command.unit_id,
                customer=Customer(customer_name_of(order), order.address or "", phone_of(order)),
                amount_due=AmountDue(order.amount),
                note=note_of(order, zone),
                created_at=at,
            )
        except DeliveryError:
            # Um pedido torto não impede os outros de entrar.
            return SkippedOrderReason.INVALID_DATA


def _require_recent(day: date | None, today: date) -> None:
    """Ontem vale por causa da madrugada; antes disso, a entrega já não está para sair."""
    if day is not None and day not in (today, today - timedelta(days=1)):
        raise InvalidImportDayError
