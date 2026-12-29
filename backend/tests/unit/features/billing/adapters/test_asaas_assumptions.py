"""As suposições sobre o Asaas (Stage 13.3): cada uma espera um item de `subscription.md` §7."""

from datetime import date
from typing import Any

import pytest

from restaurant_hub.features.billing.adapters.out.asaas.assumptions import (
    charge_status,
    paid_on,
    payment_page,
)
from restaurant_hub.features.billing.application.ports.out.payment_provider import ChargeStatus

pytestmark = pytest.mark.unit

# Os da referência da API ("Recuperar uma única cobrança"), lida em 2026-12-28.
_PAGOS = {"CONFIRMED", "RECEIVED", "RECEIVED_IN_CASH", "DUNNING_RECEIVED"}
_NAO_PAGOS = {
    "PENDING",
    "OVERDUE",
    "REFUNDED",
    "REFUND_REQUESTED",
    "REFUND_IN_PROGRESS",
    "CHARGEBACK_REQUESTED",
    "CHARGEBACK_DISPUTE",
    "AWAITING_CHARGEBACK_REVERSAL",
    "DUNNING_REQUESTED",
    "AWAITING_RISK_ANALYSIS",
}


def test_p2_so_quatro_status_sao_pagamento(caplog: pytest.LogCaptureFixture) -> None:
    lidos = {status: charge_status({"status": status}) for status in _PAGOS | _NAO_PAGOS}
    assert {status for status, lido in lidos.items() if lido is ChargeStatus.PAID} == _PAGOS
    assert caplog.text == ""


@pytest.mark.parametrize("status", ["NOVO", "confirmed", "", None, 1, ["RECEIVED"]])
def test_p2_o_desconhecido_nao_e_pago_e_avisa(
    caplog: pytest.LogCaptureFixture, status: object
) -> None:
    assert charge_status({"status": status}) is ChargeStatus.OPEN
    assert "status desconhecido" in caplog.text


def test_p2_a_removida_e_cancelada_seja_qual_for_o_status() -> None:
    assert charge_status({"status": "PENDING", "deleted": True}) is ChargeStatus.CANCELLED


@pytest.mark.parametrize(
    ("cobranca", "esperado"),
    [
        ({"clientPaymentDate": "2027-01-10", "paymentDate": "2027-02-10"}, date(2027, 1, 10)),
        ({"confirmedDate": "2027-01-11", "paymentDate": "2027-02-10"}, date(2027, 1, 11)),
        ({"clientPaymentDate": None, "paymentDate": "2027-02-10"}, date(2027, 2, 10)),
        ({"clientPaymentDate": "ontem", "confirmedDate": "2027-01-11"}, date(2027, 1, 11)),
        ({"clientPaymentDate": 5}, None),
        ({}, None),
    ],
)
def test_p3_o_dia_em_que_o_cliente_pagou(cobranca: dict[str, Any], esperado: date | None) -> None:
    assert paid_on(cobranca) == esperado


@pytest.mark.parametrize(
    ("url", "vale"),
    [
        ("https://www.asaas.com/i/080225913252", True),
        ("https://sandbox.asaas.com/i/1", True),
        ("https://asaas.com/i/1", True),
        ("http://www.asaas.com/i/1", False),
        ("https://asaas.com.evil.example/i/1", False),
        ("https://evilasaas.com/i/1", False),
        ("https://www.asaas.com@evil.example/i/1", False),
        ("https://evil@www.asaas.com/i/1", False),
        ("https://www.asaas.com/i/1\n", False),
        ("https://[asaas.com/i/1", False),
        ("javascript:alert(1)//www.asaas.com", False),
        (None, False),
        (5, False),
    ],
)
def test_p4_a_tela_so_manda_o_dono_para_o_asaas(url: object, vale: bool) -> None:
    assert payment_page({"invoiceUrl": url}) == (url if vale else None)
