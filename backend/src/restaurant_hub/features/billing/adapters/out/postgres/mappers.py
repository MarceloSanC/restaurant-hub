"""Domínio ↔ linha das tabelas de billing; a reidratação passa pelos construtores."""

from datetime import UTC
from typing import Any

from sqlalchemy import Row

from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.entities.payment import Payment, Receipt
from restaurant_hub.features.billing.domain.entities.signup import Signup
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


# --- Stage 13.5: cadastro público ---


def signup_to_row(signup: Signup) -> dict[str, Any]:
    """`Signup` → colunas de `signups`."""
    return {
        "tenant_id": signup.tenant_id,
        "restaurant_name": signup.restaurant_name,
        "owner_name": signup.owner_name,
        "owner_email": signup.owner_email,
        "terms_version": signup.terms_version,
        "accepted_at": signup.accepted_at,
        "link_fingerprint": signup.link_fingerprint,
        "expires_at": signup.expires_at,
        "confirmed_at": signup.confirmed_at,
    }


def row_to_signup(row: Row[Any]) -> Signup:
    """Linha de `signups` → `Signup`, com os instantes em UTC."""
    return Signup(
        tenant_id=TenantId(row.tenant_id),
        restaurant_name=row.restaurant_name,
        owner_name=row.owner_name,
        owner_email=row.owner_email,
        terms_version=row.terms_version,
        accepted_at=row.accepted_at.astimezone(UTC),
        link_fingerprint=row.link_fingerprint,
        expires_at=row.expires_at.astimezone(UTC),
        confirmed_at=None if row.confirmed_at is None else row.confirmed_at.astimezone(UTC),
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
