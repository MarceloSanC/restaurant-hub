"""As rotas de billing sobre os use cases reais e os fakes, sem banco, e o mapa de erros."""

from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.billing.adapters.inbound.http import router as router_module
from restaurant_hub.features.billing.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.billing.adapters.inbound.http.error_handlers import (
    BILLING_ERROR_STATUS,
    error_code,
    register_billing_error_handlers,
    resolve_status,
)
from restaurant_hub.features.billing.application.errors import BillingApplicationError
from restaurant_hub.features.billing.domain.exceptions.errors import (
    BillingError,
    PeriodAlreadyPaidError,
)
from restaurant_hub.features.billing.domain.value_objects.plan import Plan
from tests.fakes.features.billing.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.billing.application.support import HOJE, World

pytestmark = pytest.mark.unit

_OWNER = {"Authorization": "Bearer dono-1"}
_ADMIN = {"Authorization": "Bearer admin-1"}
_LISTA = "/platform/subscriptions"
_PAGAMENTO = f"{_LISTA}/t1/payments/{HOJE}"
_CORPO = {"amount": "20.00", "received_on": "2027-01-10"}

_EM_TESTE = {
    "tenant_id": "t1",
    "restaurant_name": "Cantina",
    "status": "trial",
    "trial_ends_on": None,
    "paid_through": None,
    "suspends_on": None,
    "cancelled_on": None,
    "next_period": {"starts_on": "2027-01-10", "ends_on": "2027-02-09"},
    "unit_count": 2,
    "unit_price": "10.00",
    "monthly_amount": "20.00",
    "read_only": False,
    "read_only_from": None,
}
_ATIVA = {
    **_EM_TESTE,
    "status": "active",
    "paid_through": "2027-02-09",
    "next_period": {"starts_on": "2027-02-10", "ends_on": "2027-03-09"},
}


@pytest.fixture
def world() -> World:
    return World()


def _client(world: World) -> TestClient:
    app = FastAPI()
    app.include_router(router_module.router)
    register_billing_error_handlers(app)

    def provides(instance: object) -> Callable[[], object]:
        return lambda: instance

    app.dependency_overrides = {
        get_access_guard: provides(world.guard),
        router_module._get_get_subscription: provides(world.get),
        router_module._get_list_subscriptions: provides(world.list),
        router_module._get_record_payment: provides(world.record),
    }
    return TestClient(app)


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    with _client(world) as test_client:
        yield test_client


def _paga(client: TestClient, path: str = _PAGAMENTO, **corpo: object) -> Response:
    resposta: Response = client.put(path, json={**_CORPO, **corpo}, headers=_ADMIN)
    return resposta


def test_as_rotas_do_bc() -> None:
    rotas = {
        (metodo, rota.path)
        for rota in router_module.router.routes
        if isinstance(rota, APIRoute)
        for metodo in rota.methods or ()
    }
    assert rotas == {
        ("GET", "/subscription"),
        ("GET", "/platform/subscriptions"),
        ("PUT", "/platform/subscriptions/{tenant_id}/payments/{period_starts_on}"),
    }


def test_o_dono_ve_a_assinatura_dele(client: TestClient, world: World) -> None:
    resposta = client.get("/subscription", headers=_OWNER)

    assert (resposta.status_code, resposta.json()) == (HTTPStatus.OK, _EM_TESTE)
    assert world.guard.calls == [
        "authenticate",
        "authorize_tenant(manage_tenant,None)",
        "authorize_tenant(manage_tenant,t1)",
    ]


def test_o_admin_lista_todas(client: TestClient, world: World) -> None:
    resposta = client.get(_LISTA, headers=_ADMIN)

    assert resposta.status_code == HTTPStatus.OK
    assert [item["restaurant_name"] for item in resposta.json()] == ["Bistrô", "Cantina"]
    assert resposta.json()[1] == _EM_TESTE
    assert world.guard.calls == ["authenticate", "authorize_platform", "authorize_platform"]


def test_marcar_o_mesmo_pagamento_de_novo_nao_estende(client: TestClient, world: World) -> None:
    primeira, segunda = _paga(client), _paga(client, amount="20")

    assert (primeira.status_code, primeira.json()) == (HTTPStatus.OK, _ATIVA)
    assert (segunda.status_code, segunda.json()) == (HTTPStatus.OK, _ATIVA)
    assert len(world.subscriptions.payments) == 1
    assert world.guard.calls == ["authenticate", "authorize_platform", "authorize_platform"] * 2


def test_sem_preco_configurado_a_assinatura_sai_sem_valor() -> None:
    world = World(plan=Plan(None, trial_days=14, overdue_grace_days=7))
    with _client(world) as client:
        corpo = _paga(client).json()

    assert corpo == {**_ATIVA, "unit_price": None, "monthly_amount": None}


def test_em_atraso_o_corpo_diz_quando_suspende(client: TestClient, world: World) -> None:
    _paga(client)
    world.after(31)
    corpo = client.get("/subscription", headers=_OWNER).json()

    assert (corpo["status"], corpo["suspends_on"]) == ("overdue", "2027-02-17")


