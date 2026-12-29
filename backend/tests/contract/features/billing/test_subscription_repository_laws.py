"""As leis L-SU1 a L-SU4 do `SubscriptionRepository`, contra o fake e contra o Postgres."""

from datetime import date

import pytest

from restaurant_hub.features.billing.application.ports.out.subscription_repository import (
    SubscriptionRepository,
)
from restaurant_hub.features.billing.domain.entities.payment import Payment
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.exceptions.errors import (
    NotTheNextPeriodError,
    PeriodAlreadyPaidError,
)
from tests.contract.features.billing.support import HOJE, T1, T2, settling

pytestmark = pytest.mark.contract

_FEVEREIRO = date(2027, 2, 28)
_PAGA = Subscription(T1, paid_through=date(2027, 2, 27), billing_day=31)


def test_l_su1_a_ausencia_e_uma_assinatura_em_teste(
    subscriptions: SubscriptionRepository,
) -> None:
    assert subscriptions.find_by_tenant(T1) == Subscription(T1)
    assert subscriptions.list_by_tenants([T1, T2]) == {T1: Subscription(T1), T2: Subscription(T2)}
    assert subscriptions.list_by_tenants([]) == {}


def test_l_su2_o_pagamento_e_a_assinatura_se_gravam_juntos(
    subscriptions: SubscriptionRepository,
) -> None:
    gravado = subscriptions.record_payment(T1, HOJE, settling(HOJE))
    lidos: list[tuple[Subscription, Payment | None]] = []

    def espia(subscription: Subscription, recorded: Payment | None) -> Settlement:
        lidos.append((subscription, recorded))
        return settling(HOJE)(subscription, recorded)

    repetido = subscriptions.record_payment(T1, HOJE, espia)

    assert (gravado.subscription, gravado.already_recorded) == (_PAGA, False)
    # O que `settle` recebe na segunda vez é o que a primeira gravou, campo a campo.
    assert lidos == [(_PAGA, gravado.payment)]
    assert (repetido.payment, repetido.already_recorded) == (gravado.payment, True)
    assert subscriptions.find_by_tenant(T1) == _PAGA


def test_l_su2_o_segundo_periodo_atualiza_a_mesma_assinatura(
    subscriptions: SubscriptionRepository,
) -> None:
    subscriptions.record_payment(T1, HOJE, settling(HOJE))
    subscriptions.record_payment(T1, _FEVEREIRO, settling(_FEVEREIRO, "35.50"))

    # 31 de janeiro, 28 de fevereiro, 31 de março: o dia da cobrança sobrevive ao mês curto.
    assert subscriptions.find_by_tenant(T1) == Subscription(
        T1, paid_through=date(2027, 3, 30), billing_day=31
    )


def test_l_su3_a_repeticao_e_a_recusa_nao_gravam(subscriptions: SubscriptionRepository) -> None:
    with pytest.raises(NotTheNextPeriodError):
        subscriptions.record_payment(T1, _FEVEREIRO, settling(_FEVEREIRO))
    assert subscriptions.find_by_tenant(T1) == Subscription(T1)

    subscriptions.record_payment(T1, HOJE, settling(HOJE))
    subscriptions.record_payment(T1, HOJE, settling(HOJE))
    with pytest.raises(PeriodAlreadyPaidError):
        subscriptions.record_payment(T1, HOJE, settling(HOJE, "21.00"))
    assert subscriptions.find_by_tenant(T1) == _PAGA


def test_l_su4_o_pagamento_de_um_nao_age_no_outro(subscriptions: SubscriptionRepository) -> None:
    subscriptions.record_payment(T1, HOJE, settling(HOJE))
    assert subscriptions.list_by_tenants([T2, T1]) == {T1: _PAGA, T2: Subscription(T2)}

    # O mesmo período, em outro restaurante, é outro pagamento.
    assert not subscriptions.record_payment(T2, HOJE, settling(HOJE)).already_recorded
    assert subscriptions.find_by_tenant(T1) == _PAGA


def test_o_cancelamento_e_o_teste_voltam_da_persistencia(
    subscriptions: SubscriptionRepository,
) -> None:
    """Os campos que o pagamento não preenche: só o fim do teste e o cancelamento."""
    teste = Subscription(T1, trial_ends_on=date(2027, 2, 14))

    def cancela(subscription: Subscription, recorded: Payment | None) -> Settlement:
        pago = settling(HOJE)(subscription, recorded)
        renovada = Subscription(
            T1,
            trial_ends_on=teste.trial_ends_on,
            paid_through=pago.subscription.paid_through,
            billing_day=pago.subscription.billing_day,
            cancelled_on=date(2027, 2, 28),
        )
        return Settlement(renovada, pago.payment, already_recorded=False)

    gravada = subscriptions.record_payment(T1, HOJE, cancela).subscription

    assert subscriptions.find_by_tenant(T1) == gravada
    assert (gravada.trial_ends_on, gravada.cancelled_on) == (date(2027, 2, 14), date(2027, 2, 28))
