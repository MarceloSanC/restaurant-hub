"""A assinatura do restaurante: as datas gravadas, e o estado calculado a partir delas.

**O estado não é gravado.** `status` é função das datas e do dia de hoje, então a assinatura
vence, entra em atraso e é suspensa sem que ninguém abra uma tela nem rode uma tarefa (ADR
13.1.0001). O que muda por decisão de alguém (pagar, cancelar) muda uma data.

**Restaurante sem assinatura gravada está em teste sem prazo** (`Subscription(tenant_id)`). É
o caso de todo restaurante criado pelo admin da plataforma, os de antes desta entrega
inclusive: ninguém perde acesso por não ter sido migrado. O prazo começa a contar no primeiro
pagamento, ou no cadastro público (`start_trial`).
"""

import dataclasses
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Final

from restaurant_hub.features.billing.domain.entities.payment import Payment, Receipt
from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidReceiptError,
    InvalidSubscriptionError,
    NotTheNextPeriodError,
    PeriodAlreadyPaidError,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import BillingPeriod
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId

_ONE_DAY: Final = timedelta(days=1)
_LAST_POSSIBLE_DAY: Final = 31


class SubscriptionStatus(StrEnum):
    """Conjunto fechado dos estados."""

    TRIAL = "trial"
    ACTIVE = "active"
    OVERDUE = "overdue"
    SUSPENDED = "suspended"
    CANCELLED = "cancelled"

    @property
    def is_read_only(self) -> bool:
        """Se o restaurante neste estado só consulta (ADR 13.4.0001).

        Quem aplica é a configuração (`Plan.blocks_writes`); aqui é só a regra.
        """
        return self in (SubscriptionStatus.SUSPENDED, SubscriptionStatus.CANCELLED)


@dataclass(frozen=True)
class Settlement:
    """O resultado de registrar um pagamento.

    Attributes:
        subscription: a assinatura depois dele.
        payment: o pagamento do período; o já gravado, se era repetição.
        already_recorded: o período já estava pago com o mesmo recebimento; nada a gravar.
    """

    subscription: "Subscription"
    payment: Payment
    already_recorded: bool


