"""O adapter do Asaas contra um servidor falso em loopback (Stage 13.3).

O comportamento do port está nas leis (`tests/contract/features/billing/`). Aqui, o que é só do
adapter: o que vai no pedido, o que nunca vai, e o que cada falha da API vira.
"""

import json
import logging
import time
import traceback
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from restaurant_hub.features.billing.adapters.out.asaas import asaas_client
from restaurant_hub.features.billing.adapters.out.asaas.asaas_client import AsaasClient
from restaurant_hub.features.billing.adapters.out.asaas.asaas_payment_provider import (
    AsaasPaymentProvider,
)
from restaurant_hub.features.billing.application.errors import (
    ChargeRefusedError,
    PaymentProviderUnavailableError,
)
from restaurant_hub.features.billing.application.ports.out.payment_provider import (
    ChargeRequest,
    ChargeStatus,
    Payer,
)
from restaurant_hub.features.billing.domain.value_objects.identifiers import TenantId
from restaurant_hub.features.billing.domain.value_objects.money import Money
from restaurant_hub.features.billing.domain.value_objects.payment_method import PaymentMethod
from tests.fakes.features.billing.asaas_server import (
    API_KEY,
    AsaasState,
    ScriptedAnswer,
    asaas_server,
)

pytestmark = pytest.mark.integration

_T1 = TenantId("t1")
_PAGADOR = Payer("Cantina Exemplo", "24971563792", "financeiro@exemplo.com")
_PESSOAIS = ("Cantina Exemplo", "24971563792", "financeiro@exemplo.com")


@pytest.fixture
def asaas(monkeypatch: pytest.MonkeyPatch) -> Iterator[AsaasState]:
    with asaas_server(AsaasState()) as state:
        monkeypatch.setattr(asaas_client, "SANDBOX_URL", state.base_url)
        yield state


@pytest.fixture
def provider(asaas: AsaasState) -> AsaasPaymentProvider:
    return AsaasPaymentProvider(AsaasClient(API_KEY, read_timeout_seconds=1.0))


def _pedido(pagador: str, metodo: PaymentMethod = PaymentMethod.CREDIT_CARD) -> ChargeRequest:
    return ChargeRequest("ref-1", pagador, Money(Decimal("129.90")), date(2027, 1, 31), metodo)


