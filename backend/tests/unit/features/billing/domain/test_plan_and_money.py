"""Valor, plano e calendário da cobrança."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.domain.exceptions.errors import (
    InvalidMoneyError,
    InvalidPlanError,
    InvalidSubscriptionError,
)
from restaurant_hub.features.billing.domain.value_objects.billing_calendar import (
    BillingPeriod,
    billing_date,
)
from restaurant_hub.features.billing.domain.value_objects.money import MAX_AMOUNT, Money
from restaurant_hub.features.billing.domain.value_objects.plan import Plan

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("texto", ["1", "1.5", "0.01", str(MAX_AMOUNT)])
def test_o_valor_e_escrito_com_duas_casas(texto: str) -> None:
    valor = Money(Decimal(texto)).amount
    assert valor == Decimal(texto)
    assert str(valor).partition(".")[2] == str(valor)[-2:]


@pytest.mark.parametrize("texto", ["0", "-1", "0.001", "1.234", "10000000", "NaN", "Infinity"])
def test_valor_impossivel_e_recusado(texto: str) -> None:
    with pytest.raises(InvalidMoneyError):
        Money(Decimal(texto))


def test_o_valor_mensal_e_por_unidade_e_so_existe_com_preco() -> None:
    com_preco = Plan(Money(Decimal("2.50")), trial_days=14, overdue_grace_days=7)
    assert com_preco.monthly_amount(3) == Decimal("7.50")
    assert com_preco.monthly_amount(0) == Decimal(0)
    assert Plan(None, trial_days=14, overdue_grace_days=7).monthly_amount(3) is None


@pytest.mark.parametrize(("teste", "tolerancia"), [(0, 7), (14, -1)])
def test_plano_impossivel_e_recusado(teste: int, tolerancia: int) -> None:
    with pytest.raises(InvalidPlanError):
        Plan(None, trial_days=teste, overdue_grace_days=tolerancia)


def test_o_dia_da_cobranca_e_o_de_brasilia() -> None:
    assert billing_date(datetime(2027, 1, 11, 2, 59, tzinfo=UTC)) == date(2027, 1, 10)
    assert billing_date(datetime(2027, 1, 11, 3, 0, tzinfo=UTC)) == date(2027, 1, 11)
    with pytest.raises(InvalidSubscriptionError):
        billing_date(datetime(2027, 1, 11))


@pytest.mark.parametrize(
    ("inicio", "dia", "fim"),
    [
        (date(2027, 1, 31), 31, date(2027, 2, 27)),
        (date(2028, 1, 31), 31, date(2028, 2, 28)),
        (date(2027, 2, 28), 31, date(2027, 3, 30)),
        (date(2027, 12, 15), 15, date(2028, 1, 14)),
        (date(2027, 4, 1), 1, date(2027, 4, 30)),
    ],
)
def test_um_mes_vai_ate_a_vespera_do_dia_da_cobranca(inicio: date, dia: int, fim: date) -> None:
    assert BillingPeriod.month_from(inicio, dia) == BillingPeriod(inicio, fim)


def test_periodo_invertido_e_recusado() -> None:
    with pytest.raises(InvalidSubscriptionError):
        BillingPeriod(date(2027, 1, 2), date(2027, 1, 1))
