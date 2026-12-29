"""Fake in-memory do `ChargeRepository`, sob as mesmas leis L-CH* do adapter Postgres.

Grava a assinatura e o pagamento no fake do `SubscriptionRepository`, como o adapter grava nas
tabelas dele.
"""

import dataclasses
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime

from restaurant_hub.features.billing.application.errors import ChargeInProgressError
from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeRepository,
    ChargeSettlement,
)
from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from tests.fakes.features.billing.in_memory_subscription_repository import (
    InMemorySubscriptionRepository,
)


class InMemoryChargeRepository:
    """As cobranças por referência, com o que cada uma pagou e quando se encerrou."""

    def __init__(self, subscriptions: InMemorySubscriptionRepository | None = None) -> None:
        self._subscriptions = subscriptions or InMemorySubscriptionRepository()
        self._issuing: set[TenantId] = set()
        self.charges: dict[str, SubscriptionCharge] = {}
        self.paid_periods: dict[str, date] = {}
        self.closed: dict[str, datetime] = {}

    @contextmanager
    def issuing(self, tenant_id: TenantId) -> Iterator[None]:
        if tenant_id in self._issuing:
            raise ChargeInProgressError
        self._issuing.add(tenant_id)
        try:
            yield
        finally:
            self._issuing.discard(tenant_id)

    def find_pending(self, tenant_id: TenantId) -> SubscriptionCharge | None:
        for reference, charge in self.charges.items():
            done = reference in self.paid_periods or reference in self.closed
            if charge.tenant_id == tenant_id and not done:
                return charge
        return None

    def add(self, charge: SubscriptionCharge) -> None:
        assert self.find_pending(charge.tenant_id) is None, "já há uma cobrança pendente"
        assert charge.reference not in self.charges
        self.charges[charge.reference] = charge

    def attach_provider_reference(self, reference: str, provider_reference: str) -> None:
        self.charges[reference] = dataclasses.replace(
            self.charges[reference], provider_reference=provider_reference
        )

    def close(self, reference: str, closed_at: datetime) -> None:
        self.closed.setdefault(reference, closed_at)

    def settle(
        self,
        reference: str,
        provider_reference: str,
        decide: Callable[[Subscription], Settlement],
    ) -> ChargeSettlement:
        charge = self.charges.get(reference)
        if charge is None:
            return ChargeSettlement.UNKNOWN_CHARGE
        if reference in self.paid_periods:
            same = charge.provider_reference == provider_reference
            return ChargeSettlement.ALREADY_SETTLED if same else ChargeSettlement.PAID_TWICE
        store, tenant_id = self._subscriptions, charge.tenant_id
        settlement = decide(store.subscriptions.get(tenant_id, Subscription(tenant_id)))
        starts_on = settlement.payment.period.starts_on
        store.subscriptions[tenant_id] = settlement.subscription
        store.payments[tenant_id, starts_on] = settlement.payment
        self.attach_provider_reference(reference, provider_reference)
        self.paid_periods[reference] = starts_on
        return ChargeSettlement.SETTLED


_conforms: ChargeRepository = InMemoryChargeRepository()
