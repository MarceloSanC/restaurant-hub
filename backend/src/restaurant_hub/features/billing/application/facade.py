"""Fachadas de billing — o único módulo de billing que outro BC pode importar.

A forma da `CatalogReadFacade` (ADR 4.4.0004): entra e sai primitivo, **não autoriza** e nunca
cruza restaurante. Todo restaurante tem resposta: o que não tem nada gravado está em teste sem
prazo, então quem consome nunca trata ausência como falta de pagamento.

São duas. `BillingReadFacade` informa o estado. `BillingWriteAccessFacade` responde se o
restaurante pode gravar, e é a resposta que o ponto único da API usa (ADR 13.4.0001). Rota sem
login, em que o restaurante vem do recurso e não do token, pergunta a ela por
`accepts_writes`; o BC que o fizer acrescenta o par dele no contrato `bc-independence`.
"""

import logging
from dataclasses import dataclass
from datetime import date

from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import billing_date
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from restaurant_hub.shared.application.ports.out.clock import Clock

_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SubscriptionState:
    """O estado da assinatura hoje, em primitivos.

    Attributes:
        status: `trial`, `active`, `overdue`, `suspended` ou `cancelled`.
        trial_ends_on: o último dia do teste; `None` se não tem prazo.
        paid_through: o último dia pago; `None` se nada foi pago.
        suspends_on: o dia em que passa a suspensa; só em atraso.
        cancelled_on: o primeiro dia sem assinatura; pode estar no futuro.
        read_only: o restaurante só consulta hoje; sempre `False` com o bloqueio desligado.
    """

    status: str
    trial_ends_on: date | None
    paid_through: date | None
    suspends_on: date | None
    cancelled_on: date | None
    read_only: bool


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
        status = subscription.status(today, grace_days=grace_days)
        return SubscriptionState(
            status=status.value,
            trial_ends_on=subscription.trial_ends_on,
            paid_through=subscription.paid_through,
            suspends_on=subscription.suspends_on(today, grace_days=grace_days),
            cancelled_on=subscription.cancelled_on,
            read_only=self._plan.blocks_writes and status.is_read_only,
        )


class BillingWriteAccessFacade:
    """Se o restaurante pode gravar hoje.

    **Falha de leitura libera, e vai para o log** (ADR 13.4.0001): quem está em dia é a maioria, e
    parar a operação dele por um defeito nosso custa mais do que deixar um suspenso gravar.
    Não há cache: pagou, a próxima escrita já passa.
    """

    def __init__(self, billing: BillingReadFacade) -> None:
        self._billing = billing

    def accepts_writes(self, tenant_id: str) -> bool:
        """Uma leitura no banco; nunca levanta."""
        try:
            return not self._billing.subscription_state(tenant_id).read_only
        except Exception:
            _log.exception("assinatura ilegível, escrita liberada: restaurante=%s", tenant_id)
            return True
