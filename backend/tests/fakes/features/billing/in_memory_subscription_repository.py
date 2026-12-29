"""Fake in-memory do `SubscriptionRepository`, sob as mesmas leis L-SU* do adapter Postgres."""

from collections.abc import Callable, Iterable, Mapping
from datetime import date

from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.entities.payment import Payment
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId


class InMemorySubscriptionRepository:
    """Assinaturas e pagamentos em dicionários; `calls` registra cada operação."""

    def __init__(self) -> None:
        self.subscriptions: dict[TenantId, Subscription] = {}
        self.payments: dict[tuple[TenantId, date], Payment] = {}
        self.calls: list[str] = []

    def seed(self, subscription: Subscription) -> None:
        """Grava a assinatura como está, fora do port."""
        self.subscriptions[subscription.tenant_id] = subscription

    def find_by_tenant(self, tenant_id: TenantId) -> Subscription:
        self.calls.append("find_by_tenant")
        return self._stored(tenant_id)

    def list_by_tenants(self, tenant_ids: Iterable[TenantId]) -> Mapping[TenantId, Subscription]:
        self.calls.append("list_by_tenants")
        return {tenant_id: self._stored(tenant_id) for tenant_id in tenant_ids}

    def record_payment(
        self,
        tenant_id: TenantId,
        starts_on: date,
        settle: Callable[[Subscription, Payment | None], Settlement],
    ) -> Settlement:
        self.calls.append("record_payment")
        settlement = settle(self._stored(tenant_id), self.payments.get((tenant_id, starts_on)))
        if not settlement.already_recorded:
            self.subscriptions[tenant_id] = settlement.subscription
            self.payments[tenant_id, settlement.payment.period.starts_on] = settlement.payment
        return settlement

    def _stored(self, tenant_id: TenantId) -> Subscription:
        """L-SU1."""
        return self.subscriptions.get(tenant_id, Subscription(tenant_id))


_conforms: SubscriptionRepository = InMemorySubscriptionRepository()