@dataclass(frozen=True)
class Subscription:
    """A assinatura de um restaurante. Há uma por restaurante, e o id dela é o dele.

    Attributes:
        tenant_id: o restaurante.
        trial_ends_on: o último dia do teste; `None` é teste sem prazo.
        paid_through: o último dia pago; `None` antes do primeiro pagamento.
        billing_day: o dia do mês em que o período vira, fixado no primeiro pagamento e
            refixado quando a cobrança recomeça.
        cancelled_on: o primeiro dia sem assinatura; pode estar no futuro.
    """

    tenant_id: TenantId
    trial_ends_on: date | None = None
    paid_through: date | None = None
    billing_day: int | None = None
    cancelled_on: date | None = None

    def __post_init__(self) -> None:
        if not self.tenant_id.strip():
            raise InvalidIdentifierError("restaurante da assinatura")
        if (self.paid_through is None) != (self.billing_day is None):
            raise InvalidSubscriptionError("o dia da cobrança existe se, e só se, algo foi pago")
        if self.billing_day is not None and not 1 <= self.billing_day <= _LAST_POSSIBLE_DAY:
            raise InvalidSubscriptionError("o dia da cobrança vai de 1 a 31")

    @classmethod
    def start_trial(cls, tenant_id: TenantId, *, today: date, trial_days: int) -> "Subscription":
        """O teste de quem se cadastrou hoje: o resto de hoje e mais `trial_days` dias."""
        return cls(tenant_id, trial_ends_on=today + timedelta(days=trial_days))

    @property
    def covered_until(self) -> date | None:
        """O último dia coberto, pago ou em teste; `None` é teste sem prazo."""
        return max(
            (day for day in (self.trial_ends_on, self.paid_through) if day is not None),
            default=None,
        )

    def status(self, today: date, *, grace_days: int) -> SubscriptionStatus:
        """O estado em `today`, com `grace_days` dias de atraso tolerados."""
        if self.cancelled_on is not None and today >= self.cancelled_on:
            return SubscriptionStatus.CANCELLED
        covered = self.covered_until
        if covered is None:
            return SubscriptionStatus.TRIAL
        if today <= covered:
            paid = self.paid_through is not None
            return SubscriptionStatus.ACTIVE if paid else SubscriptionStatus.TRIAL
        if today <= covered + timedelta(days=grace_days):
            return SubscriptionStatus.OVERDUE
        return SubscriptionStatus.SUSPENDED

    def suspends_on(self, today: date, *, grace_days: int) -> date | None:
        """O dia em que a assinatura em atraso passa a suspensa; `None` fora do atraso."""
        covered = self.covered_until
        if covered is None or self.status(today, grace_days=grace_days) is not (
            SubscriptionStatus.OVERDUE
        ):
            return None
        return covered + timedelta(days=grace_days + 1)

    def read_only_from(self, today: date, *, grace_days: int) -> date | None:
        """O dia futuro em que passa a só consulta, se ninguém agir; `None` se não há um marcado.

        É o do fim da tolerância, em atraso, ou o do cancelamento já pedido, o que vier antes. A
        assinatura em dia não tem: ela ainda vai atrasar antes.
        """
        if self.status(today, grace_days=grace_days).is_read_only:
            return None
        return min(
            (
                day
                for day in (self.suspends_on(today, grace_days=grace_days), self.cancelled_on)
                if day is not None
            ),
            default=None,
        )

    def next_period(self, today: date, *, grace_days: int) -> BillingPeriod:
        """O período que o próximo pagamento cobre.

        Continua do dia seguinte ao último coberto, inclusive em atraso: pagar atrasado não
        desloca o vencimento. Passada a tolerância, ou no teste sem prazo, recomeça hoje: o
        tempo em que o restaurante esteve suspenso não é cobrado.
        """
        starts_on, billing_day = self._next_start(today, grace_days)
        return BillingPeriod.month_from(starts_on, billing_day)

    def settle(
        self,
        starts_on: date,
        receipt: Receipt,
        *,
        recorded: Payment | None,
        today: date,
        grace_days: int,
    ) -> Settlement:
        """Registra o pagamento do período que começa em `starts_on`.

        `recorded` é o pagamento já gravado desse período, lido sob o mesmo lock da escrita.
        Com o mesmo recebimento, a repetição devolve o que já havia e não estende nada.

        O pagamento desfaz o cancelamento: quem pagou assina.

        Raises:
            PeriodAlreadyPaidError: o período está pago com outro valor ou outra data.
            InvalidReceiptError: recebimento com data no futuro.
            NotTheNextPeriodError: o período não é o próximo a pagar.
        """
        if recorded is not None:
            if not recorded.receipt.same_money_as(receipt):
                raise PeriodAlreadyPaidError(starts_on)
            return Settlement(self, recorded, already_recorded=True)
        if receipt.received_on > today:
            raise InvalidReceiptError("a data do recebimento está no futuro")
        expected, billing_day = self._next_start(today, grace_days)
        if starts_on != expected:
            raise NotTheNextPeriodError(starts_on, expected)
        period = BillingPeriod.month_from(starts_on, billing_day)
        renewed = dataclasses.replace(
            self, paid_through=period.ends_on, billing_day=billing_day, cancelled_on=None
        )
        return Settlement(renewed, Payment(self.tenant_id, period, receipt), already_recorded=False)

    def cancel(self, today: date) -> "Subscription":
        """Cancela ao fim do que já está pago ou em teste; sem nada coberto, cancela hoje."""
        if self.cancelled_on is not None:
            return self
        covered = self.covered_until
        if covered is None or covered < today:
            return dataclasses.replace(self, cancelled_on=today)
        return dataclasses.replace(self, cancelled_on=covered + _ONE_DAY)

    def _next_start(self, today: date, grace_days: int) -> tuple[date, int]:
        """O início do próximo período e o dia do mês em que ele vira."""
        covered = self.covered_until
        if covered is None or today > covered + timedelta(days=grace_days):
            return today, today.day
        starts_on = covered + _ONE_DAY
        return starts_on, self.billing_day or starts_on.day
