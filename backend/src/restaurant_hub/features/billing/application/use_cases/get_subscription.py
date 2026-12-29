"""Use case: o dono vê a assinatura do restaurante."""

from restaurant_hub.features.billing.application.dtos.queries import GetSubscriptionQuery
from restaurant_hub.features.billing.application.dtos.results import (
    SubscriptionResult,
    to_subscription_result,
)
from restaurant_hub.features.billing.application.errors import RestaurantNotFoundError
from restaurant_hub.features.billing.application.ports.out.access_guard import (
    PERMISSION_MANAGE_TENANT,
    AccessGuard,
)
from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantDirectory,
)
from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock


class GetSubscriptionUseCase:
    """Lê a assinatura e a projeta no dia de hoje."""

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

    def execute(self, query: GetSubscriptionQuery) -> SubscriptionResult:
        """A assinatura, que todo restaurante tem.

        Raises:
            RestaurantNotFoundError: identity não conhece o restaurante.
        """
        # Autorização do alvo antes de tudo (ADR 0.0.0020).
        self._guard.authorize_tenant(
            query.actor, PERMISSION_MANAGE_TENANT, tenant_id=query.tenant_id
        )
        restaurant = self._restaurants.find_restaurant(query.tenant_id)
        if restaurant is None:
            raise RestaurantNotFoundError(query.tenant_id)
        return to_subscription_result(
            self._subscriptions.find_by_tenant(query.tenant_id),
            restaurant,
            self._plan,
            billing_date(self._clock.now()),
        )
