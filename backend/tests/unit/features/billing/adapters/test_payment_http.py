"""As rotas da cobrança pelo provedor: o pedido do dono e o aviso, que é entrada hostil."""

import json
import logging
from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.billing.adapters.inbound.http import payment_router
from restaurant_hub.features.billing.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.billing.adapters.inbound.http.error_handlers import (
    register_billing_error_handlers,
)
from restaurant_hub.features.billing.adapters.inbound.http.payment_notice import (
    MAX_NOTICE_BYTES,
    NoticeAuthenticator,
)
from tests.fakes.features.billing.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.billing.application.support import CNPJ, HOJE, T1, World

pytestmark = pytest.mark.unit

_DONO = {"Authorization": "Bearer dono-1"}
_COBRANCA = "/subscription/charges"
_AVISO = "/webhooks/asaas"
_TOKEN = "whsec-" + "s" * 40
_QUEM_PAGA = {"name": "Cantina Ltda", "tax_id": CNPJ, "email": "financeiro@cantina.com"}
_PEDIDO: dict[str, Any] = {"method": "pix", "payer": _QUEM_PAGA}


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(payment_router.router)
    app.include_router(payment_router.notice_router)
    register_billing_error_handlers(app)

    def provides(instance: object) -> Callable[[], object]:
        return lambda: instance

    app.dependency_overrides = {
        get_access_guard: provides(world.guard),
        payment_router._get_issue_charge: provides(world.issue),
        payment_router._get_handle_payment_notice: provides(world.notice),
        payment_router.get_notice_authenticator: provides(NoticeAuthenticator(_TOKEN)),
    }
    with TestClient(app) as test_client:
        yield test_client


def _avisa(client: TestClient, corpo: object, token: str | None = _TOKEN) -> Response:
    conteudo = corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()
    headers = {} if token is None else {"asaas-access-token": token}
    resposta: Response = client.post(_AVISO, content=conteudo, headers=headers)
    return resposta


def _pago(world: World) -> bool:
    return (T1, HOJE) in world.subscriptions.payments


def _de(cobranca: object = "charge-1") -> dict[str, Any]:
    return {"id": "evt_1", "event": "PAYMENT_CONFIRMED", "payment": {"id": cobranca}}


# --- o pedido do dono ----------------------------------------------------------------------------


def test_o_dono_recebe_a_pagina_e_repetir_devolve_a_mesma(client: TestClient, world: World) -> None:
    respostas = [client.post(_COBRANCA, json=_PEDIDO, headers=_DONO) for _ in range(2)]

    for resposta in respostas:
        assert (resposta.status_code, resposta.json()) == (
            HTTPStatus.OK,
            {
                "status": "open",
                "method": "pix",
                "amount": "20.00",
                "due_on": "2027-01-11",
                "payment_page_url": "https://provider.invalid/pay/1",
            },
        )
    assert world.guard.calls[:3] == [
        "authenticate",
        "authorize_tenant(manage_tenant,None)",
        "authorize_tenant(manage_tenant,t1)",
    ]


def test_a_ja_paga_volta_sem_pagina(client: TestClient, world: World) -> None:
    client.post(_COBRANCA, json=_PEDIDO, headers=_DONO)
    world.provider.pay("charge-1")
    corpo = client.post(_COBRANCA, json=_PEDIDO, headers=_DONO).json()
    assert (corpo["status"], corpo["payment_page_url"]) == ("paid", None)


