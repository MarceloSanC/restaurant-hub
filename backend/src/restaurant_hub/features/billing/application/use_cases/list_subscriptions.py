"""Use case: o admin da plataforma lista as assinaturas.

A lista parte dos **restaurantes**, não das assinaturas gravadas: quem nunca pagou também
aparece, em teste. Sem paginação, como o diretório de restaurantes do admin (issue #282).
"""

from restaurant_hub.features.billing.application.dtos.queries import ListSubscriptionsQuery
from restaurant_hub.features.billing.application.dtos.results import (
    SubscriptionResult,
    to_subscription_result,
)
from restaurant_hub.features.billing.application.ports.out.access_guard import AccessGuard
from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantDirectory,
)
from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock


class ListSubscriptionsUseCase:
    """Uma linha por restaurante da plataforma, por nome."""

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

    def execute(self, query: ListSubscriptionsQuery) -> tuple[SubscriptionResult, ...]:
        """Todas as assinaturas, na ordem do diretório (L-RD2)."""
        # Autorização antes de tudo (ADR 0.0.0020).
        self._guard.authorize_platform(query.actor)
        today = billing_date(self._clock.now())
        restaurants = self._restaurants.list_restaurants()
        subscriptions = self._subscriptions.list_by_tenants(
            restaurant.tenant_id for restaurant in restaurants
        )
        return tuple(
            to_subscription_result(
                subscriptions[restaurant.tenant_id], restaurant, self._plan, today
            )
            for restaurant in restaurants
        )
