"""As leis L-PP1 a L-PP6 do `PaymentProvider` (ADR 13.1.0003)."""

from collections.abc import Callable
from dataclasses import fields
from datetime import date
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.application.errors import CollectionNotFoundError
from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    Charge,
    ChargeStatus,
    CollectionRequest,
    Payer,
    PaymentMethod,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from tests.fakes.features.billing.in_memory_payment_provider import InMemoryPaymentProvider

pytestmark = pytest.mark.contract

_DEZ, _VINTE = Money(Decimal(10)), Money(Decimal(20))
_VENCE = date(2027, 1, 31)


def _pedido(tenant: str = "t1", metodo: PaymentMethod | None = None) -> CollectionRequest:
    pagador = Payer("Cantina Exemplo", "00000000000000", "financeiro@exemplo.com")
    return CollectionRequest(TenantId(tenant), pagador, _DEZ, _VENCE, metodo)


def _gerada(provider: InMemoryPaymentProvider, referencia: str) -> Charge:
    cobranca = provider.issue_next_charge(referencia)
    assert cobranca is not None
    return cobranca


@pytest.mark.parametrize("usado", list(PaymentMethod))
@pytest.mark.parametrize("fixado", [True, False], ids=["meio-pedido", "escolhido-na-pagina"])
def test_os_tres_meios_se_pagam_na_pagina_do_provedor(
    provider: InMemoryPaymentProvider, usado: PaymentMethod, fixado: bool
) -> None:
    referencia = provider.start_collection(_pedido(metodo=usado if fixado else None))
    cobranca = _gerada(provider, referencia)
    assert cobranca.payment_page_url.startswith("https://")
    assert (cobranca.status, cobranca.paid_on) == (ChargeStatus.OPEN, None)

    provider.pay(cobranca, usado, paid_on=date(2027, 1, 30))

    (paga,) = provider.list_charges(referencia)
    assert (paga.status, paga.paid_on) == (ChargeStatus.PAID, date(2027, 1, 30))


def test_l_pp1_uma_recorrencia_por_restaurante(provider: InMemoryPaymentProvider) -> None:
    primeira = provider.start_collection(_pedido())
    assert provider.start_collection(_pedido()) == primeira
    assert provider.start_collection(_pedido("t2")) != primeira
    provider.stop_collection(primeira)
    assert provider.start_collection(_pedido()) != primeira


def test_l_pp2_valor_novo_so_na_proxima_cobranca(provider: InMemoryPaymentProvider) -> None:
    referencia = provider.start_collection(_pedido())
    _gerada(provider, referencia)
    provider.change_amount(referencia, _VINTE)
    _gerada(provider, referencia)
    assert [c.amount for c in provider.list_charges(referencia)] == [_DEZ, _VINTE]


def test_l_pp3_encerrar_apaga_o_que_nao_foi_pago_e_mantem_o_pago(
    provider: InMemoryPaymentProvider,
) -> None:
    referencia = provider.start_collection(_pedido())
    paga, vencida, _ = (_gerada(provider, referencia) for _ in range(3))
    provider.pay(paga, PaymentMethod.PIX, paid_on=_VENCE)
    provider.expire(vencida)
    for _ in range(2):
        provider.stop_collection(referencia)
        assert [c.reference for c in provider.list_charges(referencia)] == [paga.reference]
    assert provider.issue_next_charge(referencia) is None


def test_l_pp5_a_referencia_e_estavel_do_vencimento_ao_estorno(
    provider: InMemoryPaymentProvider,
) -> None:
    referencia = provider.start_collection(_pedido())
    cobranca = _gerada(provider, referencia)
    acontecimentos: tuple[Callable[[], None], ...] = (
        lambda: provider.expire(cobranca),
        lambda: provider.pay(cobranca, PaymentMethod.CREDIT_CARD, paid_on=_VENCE),
        lambda: provider.refund(cobranca),
    )
    vistos = []
    for acontece in acontecimentos:
        acontece()
        (atual,) = provider.list_charges(referencia)
        assert atual.reference == cobranca.reference
        vistos.append(atual.status)
    assert vistos == [ChargeStatus.OVERDUE, ChargeStatus.PAID, ChargeStatus.REFUNDED]


def test_as_cobrancas_vem_por_vencimento_mensal(provider: InMemoryPaymentProvider) -> None:
    referencia = provider.start_collection(_pedido())
    for _ in range(3):
        _gerada(provider, referencia)
    vencimentos = [c.due_on for c in provider.list_charges(referencia)]
    assert vencimentos == [_VENCE, date(2027, 2, 28), date(2027, 3, 31)]


def test_l_pp6_referencia_desconhecida(provider: InMemoryPaymentProvider) -> None:
    for chamada in (
        lambda: provider.change_amount("nada", _DEZ),
        lambda: provider.stop_collection("nada"),
        lambda: provider.list_charges("nada"),
    ):
        with pytest.raises(CollectionNotFoundError, match="'nada'"):
            chamada()


def test_nenhum_tipo_do_port_leva_dado_de_cartao() -> None:
    """Lista fechada de propósito: campo novo passa por aqui e por quem revisa."""
    campos = {tipo.__name__: {f.name for f in fields(tipo)} for tipo in (Payer, CollectionRequest)}
    assert campos == {
        "Payer": {"name", "tax_id", "email"},
        "CollectionRequest": {"tenant_id", "payer", "amount", "first_due_on", "method"},
    }
    assert {f.name for f in fields(Charge)} == {
        "reference",
        "due_on",
        "amount",
        "status",
        "payment_page_url",
        "paid_on",
    }
