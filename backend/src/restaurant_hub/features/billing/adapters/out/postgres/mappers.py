"""Domínio ↔ linha das tabelas de billing; a reidratação passa pelos construtores."""

from datetime import UTC
from typing import Any

from sqlalchemy import Row

from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.entities.payment import Payment, Receipt
from restaurant_hub.features.billing.domain.entities.subscription import Subscription
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import BillingPeriod
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod


def subscription_to_row(subscription: Subscription) -> dict[str, Any]:
    """`Subscription` → colunas de `subscriptions`."""
    return {
        "tenant_id": subscription.tenant_id,
        "trial_ends_on": subscription.trial_ends_on,
        "paid_through": subscription.paid_through,
        "billing_day": subscription.billing_day,
        "cancelled_on": subscription.cancelled_on,
    }


def row_to_subscription(row: Row[Any]) -> Subscription:
    """Linha de `subscriptions` → `Subscription`."""
    return Subscription(
        tenant_id=TenantId(row.tenant_id),
        trial_ends_on=row.trial_ends_on,
        paid_through=row.paid_through,
        billing_day=row.billing_day,
        cancelled_on=row.cancelled_on,
    )


def payment_to_row(payment: Payment) -> dict[str, Any]:
    """`Payment` → colunas de `subscription_payments`."""
    return {
        "tenant_id": payment.tenant_id,
        "period_starts_on": payment.period.starts_on,
        "period_ends_on": payment.period.ends_on,
        "amount": payment.receipt.amount.amount,
        "received_on": payment.receipt.received_on,
        "recorded_by": payment.receipt.recorded_by,
        "recorded_at": payment.receipt.recorded_at,
    }


def row_to_payment(row: Row[Any]) -> Payment:
    """Linha de `subscription_payments` → `Payment`, com o instante em UTC."""
    return Payment(
        tenant_id=TenantId(row.tenant_id),
        period=BillingPeriod(row.period_starts_on, row.period_ends_on),
        receipt=Receipt(
            amount=Money(row.amount),
            received_on=row.received_on,
            recorded_by=row.recorded_by,
            # O psycopg devolve `timestamptz` no fuso da sessão.
            recorded_at=row.recorded_at.astimezone(UTC),
        ),
    )


def charge_to_row(charge: SubscriptionCharge) -> dict[str, Any]:
    """`SubscriptionCharge` → colunas de `subscription_charges`, sem as do que já aconteceu."""
    return {
        "reference": charge.reference,
        "tenant_id": charge.tenant_id,
        "requested_by": charge.requested_by,
        "payer_reference": charge.payer_reference,
        "method": charge.method.value,
        "amount": charge.amount.amount,
        "due_on": charge.due_on,
        "created_at": charge.created_at,
        "provider_reference": charge.provider_reference,
    }


def row_to_charge(row: Row[Any]) -> SubscriptionCharge:
    """Linha de `subscription_charges` → `SubscriptionCharge`, com o instante em UTC."""
    return SubscriptionCharge(
        reference=row.reference,
        tenant_id=TenantId(row.tenant_id),
        requested_by=row.requested_by,
        payer_reference=row.payer_reference,
        method=PaymentMethod(row.method),
        amount=Money(row.amount),
        due_on=row.due_on,
        created_at=row.created_at.astimezone(UTC),
        provider_reference=row.provider_reference,
    )