@pytest.mark.parametrize(
    "corpo",
    [
        {**_PEDIDO, "card": {"number": "4111111111111111"}},
        {**_PEDIDO, "payer": {**_QUEM_PAGA, "card_number": "4111111111111111"}},
        {**_PEDIDO, "amount": "0.01"},
        {**_PEDIDO, "tenant_id": "t2"},
        {**_PEDIDO, "method": "cash"},
        {"method": "pix"},
    ],
)
def test_cartao_valor_ou_restaurante_no_corpo_sao_422(
    client: TestClient, world: World, corpo: dict[str, Any]
) -> None:
    resposta = client.post(_COBRANCA, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert world.provider.calls == []


def test_as_falhas_do_provedor(client: TestClient, world: World) -> None:
    world.provider.refuses = True
    recusada = client.post(_COBRANCA, json=_PEDIDO, headers=_DONO)
    world.provider.unavailable = True
    fora = client.post(_COBRANCA, json=_PEDIDO, headers=_DONO)
    invalida = client.post(
        _COBRANCA, json={"method": "pix", "payer": {**_QUEM_PAGA, "tax_id": "1"}}, headers=_DONO
    )
    assert [(r.status_code, r.json()["code"]) for r in (recusada, fora, invalida)] == [
        (422, "charge_refused"),
        (503, "payment_provider_unavailable"),
        (422, "invalid_payer"),
    ]


def test_sem_credencial_ou_sem_permissao_nada_se_pede(client: TestClient, world: World) -> None:
    with pytest.raises(FakeAuthenticationRejected):
        client.post(_COBRANCA, json=_PEDIDO)
    with pytest.raises(FakeAuthorizationRejected):
        client.post(_COBRANCA, json=_PEDIDO, headers={"Authorization": "Bearer admin-1"})
    assert world.provider.calls == []


# --- o aviso -------------------------------------------------------------------------------------


def test_o_aviso_autentico_paga_uma_vez_e_responde_sempre_igual(
    client: TestClient, world: World
) -> None:
    client.post(_COBRANCA, json=_PEDIDO, headers=_DONO)
    antes = _avisa(client, _de())
    assert not _pago(world)
    world.provider.pay("charge-1")
    respostas = [antes, *(_avisa(client, _de()) for _ in range(3)), _avisa(client, _de("outra"))]

    assert {(r.status_code, r.text) for r in respostas} == {(200, '{"received":true}')}
    assert _pago(world)
    assert len(world.subscriptions.payments) == 1


def test_o_que_o_aviso_afirma_nao_vale(client: TestClient, world: World) -> None:
    """Valor, estado, cliente e referência no corpo são ignorados: só `payment.id` é lido."""
    client.post(_COBRANCA, json=_PEDIDO, headers=_DONO)
    referencia = next(iter(world.charges.charges))
    forjado = {
        "event": "PAYMENT_RECEIVED",
        "payment": {
            "id": "charge-1",
            "status": "RECEIVED",
            "value": 999999,
            "externalReference": referencia,
        },
    }
    assert _avisa(client, forjado).status_code == HTTPStatus.OK
    assert not _pago(world)


@pytest.mark.parametrize("token", [None, "", _TOKEN[:-1], _TOKEN + "s", _TOKEN.upper(), "Bearer x"])
def test_sem_o_token_certo_e_403_antes_de_ler_o_corpo(
    client: TestClient, world: World, token: str | None
) -> None:
    client.post(_COBRANCA, json=_PEDIDO, headers=_DONO)
    world.provider.pay("charge-1")
    world.provider.calls.clear()

    for corpo in (_de(), b"{lixo", b"x" * (MAX_NOTICE_BYTES + 1)):
        resposta = _avisa(client, corpo, token)
        assert (resposta.status_code, resposta.json()) == (403, {"detail": "acesso negado"})
    assert world.provider.calls == []
    assert not _pago(world)


def test_o_bearer_do_dono_nao_abre_a_rota_do_aviso(client: TestClient) -> None:
    assert client.post(_AVISO, json=_de(), headers=_DONO).status_code == HTTPStatus.FORBIDDEN


@pytest.mark.parametrize(
    ("corpo", "status"),
    [
        (b"", 400),
        (b"{lixo", 400),
        (b"\xff\xfe", 400),
        pytest.param(b"[" * 100_000, 400, id="aninhado"),
        pytest.param(b" " * (MAX_NOTICE_BYTES + 1), 413, id="grande"),
        ([], 200),
        ("texto", 200),
        ({"event": "INVOICE_CREATED"}, 200),
        ({"payment": "charge-1"}, 200),
        (_de(None), 200),
        (_de({"$ne": ""}), 200),
        (_de(1), 200),
    ],
)
def test_o_corpo_estranho_nunca_e_500_nem_consulta_o_provedor(
    client: TestClient, world: World, corpo: object, status: int
) -> None:
    assert _avisa(client, corpo).status_code == status
    assert world.provider.calls == []


def test_sem_conferir_e_503_para_o_provedor_reenviar(client: TestClient, world: World) -> None:
    world.provider.unavailable = True
    assert _avisa(client, _de()).status_code == HTTPStatus.SERVICE_UNAVAILABLE


@pytest.mark.parametrize("token", ["x" * 31, "x" * 256, "x " * 20, "é" * 40, "$aact_" + "x" * 40])
def test_token_fora_da_forma_documentada_impede_o_boot(token: str) -> None:
    with pytest.raises(ValueError, match="32 a 255") as erro:
        NoticeAuthenticator(token)
    assert token not in str(erro.value)


def test_o_autenticador_nao_guarda_o_token(caplog: pytest.LogCaptureFixture) -> None:
    autenticador = NoticeAuthenticator(_TOKEN)
    with caplog.at_level(logging.DEBUG):
        assert autenticador.accepts(_TOKEN)
        assert not autenticador.accepts("\udcff")
    assert _TOKEN not in repr(vars(autenticador)) + caplog.text
