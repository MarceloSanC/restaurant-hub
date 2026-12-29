"""A assinatura: estado por data, próximo período, pagamento e cancelamento."""

from dataclasses import fields
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.domain.entities.payment import Payment, Receipt
from restaurant_hub.features.billing.domain.entities.subscription import (
    Subscription,
    SubscriptionStatus,
)
from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidIdentifierError,
    InvalidReceiptError,
    InvalidSubscriptionError,
    NotTheNextPeriodError,
    PeriodAlreadyPaidError,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import BillingPeriod
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money

pytestmark = pytest.mark.unit

T1 = TenantId("t1")
GRACE = 7
HOJE = date(2027, 1, 10)


def _recibo(valor: str = "10.00", em: date = HOJE, por: str = "admin-1") -> Receipt:
    return Receipt(Money(Decimal(valor)), em, por, datetime(2027, 1, 10, 15, tzinfo=UTC))


def _paga(ate: date, dia: int = 10, **campos: date) -> Subscription:
    return Subscription(T1, paid_through=ate, billing_day=dia, **campos)


# --- só consulta (ADR 13.4.0001) ---------------------------------------------


def test_so_suspensa_e_cancelada_ficam_so_com_a_consulta() -> None:
    assert {estado for estado in SubscriptionStatus if estado.is_read_only} == {
        SubscriptionStatus.SUSPENDED,
        SubscriptionStatus.CANCELLED,
    }


@pytest.mark.parametrize(
    ("assinatura", "dia", "esperado"),
    [
        (Subscription(T1), HOJE, None),
        (_paga(HOJE), HOJE, None),
        (_paga(HOJE), date(2027, 1, 11), date(2027, 1, 18)),
        (_paga(HOJE), date(2027, 1, 17), date(2027, 1, 18)),
        (_paga(HOJE), date(2027, 1, 18), None),
        (_paga(HOJE, cancelled_on=date(2027, 1, 11)), HOJE, date(2027, 1, 11)),
        (_paga(HOJE, cancelled_on=date(2027, 1, 14)), date(2027, 1, 12), date(2027, 1, 14)),
        (_paga(HOJE, cancelled_on=date(2027, 3, 1)), date(2027, 1, 12), date(2027, 1, 18)),
        (_paga(HOJE, cancelled_on=date(2027, 1, 11)), date(2027, 1, 11), None),
    ],
)
def test_o_dia_em_que_passa_a_so_consulta(
    assinatura: Subscription, dia: date, esperado: date | None
) -> None:
    assert assinatura.read_only_from(dia, grace_days=GRACE) == esperado


# --- estado ------------------------------------------------------------------


def test_sem_nada_gravado_o_restaurante_esta_em_teste_sem_prazo() -> None:
    assinatura = Subscription(T1)
    for dia in (HOJE, HOJE + timedelta(days=5000)):
        assert assinatura.status(dia, grace_days=GRACE) is SubscriptionStatus.TRIAL
        assert assinatura.suspends_on(dia, grace_days=GRACE) is None


@pytest.mark.parametrize(
    ("dia", "estado"),
    [
        (date(2027, 1, 10), SubscriptionStatus.TRIAL),
        (date(2027, 1, 24), SubscriptionStatus.TRIAL),
        (date(2027, 1, 25), SubscriptionStatus.OVERDUE),
        (date(2027, 1, 31), SubscriptionStatus.OVERDUE),
        (date(2027, 2, 1), SubscriptionStatus.SUSPENDED),
    ],
)
def test_o_teste_vence_e_a_tolerancia_acaba_so_pela_data(
    dia: date, estado: SubscriptionStatus
) -> None:
    assinatura = Subscription.start_trial(T1, today=HOJE, trial_days=14)
    assert assinatura.trial_ends_on == date(2027, 1, 24)
    assert assinatura.status(dia, grace_days=GRACE) is estado


@pytest.mark.parametrize(
    ("dia", "estado", "suspende_em"),
    [
        (date(2027, 1, 31), SubscriptionStatus.ACTIVE, None),
        (date(2027, 2, 1), SubscriptionStatus.OVERDUE, date(2027, 2, 8)),
        (date(2027, 2, 7), SubscriptionStatus.OVERDUE, date(2027, 2, 8)),
        (date(2027, 2, 8), SubscriptionStatus.SUSPENDED, None),
    ],
)
def test_a_paga_vence_depois_do_ultimo_dia_pago(
    dia: date, estado: SubscriptionStatus, suspende_em: date | None
) -> None:
    assinatura = _paga(date(2027, 1, 31), dia=1)
    assert assinatura.status(dia, grace_days=GRACE) is estado
    assert assinatura.suspends_on(dia, grace_days=GRACE) == suspende_em


