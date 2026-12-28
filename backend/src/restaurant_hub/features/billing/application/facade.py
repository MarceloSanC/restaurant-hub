"""Fachada de leitura de billing — o único módulo de billing que outro BC pode importar.

A forma da `CatalogReadFacade` (ADR 4.4.0004): entra e sai primitivo, **não autoriza** e nunca
cruza restaurante. Serve à regra de acesso em atraso (Stage 13.4) e ao cadastro público (13.5).

**Ela informa, não decide.** O que um estado permite fazer é da 13.4. Todo restaurante tem
resposta: o que não tem nada gravado está em teste sem prazo, então quem consome nunca trata
ausência como falta de pagamento.

A montagem no `composition_root` (e o par no contrato `bc-independence`, se quem consumir for
outro BC) entra com o primeiro consumidor.
"""

from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock


@dataclass(frozen=True)
class SubscriptionState:
    """O estado da assinatura hoje, em primitivos.

    Attributes:
        status: `trial`, `active`, `overdue`, `suspended` ou `cancelled`.
        trial_ends_on: o último dia do teste; `None` se não tem prazo.
        paid_through: o último dia pago; `None` se nada foi pago.
        suspends_on: o dia em que passa a suspensa; só em atraso.
        cancelled_on: o primeiro dia sem assinatura; pode estar no futuro.
    """

    status: str
    trial_ends_on: date | None
    paid_through: date | None
    suspends_on: date | None
    cancelled_on: date | None


class BillingReadFacade:
    """A leitura do estado da assinatura, sem autorizar."""

    def __init__(self, subscriptions: SubscriptionRepository, plan: Plan, clock: Clock) -> None:
        self._subscriptions = subscriptions
        self._plan = plan
        self._clock = clock

    def subscription_state(self, tenant_id: str) -> SubscriptionState:
        """O estado hoje; uma leitura no banco, e nenhuma em identity."""
        subscription = self._subscriptions.find_by_tenant(TenantId(tenant_id))
        today = billing_date(self._clock.now())
        grace_days = self._plan.overdue_grace_days
        return SubscriptionState(
            status=subscription.status(today, grace_days=grace_days).value,
            trial_ends_on=subscription.trial_ends_on,
            paid_through=subscription.paid_through,
            suspends_on=subscription.suspends_on(today, grace_days=grace_days),
            cancelled_on=subscription.cancelled_on,
        )