@pytest.mark.parametrize(
    ("dias", "bloqueia", "status", "aviso"),
    [
        (31, True, "overdue", (False, "2027-02-17")),
        (37, True, "overdue", (False, "2027-02-17")),
        (38, True, "suspended", (True, None)),
        (31, False, "overdue", (False, None)),
        (38, False, "suspended", (False, None)),
    ],
)
def test_o_aviso_ao_dono_so_existe_com_o_bloqueio_ligado(
    dias: int, bloqueia: bool, status: str, aviso: tuple[bool, str | None]
) -> None:
    world = World(
        plan=Plan(None, trial_days=14, overdue_grace_days=7, blocks_writes=bloqueia),
    )
    with _client(world) as client:
        _paga(client)
        world.after(dias)
        corpo = client.get("/subscription", headers=_OWNER).json()

    assert corpo["status"] == status
    assert (corpo["read_only"], corpo["read_only_from"]) == aviso


def test_o_periodo_que_nao_e_o_proximo_diz_qual_e(client: TestClient) -> None:
    resposta = _paga(client, f"{_LISTA}/t1/payments/2027-03-01")

    assert resposta.status_code == HTTPStatus.CONFLICT
    assert resposta.json() == {
        "detail": "o próximo período a pagar começa em 2027-01-10, não em 2027-03-01",
        "type": "billing_error",
        "code": "not_the_next_period",
        "expected_period_starts_on": "2027-01-10",
    }


@pytest.mark.parametrize(
    ("path", "corpo", "status", "code"),
    [
        (_PAGAMENTO, {"amount": "21.00"}, 409, "period_already_paid"),
        (_PAGAMENTO, {"received_on": "2027-01-09"}, 409, "period_already_paid"),
        (f"{_LISTA}/nada/payments/{HOJE}", {}, 404, "restaurant_not_found"),
        (f"{_LISTA}/%20/payments/{HOJE}", {}, 422, "invalid_identifier"),
        (f"{_LISTA}/t%00/payments/{HOJE}", {}, 422, "invalid_identifier"),
        (f"{_LISTA}/t2/payments/{HOJE}", {"received_on": "2027-01-11"}, 422, "invalid_receipt"),
        *(
            (_PAGAMENTO, {"amount": valor}, 422, "invalid_money")
            for valor in ("0", "-1", "1.001", "1e3", "NaN", " 1", "1,50", "", "٣", "10000000")
        ),
    ],
)
def test_as_recusas_de_negocio(
    client: TestClient, path: str, corpo: dict[str, str], status: int, code: str
) -> None:
    assert _paga(client).status_code == HTTPStatus.OK
    resposta = _paga(client, path, **corpo)

    assert (resposta.status_code, resposta.json().get("code")) == (status, code), resposta.text
    assert resposta.json()["type"] == "billing_error"


@pytest.mark.parametrize(
    ("path", "corpo"),
    [
        (_PAGAMENTO, {"amount": 20}),
        (_PAGAMENTO, {"received_on": "ontem"}),
        (_PAGAMENTO, {"card_number": "4111111111111111"}),
        (f"{_LISTA}/t1/payments/janeiro", {}),
    ],
)
def test_a_forma_errada_e_422_e_nada_se_grava(
    client: TestClient, world: World, path: str, corpo: dict[str, Any]
) -> None:
    assert _paga(client, path, **corpo).status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert world.subscriptions.payments == {}


@pytest.mark.parametrize(
    ("metodo", "path", "corpo", "recusado"),
    [
        ("GET", "/subscription", None, _ADMIN),
        ("GET", _LISTA, None, _OWNER),
        ("PUT", _PAGAMENTO, _CORPO, _OWNER),
    ],
)
def test_a_recusa_do_guard_sobe_crua_e_antes_do_corpo(  # noqa: PLR0913 — o caso e os dois mundos
    client: TestClient,
    world: World,
    metodo: str,
    path: str,
    corpo: dict[str, str] | None,
    recusado: dict[str, str],
) -> None:
    with pytest.raises(FakeAuthorizationRejected):
        client.request(metodo, path, json=corpo, headers=recusado)
    with pytest.raises(FakeAuthenticationRejected):
        client.request(metodo, path, json={"lixo": 1})
    assert world.subscriptions.calls == []


def test_a_faixa_e_o_code_de_cada_erro() -> None:
    lidas: dict[int, set[str]] = {}
    for tipo, status in BILLING_ERROR_STATUS.items():
        lidas.setdefault(status, set()).add(error_code(tipo.__new__(tipo)))

    assert lidas == {
        403: {"subscription_read_only"},
        404: {"restaurant_not_found"},
        409: {
            "period_already_paid",
            "not_the_next_period",
            "online_payment_not_configured",
            "monthly_amount_not_defined",
            "charge_in_progress",
            "terms_version_outdated",
        },
        422: {
            "invalid_identifier",
            "invalid_money",
            "invalid_plan",
            "invalid_receipt",
            "invalid_subscription",
            # Stage 13.5 — cadastro público.
            "invalid_signup",
            "invalid_signup_link",
            "invalid_payer",
            "charge_refused",
        },
        429: {"too_many_signups"},
        503: {"payment_provider_unavailable"},
    }


def test_a_subclasse_herda_a_faixa_e_a_raiz_nunca_e_500() -> None:
    class Especial(PeriodAlreadyPaidError):
        pass

    assert resolve_status(Especial(HOJE)) == HTTPStatus.CONFLICT
    assert resolve_status(BillingError("x")) == HTTPStatus.UNPROCESSABLE_ENTITY
    assert resolve_status(BillingApplicationError("x")) == HTTPStatus.UNPROCESSABLE_ENTITY
