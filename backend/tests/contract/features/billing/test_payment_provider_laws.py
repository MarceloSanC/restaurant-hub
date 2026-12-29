"""As leis L-PP1 a L-PP5 do `PaymentProvider` (ADR 13.3.0001), no fake e no adapter do Asaas."""

from dataclasses import fields, replace
from datetime import date
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    Charge,
    ChargeRequest,
    ChargeStatus,
    Payer,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod
from tests.contract.features.billing.conftest import ProviderSetup
from tests.contract.features.billing.support import T1, T2

pytestmark = pytest.mark.contract

_VENCE = date(2027, 1, 31)
_PAGADOR = Payer("Cantina Exemplo", "00000000000191", "financeiro@exemplo.com")


def _cobra(
    provider: ProviderSetup,
    referencia: str = "ref-1",
    metodo: PaymentMethod = PaymentMethod.PIX,
    tenant: TenantId = T1,
) -> Charge:
    pagador = provider.port.register_payer(tenant, _PAGADOR)
    return provider.port.issue_charge(
        ChargeRequest(referencia, pagador, Money(Decimal("129.90")), _VENCE, metodo)
    )


def _agora(provider: ProviderSetup, cobranca: Charge) -> Charge | None:
    return provider.port.find_charge(cobranca.provider_reference)


@pytest.mark.parametrize("metodo", list(PaymentMethod))
def test_os_tres_meios_nascem_em_aberto_com_a_pagina_do_provedor(
    provider: ProviderSetup, metodo: PaymentMethod
) -> None:
    cobranca = _cobra(provider, metodo=metodo)

    assert cobranca.payment_page_url is not None
    assert cobranca.payment_page_url.startswith("https://")
    assert (cobranca.reference, cobranca.status) == ("ref-1", ChargeStatus.OPEN)
    assert (cobranca.amount, cobranca.due_on) == (Money(Decimal("129.90")), _VENCE)
    assert cobranca.paid_on is None
    assert _agora(provider, cobranca) == cobranca


def test_l_pp1_a_mesma_referencia_nao_cobra_duas_vezes(provider: ProviderSetup) -> None:
    primeira = _cobra(provider)

    assert _cobra(provider) == primeira
    assert _cobra(provider, "ref-2").provider_reference != primeira.provider_reference

    provider.payer_side.pay(primeira.provider_reference, _VENCE)
    paga = _cobra(provider)
    assert (paga.provider_reference, paga.status) == (
        primeira.provider_reference,
        ChargeStatus.PAID,
    )


def test_l_pp2_um_pagador_por_restaurante_e_documento(provider: ProviderSetup) -> None:
    registra = provider.port.register_payer
    primeiro = registra(T1, _PAGADOR)

    assert registra(T1, replace(_PAGADOR, name="Outro Nome", email="novo@exemplo.com")) == primeiro
    assert registra(T1, replace(_PAGADOR, tax_id="24971563792")) != primeiro
    assert registra(T2, _PAGADOR) != primeiro


def test_l_pp3_cancelar_tira_de_circulacao_e_se_repete(provider: ProviderSetup) -> None:
    cobranca = _cobra(provider)
    for _ in range(2):
        provider.port.cancel_charge(cobranca.provider_reference)
        atual = _agora(provider, cobranca)
        assert atual is None or atual.status is ChargeStatus.CANCELLED
    provider.port.cancel_charge("nada")


def test_l_pp3_cancelar_a_vencida(provider: ProviderSetup) -> None:
    cobranca = _cobra(provider)
    provider.payer_side.expire(cobranca.provider_reference)
    provider.port.cancel_charge(cobranca.provider_reference)
    atual = _agora(provider, cobranca)
    assert atual is None or atual.status is ChargeStatus.CANCELLED


def test_l_pp4_e_l_pp5_o_estado_e_o_de_agora_com_a_mesma_identidade(
    provider: ProviderSetup,
) -> None:
    cobranca = _cobra(provider)
    ref = cobranca.provider_reference
    vistos: list[tuple[ChargeStatus, date | None]] = []

    def olha() -> None:
        atual = _agora(provider, cobranca)
        assert atual is not None
        assert (atual.reference, atual.provider_reference) == ("ref-1", ref)
        vistos.append((atual.status, atual.paid_on))

    provider.payer_side.expire(ref)
    olha()
    provider.payer_side.pay(ref, date(2027, 2, 3))
    olha()
    provider.payer_side.refund(ref)
    olha()

    assert [status for status, _ in vistos] == [
        ChargeStatus.OVERDUE,
        ChargeStatus.PAID,
        ChargeStatus.REFUNDED,
    ]
    assert vistos[1][1] == date(2027, 2, 3)


def test_l_pp5_a_desconhecida_e_none(provider: ProviderSetup) -> None:
    assert provider.port.find_charge("pay_nada") is None


def test_nenhum_tipo_do_port_leva_dado_de_cartao() -> None:
    """Lista fechada de propósito: campo novo passa por aqui e por quem revisa."""
    campos = {t.__name__: {f.name for f in fields(t)} for t in (Payer, ChargeRequest, Charge)}
    assert campos == {
        "Payer": {"name", "tax_id", "email"},
        "ChargeRequest": {"reference", "payer_reference", "amount", "due_on", "method"},
        "Charge": {
            "reference",
            "provider_reference",
            "status",
            "amount",
            "due_on",
            "payment_page_url",
            "paid_on",
        },
    }
