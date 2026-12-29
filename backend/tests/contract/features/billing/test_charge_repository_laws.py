"""As leis L-CH1 a L-CH5 do `ChargeRepository`, no fake e no Postgres (ADR 13.3.0001)."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.application.errors import ChargeInProgressError
from restaurant_hub.features.billing.application.ports.out.charge_repository import (
    ChargeSettlement,
)
from restaurant_hub.features.billing.domain.entities.charge import SubscriptionCharge
from restaurant_hub.features.billing.domain.entities.subscription import (
    Settlement,
    Subscription,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod
from tests.contract.features.billing.conftest import ChargesSetup
from tests.contract.features.billing.support import HOJE, T1, T2, settling

pytestmark = pytest.mark.contract

_AGORA = datetime(2027, 1, 31, 15, 30, tzinfo=UTC)


def _cobranca(referencia: str = "ref-1", tenant: TenantId = T1) -> SubscriptionCharge:
    return SubscriptionCharge(
        reference=referencia,
        tenant_id=tenant,
        requested_by="dono-1",
        payer_reference="payer-1",
        method=PaymentMethod.BOLETO,
        amount=Money(Decimal("20.00")),
        due_on=date(2027, 2, 1),
        created_at=_AGORA,
    )


def _decide(subscription: Subscription) -> Settlement:
    """Paga o próximo período, como o use case."""
    return settling(subscription.next_period(HOJE, grace_days=7).starts_on)(subscription, None)


def _nunca(_: Subscription) -> Settlement:
    raise AssertionError("não era para decidir")


def test_l_ch1_a_pendente_volta_inteira_ate_ser_encerrada(store: ChargesSetup) -> None:
    charges = store.charges
    assert charges.find_pending(T1) is None
    charges.add(_cobranca())
    assert charges.find_pending(T1) == _cobranca()
    assert charges.find_pending(T2) is None

    charges.attach_provider_reference("ref-1", "pay-1")
    pendente = charges.find_pending(T1)
    assert pendente is not None
    assert pendente.provider_reference == "pay-1"

    for _ in range(2):
        charges.close("ref-1", _AGORA)
        assert charges.find_pending(T1) is None
    charges.add(_cobranca("ref-2"))


def test_l_ch1_a_segunda_pendente_e_recusada(store: ChargesSetup) -> None:
    store.charges.add(_cobranca())
    store.charges.add(_cobranca("ref-2", T2))
    with pytest.raises(Exception, match=r"pendente|uq_subscription_charges_one_pending"):
        store.charges.add(_cobranca("ref-3"))


def test_l_ch2_um_pedido_por_vez_por_restaurante(store: ChargesSetup) -> None:
    charges = store.charges
    with charges.issuing(T1):
        with pytest.raises(ChargeInProgressError), charges.issuing(T1):
            pytest.fail("entrou")
        with charges.issuing(T2):
            pass
    with pytest.raises(RuntimeError, match="no meio"), charges.issuing(T1):
        raise RuntimeError("no meio")
    with charges.issuing(T1):
        pass


def test_l_ch3_a_mesma_cobranca_paga_uma_vez(store: ChargesSetup) -> None:
    store.charges.add(_cobranca())

    assert store.charges.settle("ref-1", "pay-1", _decide) is ChargeSettlement.SETTLED
    paga = store.subscriptions.find_by_tenant(T1)
    assert paga.paid_through == date(2027, 2, 27)
    assert store.charges.find_pending(T1) is None

    assert store.charges.settle("ref-1", "pay-1", _nunca) is ChargeSettlement.ALREADY_SETTLED
    assert store.charges.settle("ref-1", "pay-2", _nunca) is ChargeSettlement.PAID_TWICE
    assert store.subscriptions.find_by_tenant(T1) == paga
    assert store.subscriptions.find_by_tenant(T2) == Subscription(T2)


def test_l_ch3_se_a_decisao_levanta_nada_se_grava(store: ChargesSetup) -> None:
    store.charges.add(_cobranca())
    with pytest.raises(AssertionError):
        store.charges.settle("ref-1", "pay-1", _nunca)
    assert store.charges.find_pending(T1) == _cobranca()
    assert store.subscriptions.find_by_tenant(T1) == Subscription(T1)


def test_l_ch4_a_referencia_que_nao_gravamos_nao_paga(store: ChargesSetup) -> None:
    assert store.charges.settle("t1", "pay-1", _nunca) is ChargeSettlement.UNKNOWN_CHARGE


def test_l_ch5_a_encerrada_ainda_paga_o_periodo_seguinte(store: ChargesSetup) -> None:
    store.charges.add(_cobranca())
    store.charges.close("ref-1", _AGORA)
    store.charges.add(_cobranca("ref-2"))

    assert store.charges.settle("ref-2", "pay-2", _decide) is ChargeSettlement.SETTLED
    assert store.charges.settle("ref-1", "pay-1", _decide) is ChargeSettlement.SETTLED

    assert store.subscriptions.find_by_tenant(T1).paid_through == date(2027, 3, 30)
