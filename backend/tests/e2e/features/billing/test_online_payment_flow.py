"""A cobrança pelo provedor pela API, com o app real, o Postgres e um Asaas falso em loopback.

O aceite da issue #369: nenhum dado de cartão se guarda, aviso repetido, forjado ou de outro
restaurante não muda assinatura, e a credencial não aparece em log nem em resposta. Sem a
credencial, a rota do aviso não existe.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import Engine, text

from restaurant_hub.features.billing.adapters.out.asaas import asaas_client
from restaurant_hub.shared.infrastructure.config.settings import Settings
from restaurant_hub.shared.infrastructure.http.app import create_app
from tests.conftest import truncar_tudo
from tests.e2e.features.staff.conftest import ADMIN_EMAIL, API, Cenario, auth, fazer_login
from tests.fakes.features.billing.asaas_server import API_KEY, AsaasState, asaas_server
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_TOKEN = "token-do-aviso-" + "k" * 40
_AVISO = f"{API}/webhooks/asaas"
_COBRANCA = f"{API}/subscription/charges"
_CPF = "24971563792"
_PEDIDO = {
    "method": "credit_card",
    "payer": {"name": "Cantina Ltda", "tax_id": _CPF, "email": "financeiro@cantina.com"},
}


@pytest.fixture
def asaas(monkeypatch: pytest.MonkeyPatch) -> Iterator[AsaasState]:
    with asaas_server(AsaasState()) as state:
        monkeypatch.setattr(asaas_client, "SANDBOX_URL", state.base_url)
        yield state


@pytest.fixture
def app_e2e(
    engine: Engine,
    settings_e2e: Settings,
    caixa_de_entrada: RecordingEmailSender,
    asaas: AsaasState,
) -> object:
    """O app com a credencial e com preço, no lugar do da suíte."""
    truncar_tudo(engine)
    configurado = Settings(
        **{
            **settings_e2e.model_dump(),
            "_env_file": None,
            "billing_unit_price": "10.00",
            "asaas_api_key": API_KEY,
            "asaas_webhook_token": _TOKEN,
        }
    )
    return create_app(configurado, email_sender=caixa_de_entrada)


@pytest.fixture
async def sem_credencial(settings_e2e: Settings, engine: Engine) -> AsyncIterator[AsyncClient]:
    app = create_app(settings_e2e, email_sender=RecordingEmailSender())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        yield c


async def _pede(client: AsyncClient, cenario: Cenario, **corpo: object) -> Response:
    return await client.post(_COBRANCA, json={**_PEDIDO, **corpo}, headers=auth(cenario.owner))


async def _avisa(client: AsyncClient, corpo: object, token: str = _TOKEN) -> int:
    resposta = await client.post(_AVISO, json=corpo, headers={"asaas-access-token": token})
    return resposta.status_code


async def _assinatura(client: AsyncClient, cenario: Cenario) -> dict[str, Any]:
    resposta = await client.get(f"{API}/subscription", headers=auth(cenario.owner))
    corpo: dict[str, Any] = resposta.json()
    return corpo


async def test_do_pedido_ao_mes_pago(
    client: AsyncClient,
    cenario: Cenario,
    asaas: AsaasState,
    engine: Engine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    antes = await _assinatura(client, cenario)
    pedido, repetido = await _pede(client, cenario), await _pede(client, cenario)

    assert pedido.status_code == HTTPStatus.OK, pedido.text
    assert pedido.json() == repetido.json()
    assert pedido.json()["payment_page_url"] == "https://www.asaas.com/i/000000000001"
    assert pedido.json()["amount"] == "20.00"
    (cobranca,) = asaas.payments

    # Fora de ordem: o aviso chega antes de o pagamento existir, e não conta.
    assert await _avisa(client, asaas.notice(cobranca)) == HTTPStatus.OK
    assert await _assinatura(client, cenario) == antes

    asaas.pay(cobranca)
    # Ao mesmo tempo, repetido, e depois com outro evento da mesma cobrança.
    juntos = await asyncio.gather(*(_avisa(client, asaas.notice(cobranca)) for _ in range(4)))
    assert {*juntos, await _avisa(client, asaas.notice(cobranca, "PAYMENT_RECEIVED"))} == {200}
    depois = await _assinatura(client, cenario)
    assert (depois["status"], depois["paid_through"]) == ("active", antes["next_period"]["ends_on"])

    with engine.connect() as conexao:
        gravado = "".join(
            str(conexao.execute(text(f"SELECT * FROM {tabela}")).all())
            for tabela in ("subscriptions", "subscription_payments", "subscription_charges")
        )
    assert cobranca in gravado
    # `8829` e o token vêm na cobrança paga do Asaas; nada disso, nem quem paga, fica.
    for alheio in ("8829", "tok-do-cartao", _CPF, "financeiro@cantina.com", "Cantina Ltda"):
        assert alheio not in gravado + caplog.text, alheio
    for segredo in (API_KEY, _TOKEN):
        assert segredo not in gravado + caplog.text + pedido.text


async def test_o_aviso_forjado_ou_alheio_nao_muda_nada(
    client: AsyncClient, cenario: Cenario, asaas: AsaasState
) -> None:
    antes = await _assinatura(client, cenario)
    await _pede(client, cenario)
    (cobranca,) = asaas.payments
    consultas = len(asaas.requests)

    pago = {"id": cobranca, "status": "RECEIVED", "externalReference": cenario.restaurante_id}
    forjado = {"event": "PAYMENT_RECEIVED", "payment": pago}
    assert await _avisa(client, forjado, "x" * 40) == HTTPStatus.FORBIDDEN
    assert len(asaas.requests) == consultas

    # Com o token certo, o corpo ainda não vale: a cobrança está em aberto no provedor.
    assert await _avisa(client, forjado) == HTTPStatus.OK
    # Cobrança paga de verdade, com o id do restaurante escrito à mão no painel do provedor.
    asaas.payments["pay_alheia"] = {
        **asaas.payments[cobranca],
        "id": "pay_alheia",
        "externalReference": cenario.restaurante_id,
    }
    asaas.pay("pay_alheia")
    assert await _avisa(client, asaas.notice("pay_alheia")) == HTTPStatus.OK
    assert await _assinatura(client, cenario) == antes


async def test_so_o_dono_pede_a_cobranca(client: AsyncClient, cenario: Cenario) -> None:
    admin = await fazer_login(client, ADMIN_EMAIL)
    for tokens in (cenario.manager, admin):
        resposta = await client.post(_COBRANCA, json=_PEDIDO, headers=auth(tokens))
        assert resposta.status_code == HTTPStatus.FORBIDDEN, resposta.text
    anonimo = await client.post(_COBRANCA, json=_PEDIDO)
    assert anonimo.status_code == HTTPStatus.UNAUTHORIZED


async def test_com_o_provedor_fora_o_aviso_pede_reenvio(
    client: AsyncClient, cenario: Cenario, asaas: AsaasState, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _pede(client, cenario)
    (cobranca,) = asaas.payments
    monkeypatch.setattr(
        asaas_client.AsaasClient, "_exchange", lambda *_: (_ for _ in ()).throw(TimeoutError())
    )
    assert await _avisa(client, {"payment": {"id": cobranca}}) == HTTPStatus.SERVICE_UNAVAILABLE


async def test_sem_credencial_nao_ha_rota_de_aviso_e_o_admin_segue_marcando(
    client: AsyncClient, cenario: Cenario, sem_credencial: AsyncClient
) -> None:
    assert await _avisa(sem_credencial, {"payment": {"id": "pay_1"}}) == HTTPStatus.NOT_FOUND
    pedido = await _pede(sem_credencial, cenario)
    assert (pedido.status_code, pedido.json()["code"]) == (409, "online_payment_not_configured")

    admin = await fazer_login(sem_credencial, ADMIN_EMAIL)
    inicio = (await _assinatura(sem_credencial, cenario))["next_period"]["starts_on"]
    marcado = await sem_credencial.put(
        f"{API}/platform/subscriptions/{cenario.restaurante_id}/payments/{inicio}",
        json={"amount": "20.00", "received_on": "2026-01-01"},
        headers=auth(admin),
    )
    assert (marcado.status_code, marcado.json()["status"]) == (HTTPStatus.OK, "active")


async def test_a_credencial_so_acrescenta_a_rota_do_aviso(
    client: AsyncClient, sem_credencial: AsyncClient
) -> None:
    """A rota do aviso é a única pública a mais, e quem a protege é o token do provedor."""
    com, sem = [
        json.loads((await c.get("/openapi.json")).text)["paths"] for c in (client, sem_credencial)
    ]
    assert set(com) - set(sem) == {_AVISO}
    assert set(sem) <= set(com)
    assert await _avisa(client, {"payment": {"id": "pay_1"}}, "") == HTTPStatus.FORBIDDEN