def test_sem_tolerancia_vencer_ja_e_suspender() -> None:
    assinatura = _paga(date(2027, 1, 31), dia=1)
    assert assinatura.status(date(2027, 2, 1), grace_days=0) is SubscriptionStatus.SUSPENDED


def test_quem_paga_durante_o_teste_ja_e_ativo() -> None:
    assinatura = _paga(date(2027, 2, 24), dia=25, trial_ends_on=date(2027, 1, 24))
    assert assinatura.status(HOJE, grace_days=GRACE) is SubscriptionStatus.ACTIVE


# --- próximo período ----------------------------------------------------------


@pytest.mark.parametrize(
    ("assinatura", "inicio", "fim"),
    [
        (Subscription(T1), date(2027, 1, 10), date(2027, 2, 9)),
        (Subscription(T1, trial_ends_on=date(2027, 1, 24)), date(2027, 1, 25), date(2027, 2, 24)),
        # Em atraso, continua do vencimento: pagar atrasado não o desloca.
        (_paga(date(2027, 1, 3), dia=4), date(2027, 1, 4), date(2027, 2, 3)),
        # Suspensa, recomeça hoje: o tempo suspenso não é cobrado.
        (_paga(date(2027, 1, 2), dia=3), date(2027, 1, 10), date(2027, 2, 9)),
        (_paga(date(2027, 2, 27), dia=31), date(2027, 2, 28), date(2027, 3, 30)),
    ],
    ids=["sem-prazo", "em-teste", "em-atraso", "suspensa", "adiantado"],
)
def test_o_proximo_periodo(assinatura: Subscription, inicio: date, fim: date) -> None:
    assert assinatura.next_period(HOJE, grace_days=GRACE) == BillingPeriod(inicio, fim)


def test_o_dia_31_volta_depois_de_fevereiro_e_os_periodos_se_encostam() -> None:
    assinatura, hoje = Subscription(T1), date(2027, 1, 31)
    inicios = []
    for _ in range(13):
        periodo = assinatura.next_period(hoje, grace_days=GRACE)
        if assinatura.paid_through is not None:
            assert periodo.starts_on == assinatura.paid_through + timedelta(days=1)
        inicios.append(periodo.starts_on.isoformat())
        assinatura = assinatura.settle(
            periodo.starts_on,
            _recibo(em=hoje),
            recorded=None,
            today=hoje,
            grace_days=GRACE,
        ).subscription
    assert inicios[:5] == ["2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30", "2027-05-31"]
    assert inicios[-2:] == ["2027-12-31", "2028-01-31"]


# --- pagamento ----------------------------------------------------------------


def test_pagar_ativa_e_estende_um_periodo() -> None:
    resultado = Subscription(T1).settle(
        HOJE, _recibo(), recorded=None, today=HOJE, grace_days=GRACE
    )
    assert resultado.already_recorded is False
    assert resultado.payment == Payment(T1, BillingPeriod(HOJE, date(2027, 2, 9)), _recibo())
    assert resultado.subscription == _paga(date(2027, 2, 9), dia=10)


def test_o_mesmo_pagamento_de_novo_nao_estende() -> None:
    primeiro = Subscription(T1).settle(HOJE, _recibo(), recorded=None, today=HOJE, grace_days=GRACE)
    # Outra pessoa, outra hora, e já vencido: continua sendo o mesmo recebimento.
    segundo = primeiro.subscription.settle(
        HOJE,
        _recibo(por="admin-2"),
        recorded=primeiro.payment,
        today=date(2027, 6, 1),
        grace_days=GRACE,
    )
    assert segundo.already_recorded is True
    assert segundo.subscription is primeiro.subscription
    assert segundo.payment is primeiro.payment


