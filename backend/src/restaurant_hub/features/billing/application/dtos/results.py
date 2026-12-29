"""Results do BC billing. Nenhuma entidade sai da camada."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from restaurant_hub.features.billing.application.ports.out.restaurant_directory import (
    RestaurantEntry,
)
from restaurant_hub.features.billing.domain.entities.subscription import (
    Subscription,
    SubscriptionStatus,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import BillingPeriod
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod
from restaurant_hub.features.billing.domain.value_objects.plan import Plan


@dataclass(frozen=True)
class SubscriptionResult:
    """A assinatura de um restaurante, no dia da consulta.

    Attributes:
        tenant_id: o restaurante.
        restaurant_name: o nome dele.
        status: o estado hoje.
        trial_ends_on: o último dia do teste; `None` se o teste não tem prazo.
        paid_through: o último dia pago; `None` se nada foi pago.
        suspends_on: o dia em que passa a suspensa; só em atraso.
        cancelled_on: o primeiro dia sem assinatura; pode estar no futuro.
        next_period: o que o próximo pagamento cobre, se for registrado hoje.
        unit_count: quantas unidades o restaurante tem.
        unit_price: o preço mensal por unidade; `None` enquanto não foi definido.
        monthly_amount: preço vezes unidades; `None` sem preço.
        read_only: o restaurante só consulta hoje; sempre `False` com o bloqueio desligado.
        read_only_from: o dia futuro em que passa a só consulta; `None` se não há um marcado,
            se ele já só consulta ou com o bloqueio desligado.
    """

    tenant_id: str
    restaurant_name: str
    status: SubscriptionStatus
    trial_ends_on: date | None
    paid_through: date | None
    suspends_on: date | None
    cancelled_on: date | None
    next_period: BillingPeriod
    unit_count: int
    unit_price: Decimal | None
    monthly_amount: Decimal | None
    read_only: bool
    read_only_from: date | None


def to_subscription_result(
    subscription: Subscription, restaurant: RestaurantEntry, plan: Plan, today: date
) -> SubscriptionResult:
    """Projeta a assinatura no resultado, com as condições em vigor."""
    grace_days = plan.overdue_grace_days
    status = subscription.status(today, grace_days=grace_days)
    read_only_from = subscription.read_only_from(today, grace_days=grace_days)
    return SubscriptionResult(
        tenant_id=str(subscription.tenant_id),
        restaurant_name=restaurant.name,
        status=status,
        trial_ends_on=subscription.trial_ends_on,
        paid_through=subscription.paid_through,
        suspends_on=subscription.suspends_on(today, grace_days=grace_days),
        cancelled_on=subscription.cancelled_on,
        next_period=subscription.next_period(today, grace_days=grace_days),
        unit_count=restaurant.unit_count,
        unit_price=plan.unit_price.amount if plan.unit_price is not None else None,
        monthly_amount=plan.monthly_amount(restaurant.unit_count),
        read_only=plan.blocks_writes and status.is_read_only,
        read_only_from=read_only_from if plan.blocks_writes else None,
    )


# --- Stage 13.5: cadastro público ---


@dataclass(frozen=True)
class ConfirmedSignupResult:
    """O link em que o dono define a senha. Fora do `repr`: é credencial."""

    setup_link: str = field(repr=False)


# --- cobrança pelo provedor (Stage 13.3) -------------------------------------------------


@dataclass(frozen=True)
class ChargeResult:
    """A cobrança que o dono paga na página do provedor.

    Attributes:
        paid: ela já estava paga, e a assinatura foi estendida; não há o que pagar.
        method: o meio.
        amount: o valor.
        due_on: o vencimento.
        payment_page_url: a página do provedor; `None` só quando `paid`.
    """

    paid: bool
    method: PaymentMethod
    amount: Decimal
    due_on: date
    payment_page_url: str | None


@dataclass(frozen=True)
class SignupAvailabilityResult:
    """Se o cadastro público aceita pedidos.

    Attributes:
        is_open: as rotas do cadastro existem agora.
        terms_version: a versão dos termos a aceitar; `None` com o cadastro fechado.
    """

    is_open: bool
    terms_version: str | None