def test_o_pedido_leva_so_o_documentado_e_nenhum_cartao(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    pagador = provider.register_payer(_T1, _PAGADOR)
    provider.issue_charge(_pedido(pagador))

    assert asaas.calls() == ["GET /customers", "POST /customers", "GET /payments", "POST /payments"]
    cadastro, cobranca = asaas.requests[1][3], asaas.requests[3][3]
    assert cadastro == {
        "name": "Cantina Exemplo",
        "cpfCnpj": "24971563792",
        "email": "financeiro@exemplo.com",
        "externalReference": "t1",
    }
    assert cobranca == {
        "customer": pagador,
        "billingType": "CREDIT_CARD",
        "value": 129.9,
        "dueDate": "2027-01-31",
        "description": "Assinatura mensal do Restaurant Hub",
        "externalReference": "ref-1",
    }
    # Dado pessoal na URL fica em log de proxy.
    assert not any(dado in str(query) for *_, query, _ in asaas.requests for dado in _PESSOAIS)
    assert {h["access_token"] for h in asaas.headers} == {API_KEY}
    assert {h["user-agent"] for h in asaas.headers} == {"restaurant-hub"}


def test_o_cartao_que_o_asaas_devolve_nao_entra(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    cobranca = provider.issue_charge(_pedido(provider.register_payer(_T1, _PAGADOR)))
    asaas.pay(cobranca.provider_reference, date(2027, 1, 30))
    paga = provider.find_charge(cobranca.provider_reference)

    assert paga is not None
    assert (paga.status, paga.paid_on) == (ChargeStatus.PAID, date(2027, 1, 30))
    assert "8829" not in repr(paga)
    assert "tok-do-cartao" not in repr(paga)


def test_o_contato_novo_atualiza_o_cadastro_e_o_igual_nao_escreve(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    pagador = provider.register_payer(_T1, _PAGADOR)
    asaas.requests.clear()
    provider.register_payer(_T1, _PAGADOR)
    assert asaas.calls() == ["GET /customers"]
    provider.register_payer(_T1, replace(_PAGADOR, email="novo@exemplo.com"))
    assert asaas.calls()[1:] == ["GET /customers", f"PUT /customers/{pagador}"]
    assert asaas.customers[pagador]["email"] == "novo@exemplo.com"


def test_a_removida_no_painel_nao_serve_a_mesma_referencia(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    primeira = provider.issue_charge(_pedido(provider.register_payer(_T1, _PAGADOR)))
    provider.cancel_charge(primeira.provider_reference)
    segunda = provider.issue_charge(_pedido("cus_000000000001"))
    assert segunda.provider_reference != primeira.provider_reference


def test_entre_duas_com_a_referencia_a_paga_vence(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    primeira = provider.issue_charge(_pedido(provider.register_payer(_T1, _PAGADOR)))
    asaas.payments["pay_dupla"] = {
        **asaas.payments[primeira.provider_reference],
        "id": "pay_dupla",
        "status": "RECEIVED",
    }
    assert provider.issue_charge(_pedido("cus_1")).provider_reference == "pay_dupla"


def test_a_listagem_que_ignora_o_filtro_nao_mistura_restaurantes(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    alheio = {"id": "cus_x", "cpfCnpj": "24971563792", "externalReference": "t2"}
    asaas.scripted.append(ScriptedAnswer(body=json.dumps({"data": [alheio]}).encode()))
    assert provider.register_payer(_T1, _PAGADOR) != "cus_x"


def test_a_cobranca_sem_a_nossa_referencia_nao_e_nossa(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    asaas.payments["pay_x"] = {"id": "pay_x", "status": "RECEIVED", "value": 1}
    assert provider.find_charge("pay_x") is None


@pytest.mark.parametrize(
    "hostil", ["", "../customers", "pay_1?x=1", "pay_1%2F..", "a/b", "pay 1", "é", "x" * 65]
)
def test_o_id_hostil_nao_chega_a_url(
    asaas: AsaasState, provider: AsaasPaymentProvider, hostil: str
) -> None:
    assert provider.find_charge(hostil) is None
    assert asaas.requests == []


@pytest.mark.parametrize(
    "resposta",
    [
        ScriptedAnswer(400, b"{}"),
        ScriptedAnswer(401),
        ScriptedAnswer(403),
        ScriptedAnswer(429),
        ScriptedAnswer(500, b"erro"),
        ScriptedAnswer(200, b"<html>"),
        ScriptedAnswer(200, b"[]"),
        pytest.param(ScriptedAnswer(200, b"[" * 100_000), id="aninhado"),
        ScriptedAnswer(200, b"{", {"Content-Length": "50"}),
        ScriptedAnswer(200, b'{"id":"pay_1","externalReference":"r","value":1}'),
        ScriptedAnswer(200, b'{"id":"pay_1","externalReference":"r","value":NaN}'),
        ScriptedAnswer(
            200, b'{"id":"pay_1","externalReference":"r","value":true,"dueDate":"2027-01-31"}'
        ),
        ScriptedAnswer(
            200, b'{"id":"pay_1","externalReference":"r","value":"9","dueDate":"2027-01-31"}'
        ),
        ScriptedAnswer(200, b"{}", delay_seconds=1.5),
    ],
)
def test_o_que_nao_se_entende_e_indisponivel_nunca_um_palpite(
    asaas: AsaasState, provider: AsaasPaymentProvider, resposta: ScriptedAnswer
) -> None:
    asaas.scripted.append(resposta)
    with pytest.raises(PaymentProviderUnavailableError):
        provider.find_charge("pay_1")
    assert len(asaas.requests) == 1  # sem repetir


def test_a_resposta_gigante_para_no_teto(asaas: AsaasState, provider: AsaasPaymentProvider) -> None:
    asaas.scripted.append(ScriptedAnswer(body=b" " * (3 * 1024 * 1024)))
    with pytest.raises(PaymentProviderUnavailableError):
        provider.find_charge("pay_1")


def test_o_redirecionamento_nao_leva_a_chave(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    with asaas_server(AsaasState()) as outro:
        asaas.scripted.append(
            ScriptedAnswer(302, headers={"Location": f"{outro.base_url}/payments/pay_1"})
        )
        with pytest.raises(PaymentProviderUnavailableError):
            provider.find_charge("pay_1")
        assert outro.requests == []


def test_a_recusa_leva_so_o_codigo_para_o_log(
    asaas: AsaasState, provider: AsaasPaymentProvider, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(ChargeRefusedError):
        provider.issue_charge(_pedido("cus_inexistente"))
    assert "invalid_customer" in caplog.text
    assert not any(dado in caplog.text for dado in _PESSOAIS)


def test_cancelar_a_que_acabou_de_ser_paga_nao_e_recusa_do_pagador(
    asaas: AsaasState, provider: AsaasPaymentProvider
) -> None:
    cobranca = provider.issue_charge(_pedido(provider.register_payer(_T1, _PAGADOR)))
    asaas.pay(cobranca.provider_reference)
    with pytest.raises(PaymentProviderUnavailableError):
        provider.cancel_charge(cobranca.provider_reference)


@pytest.mark.parametrize("resposta", [ScriptedAnswer(401), ScriptedAnswer(400, b"{}"), None])
def test_nem_a_chave_nem_dado_pessoal_saem_na_falha(
    monkeypatch: pytest.MonkeyPatch,
    asaas: AsaasState,
    caplog: pytest.LogCaptureFixture,
    resposta: ScriptedAnswer | None,
) -> None:
    if resposta is None:
        monkeypatch.setattr(asaas_client, "SANDBOX_URL", "http://127.0.0.1:1")
    else:
        asaas.scripted.append(resposta)
    cliente = AsaasClient(API_KEY, write_timeout_seconds=3.0)
    with caplog.at_level(logging.DEBUG), pytest.raises(Exception) as erro:
        cliente.send("POST", "/customers", {"name": _PAGADOR.name, "cpfCnpj": _PAGADOR.tax_id})
    assert (erro.value.__cause__, erro.value.__context__) == (None, None)
    # Sem as linhas de código do teste, que citam os nomes.
    visto = caplog.text + "".join(traceback.format_exception_only(erro.value)) + repr(cliente)
    assert not any(segredo in visto for segredo in (API_KEY, *_PESSOAIS))


def test_o_endereco_sai_da_chave() -> None:
    assert AsaasClient("$aact_prod_x")._base_url == "https://api.asaas.com/v3"
    assert AsaasClient("$aact_hmlg_x")._base_url == "https://api-sandbox.asaas.com/v3"


@pytest.mark.parametrize("chave", ["", "x", "$aact_prod_a\r\nX: 1", "$aact_prod_ç", "aact_prod_x"])
def test_a_chave_fora_da_forma_impede_o_boot_sem_aparecer(chave: str) -> None:
    with pytest.raises(ValueError, match="forma documentada") as erro:
        AsaasClient(chave)
    assert len(chave) <= 1 or chave not in str(erro.value)


def test_a_conferencia_do_aviso_desiste_antes_do_prazo_do_asaas() -> None:
    """O Asaas dá o aviso por perdido em 10 s; os prazos de fábrica têm de caber nisso."""
    prazo_do_asaas = 10.0
    assert AsaasClient(API_KEY)._read_timeout < prazo_do_asaas / 2


def test_o_gotejamento_nao_segura_alem_do_prazo(
    asaas: AsaasState, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cada `read` chega a tempo, e o total estoura: vale o prazo total."""
    comeco = time.monotonic()

    class Goteja:
        def read1(self, _: int) -> bytes:
            time.sleep(0.05)
            return b" "

    with pytest.raises(TimeoutError):
        asaas_client._read(Goteja(), comeco + 0.3)
    assert time.monotonic() - comeco < 1.0
