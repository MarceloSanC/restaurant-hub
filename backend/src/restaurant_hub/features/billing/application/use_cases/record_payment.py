"""Use case: o admin da plataforma marca um pagamento recebido por fora."""

from restaurant_hub.features.billing.application.dtos.commands import RecordPaymentCommand
from restaurant_hub.features.billing.application.dtos.results import (
    SubscriptionResult,
    to_subscription_result,
)
from restaurant_hub.features.billing.application.errors import RestaurantNotFoundError
from restaurant_hub.features.billing.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantDirectory,
)
from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.entities.payment import Receipt
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock


class RecordPaymentUseCase:
    """Estende a assinatura por um período, uma vez por período."""

    def __init__(
        self,
        subscriptions: SubscriptionRepository,
        restaurants: RestaurantDirectory,
        plan: Plan,
        clock: Clock,
        guard: AccessGuard,
    ) -> None:
        self._subscriptions = subscriptions
        self._restaurants = restaurants
        self._plan = plan
        self._clock = clock
        self._guard = guard

    def execute(self, command: RecordPaymentCommand) -> SubscriptionResult:
        """Registra o pagamento e devolve a assinatura; repetir devolve a mesma, sem estender.

        O valor recebido não é conferido com o do plano: o acordo é do dono da plataforma.

        Raises:
            RestaurantNotFoundError: identity não conhece o restaurante.
            InvalidMoneyError, InvalidReceiptError: valor ou data impossíveis.
            PeriodAlreadyPaidError: o período está pago com outro valor ou outra data.
            NotTheNextPeriodError: o período não é o próximo a pagar.
        """
        # Autorização antes de tudo (ADR 0.0.0020).
        admin = self._guard.authorize_platform(command.actor)
        restaurant = self._restaurants.find_restaurant(command.tenant_id)
        if restaurant is None:
            raise RestaurantNotFoundError(command.tenant_id)
        now = self._clock.now()
        today = billing_date(now)
        receipt = Receipt(
            amount=Money(command.amount),
            received_on=command.received_on,
            recorded_by=admin.user_id,
            recorded_at=now,
        )
        settlement = self._subscriptions.record_payment(
            command.tenant_id,
            command.period_starts_on,
            lambda subscription, recorded: subscription.settle(
                command.period_starts_on,
                receipt,
                recorded=recorded,
                today=today,
                grace_days=self._plan.overdue_grace_days,
            ),
        )
        return to_subscription_result(settlement.subscription, restaurant, self._plan, today)
