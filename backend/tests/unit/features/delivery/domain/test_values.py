"""Os valores de delivery: telefone, cliente, valor a receber e o dia da unidade."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from restaurant_hub.features.delivery.domain.exceptions.errors import (
    DeliveryError,
    InvalidAmountDueError,
    InvalidCustomerError,
    InvalidPhoneError,
)
from restaurant_hub.features.delivery.domain.services.unit_day import day_bounds, day_of
from restaurant_hub.features.delivery.domain.value_objects.amount_due import AmountDue
from restaurant_hub.features.delivery.domain.value_objects.customer import (
    CUSTOMER_DATA_RETENTION,
    Customer,
)
from restaurant_hub.features.delivery.domain.value_objects.phone import Phone

pytestmark = pytest.mark.unit

_SAO_PAULO = ZoneInfo("America/Sao_Paulo")


@pytest.mark.parametrize("raw", ["32123456", "(11) 98888-7777", "+55 11 98888.7777", "1" * 15])
def test_telefone_e_guardado_como_veio(raw: str) -> None:
    assert Phone(raw).value == raw


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "1234567",
        "1" * 16,
        "11 9888a-7777",
        "1\x0012345678",
        "\u0661" * 9,
        "1" * 8 + " " * 23,
    ],
)
def test_telefone_invalido_e_recusado(raw: str) -> None:
    with pytest.raises(InvalidPhoneError):
        Phone(raw)


def test_o_cliente_e_guardado_como_veio_e_o_telefone_e_opcional() -> None:
    customer = Customer(" Ana ", "a" * 300)

    assert (customer.name, customer.address, customer.phone) == (" Ana ", "a" * 300, None)
    assert Customer("n" * 120, "Rua A").name == "n" * 120


@pytest.mark.parametrize("bad", ["", "  ", "A\x00", "\ud800", "x" * 301])
def test_nome_e_endereco_invalidos_sao_recusados(bad: str) -> None:
    with pytest.raises(InvalidCustomerError, match=r"^nome do cliente"):
        Customer(bad, "Rua A")
    with pytest.raises(InvalidCustomerError, match=r"^endereço do cliente"):
        Customer("Ana", bad)


def test_o_limite_do_nome_e_o_dele() -> None:
    with pytest.raises(InvalidCustomerError, match="120"):
        Customer("n" * 121, "Rua A")


@pytest.mark.parametrize(
    ("raw", "stored"),
    [("0", "0.00"), ("-0", "0.00"), ("45.9", "45.90"), ("1.000", "1.00"), ("99999999.99",) * 2],
)
def test_o_valor_fica_com_duas_casas(raw: str, stored: str) -> None:
    assert str(AmountDue(Decimal(raw)).value) == stored


@pytest.mark.parametrize(
    "raw", ["-0.01", "0.001", "100000000", "1E+999999", "1E-999999", "NaN", "sNaN", "Infinity"]
)
def test_valor_invalido_e_recusado(raw: str) -> None:
    with pytest.raises(InvalidAmountDueError):
        AmountDue(Decimal(raw))


def test_nem_erro_nem_repr_mostram_o_dado_do_cliente() -> None:
    """ADR 12.1.0002 — a mensagem e o `repr` podem acabar num log."""
    segredo = "Segredo"
    recusas = (
        lambda: Customer(segredo + "\x00", "Rua A"),
        lambda: Customer("Ana", segredo * 100),
        lambda: Phone(segredo),
    )
    for recusa in recusas:
        with pytest.raises(DeliveryError) as erro:
            recusa()
        assert segredo not in str(erro.value)

    customer = Customer(segredo, segredo, Phone("11 98888-7777"))
    assert repr(customer) == "Customer()"
    assert repr(customer.phone) == "Phone()"


def test_o_prazo_de_guarda_e_o_do_doc_de_dominio() -> None:
    assert timedelta(days=90) == CUSTOMER_DATA_RETENTION


def test_o_dia_e_o_do_relogio_da_unidade() -> None:
    quase_meia_noite = datetime(2026, 12, 29, 2, 59, 59, tzinfo=UTC)

    assert day_of(quase_meia_noite, _SAO_PAULO) == date(2026, 12, 28)
    assert day_of(quase_meia_noite + timedelta(seconds=1), _SAO_PAULO) == date(2026, 12, 29)
    assert day_bounds(date(2026, 12, 28), _SAO_PAULO) == (
        datetime(2026, 12, 28, 3, tzinfo=UTC),
        datetime(2026, 12, 29, 3, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("day", "hours"),
    [
        (date(2018, 11, 4), 23),  # começa à 01:00: a meia-noite não existiu
        (date(2018, 2, 17), 25),  # 23h às 24h aconteceu duas vezes
        (date(2018, 11, 3), 24),
    ],
)
def test_na_virada_do_horario_de_verao_os_dias_se_encostam(day: date, hours: int) -> None:
    start, end = day_bounds(day, _SAO_PAULO)

    assert end - start == timedelta(hours=hours)
    assert day_of(start, _SAO_PAULO) == day
    assert day_of(start - timedelta(microseconds=1), _SAO_PAULO) == day - timedelta(days=1)
    assert end == day_bounds(day + timedelta(days=1), _SAO_PAULO)[0]


@pytest.mark.parametrize(("day", "zone"), [(date.max, "UTC"), (date.min, "Asia/Tokyo")])
def test_a_ponta_do_calendario_estoura(day: date, zone: str) -> None:
    with pytest.raises(OverflowError):
        day_bounds(day, ZoneInfo(zone))
