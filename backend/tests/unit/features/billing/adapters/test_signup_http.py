"""As rotas públicas do cadastro: o que respondem, e de onde sai a origem do limite."""

from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from restaurant_hub.features.billing.adapters.inbound.http import signup_router
from restaurant_hub.features.billing.adapters.inbound.http.error_handlers import (
    register_billing_error_handlers,
)
from restaurant_hub.features.billing.application.dtos.commands import (
    ConfirmSignupCommand,
    RequestSignupCommand,
)
from restaurant_hub.features.billing.application.dtos.results import ConfirmedSignupResult
from restaurant_hub.features.billing.application.errors import (
    InvalidSignupLinkError,
    TermsVersionOutdatedError,
    TooManySignupsError,
)
from restaurant_hub.features.billing.domain.exceptions.errors import InvalidSignupError

pytestmark = pytest.mark.unit

_CORPO = {
    "restaurant_name": "Cantina",
    "owner_name": "Zé",
    "email": "ze@cantina.com",
    "accepted_terms_version": "2027-01",
}


class _Espiao:
    """Os dois use cases: guarda o command, e devolve ou levanta o combinado."""

    def __init__(self) -> None:
        self.recebidos: list[Any] = []
        self.falha: Exception | None = None

    def execute(self, command: object) -> ConfirmedSignupResult:
        self.recebidos.append(command)
        if self.falha is not None:
            raise self.falha
        return ConfirmedSignupResult("https://app.test/definir-senha?token=abc")


@pytest.fixture
def espiao() -> _Espiao:
    return _Espiao()


@pytest.fixture
def client(espiao: _Espiao) -> TestClient:
    app = FastAPI()
    app.include_router(signup_router.router)
    register_billing_error_handlers(app)
    app.dependency_overrides = {
        signup_router._get_request_signup: lambda: espiao,
        signup_router._get_confirm_signup: lambda: espiao,
    }
    return TestClient(app, client=("203.0.113.7", 4000))


def test_o_pedido_e_202_sem_corpo_e_leva_a_origem_da_conexao(
    client: TestClient, espiao: _Espiao
) -> None:
    resposta = client.post("/signups", json=_CORPO, headers={"X-Forwarded-For": "198.51.100.1"})

    assert (resposta.status_code, resposta.content) == (202, b"")
    assert espiao.recebidos == [
        RequestSignupCommand("Cantina", "Zé", "ze@cantina.com", "2027-01", "203.0.113.7")
    ]


def test_a_confirmacao_e_201_com_o_link_da_senha(client: TestClient, espiao: _Espiao) -> None:
    resposta = client.post("/signups/confirmations", json={"token": "abc"})

    assert (resposta.status_code, resposta.json()) == (
        201,
        {"setup_link": "https://app.test/definir-senha?token=abc"},
    )
    assert espiao.recebidos == [ConfirmSignupCommand("abc")]


@pytest.mark.parametrize(
    ("falha", "status", "code"),
    [
        (TermsVersionOutdatedError(), 409, "terms_version_outdated"),
        (InvalidSignupError("x"), 422, "invalid_signup"),
        (TooManySignupsError(), 429, "too_many_signups"),
        (InvalidSignupLinkError(), 422, "invalid_signup_link"),
    ],
)
def test_cada_recusa_tem_a_sua_faixa(
    client: TestClient, espiao: _Espiao, falha: Exception, status: int, code: str
) -> None:
    espiao.falha = falha

    resposta = client.post("/signups", json=_CORPO)

    assert (resposta.status_code, resposta.json()["code"]) == (status, code)


@pytest.mark.parametrize(
    ("caminho", "corpo"),
    [
        ("/signups", {}),
        ("/signups", {**_CORPO, "password": "x"}),
        ("/signups", {**_CORPO, "email": 1}),
        ("/signups/confirmations", {}),
        ("/signups/confirmations", {"token": "a", "password": "x"}),
    ],
)
def test_a_forma_errada_e_422_e_nao_chega_ao_use_case(
    client: TestClient, espiao: _Espiao, caminho: str, corpo: dict[str, object]
) -> None:
    assert client.post(caminho, json=corpo).status_code == 422  # noqa: PLR2004
    assert espiao.recebidos == []


@pytest.mark.parametrize(
    ("client_da_conexao", "origem"),
    [
        (("203.0.113.7", 1), "203.0.113.7"),
        (("2001:db8:1:2:aaaa::1", 1), "2001:db8:1:2::/64"),
        (("2001:db8:1:2:bbbb::9", 1), "2001:db8:1:2::/64"),
        (("2001:db8:1:3::1", 1), "2001:db8:1:3::/64"),
        (("::ffff:203.0.113.7", 1), "203.0.113.7"),
        (("fe80::1%eth0", 1), "fe80::/64"),
        (("testclient", 1), "unknown"),
        (None, "unknown"),
    ],
)
def test_a_origem_e_o_endereco_ou_a_rede_ipv6(
    client_da_conexao: tuple[str, int] | None, origem: str
) -> None:
    pedido = Request({"type": "http", "headers": [], "client": client_da_conexao})

    assert signup_router.request_origin(pedido) == origem
