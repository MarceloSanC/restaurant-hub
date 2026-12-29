"""Vocabulário curto das leis de billing."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

from restaurant_hub.features.billing.domain.entities.payment import Payment, Receipt
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money

T1 = TenantId("t1")
T2 = TenantId("t2")
HOJE = date(2027, 1, 31)

type Settle = Callable[[Subscription, Payment | None], Settlement]


def settling(starts_on: date, amount: str = "20.00", *, today: date = HOJE) -> Settle:
    """O `settle` do use case, com o recebimento de hoje."""
    receipt = Receipt(
        Money(Decimal(amount)), HOJE, "admin-1", datetime(2027, 1, 31, 15, 30, tzinfo=UTC)
    )
    return lambda subscription, recorded: subscription.settle(
        starts_on, receipt, recorded=recorded, today=today, grace_days=7
    )