@pytest.mark.parametrize("outro", [_recibo("11.00"), _recibo(em=date(2027, 1, 9))])
def test_periodo_pago_com_outro_recebimento_e_recusado(outro: Receipt) -> None:
    primeiro = Subscription(T1).settle(HOJE, _recibo(), recorded=None, today=HOJE, grace_days=GRACE)
    with pytest.raises(PeriodAlreadyPaidError, match="2027-01-10"):
        primeiro.subscription.settle(
            HOJE, outro, recorded=primeiro.payment, today=HOJE, grace_days=GRACE
        )


@pytest.mark.parametrize("inicio", [date(2027, 1, 9), date(2027, 1, 11), date(2027, 2, 10)])
def test_so_se_paga_o_proximo_periodo(inicio: date) -> None:
    with pytest.raises(NotTheNextPeriodError) as excinfo:
        Subscription(T1).settle(inicio, _recibo(), recorded=None, today=HOJE, grace_days=GRACE)
    assert excinfo.value.expected == HOJE
    assert inicio.isoformat() in str(excinfo.value)


def test_recebimento_no_futuro_e_recusado() -> None:
    with pytest.raises(InvalidReceiptError):
        Subscription(T1).settle(
            HOJE, _recibo(em=date(2027, 1, 11)), recorded=None, today=HOJE, grace_days=GRACE
        )


# --- cancelamento ---------------------------------------------------------------


def test_cancelar_vale_do_fim_do_que_ja_foi_pago() -> None:
    cancelada = _paga(date(2027, 1, 31), dia=1).cancel(HOJE)
    assert cancelada.cancelled_on == date(2027, 2, 1)
    ultimo, depois = date(2027, 1, 31), date(2027, 2, 1)
    assert cancelada.status(ultimo, grace_days=GRACE) is SubscriptionStatus.ACTIVE
    assert cancelada.status(depois, grace_days=GRACE) is SubscriptionStatus.CANCELLED
    assert cancelada.suspends_on(depois, grace_days=GRACE) is None


@pytest.mark.parametrize("assinatura", [Subscription(T1), _paga(date(2027, 1, 9))])
def test_cancelar_sem_nada_coberto_vale_hoje(assinatura: Subscription) -> None:
    cancelada = assinatura.cancel(HOJE)
    assert cancelada.cancelled_on == HOJE
    assert cancelada.cancel(HOJE + timedelta(days=9)) is cancelada


def test_cancelar_no_ultimo_dia_coberto_vale_amanha() -> None:
    assert _paga(HOJE).cancel(HOJE).cancelled_on == date(2027, 1, 11)


def test_pagar_desfaz_o_cancelamento() -> None:
    cancelada = Subscription(T1).cancel(HOJE)
    paga = cancelada.settle(HOJE, _recibo(), recorded=None, today=HOJE, grace_days=GRACE)
    assert paga.subscription.cancelled_on is None
    assert paga.subscription.status(HOJE, grace_days=GRACE) is SubscriptionStatus.ACTIVE


# --- invariantes -----------------------------------------------------------------


def test_restaurante_vazio_e_recusado() -> None:
    with pytest.raises(InvalidIdentifierError):
        Subscription(TenantId("  "))


@pytest.mark.parametrize(("pago_ate", "dia"), [(HOJE, None), (None, 10), (HOJE, 0), (HOJE, 32)])
def test_pagamento_e_dia_da_cobranca_andam_juntos(pago_ate: date | None, dia: int | None) -> None:
    with pytest.raises(InvalidSubscriptionError):
        Subscription(T1, paid_through=pago_ate, billing_day=dia)


def test_o_recibo_exige_autor_e_fuso() -> None:
    with pytest.raises(InvalidIdentifierError):
        _recibo(por=" ")
    with pytest.raises(InvalidReceiptError):
        Receipt(Money(Decimal(1)), HOJE, "a", datetime(2027, 1, 10))


def test_nenhum_campo_do_modelo_guarda_dado_de_cartao() -> None:
    """Lista fechada de propósito: campo novo passa por aqui e por quem revisa."""
    assert {f.name for f in fields(Receipt)} == {
        "amount",
        "received_on",
        "recorded_by",
        "recorded_at",
    }
    assert {f.name for f in fields(Payment)} == {"tenant_id", "period", "receipt"}
    assert {f.name for f in fields(Subscription)} == {
        "tenant_id",
        "trial_ends_on",
        "paid_through",
        "billing_day",
        "cancelled_on",
    }
