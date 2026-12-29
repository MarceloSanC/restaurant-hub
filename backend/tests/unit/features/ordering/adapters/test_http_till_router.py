"""As rotas da lista do caixa sobre os use cases reais e os fakes, sem banco."""

import copy
from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from restaurant_hub.features.ordering.adapters.inbound.http import till_router
from restaurant_hub.features.ordering.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.ordering.adapters.inbound.http.error_handlers import (
    register_ordering_error_handlers,
)
from restaurant_hub.features.ordering.application.dtos.commands import SendDueOrdersCommand
from restaurant_hub.features.ordering.application.ports.out.till import TillAnswer, TillOutcome
from restaurant_hub.features.ordering.domain.value_objects.till import TillProblem
from tests.fakes.features.ordering.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.ordering.application.support import T1, U1, World

pytestmark = pytest.mark.unit

_ANA = {"Authorization": "Bearer ana"}
_LIST = "/units/u1/till-orders"

# nome → (método, caminho, corpo, status), com `o1` sem resposta do PDV na versão 3.
_ROUTES: dict[str, tuple[str, str, Any, HTTPStatus]] = {
    "list_till_orders": ("GET", _LIST, None, HTTPStatus.OK),
    "get_till_sending": ("GET", "/units/u1/till-sending", None, HTTPStatus.OK),
    "settle_till_order": (
        "POST",
        f"{_LIST}/o1/settle",
        {"task": "check_order", "expected_version": 3},
        HTTPStatus.NO_CONTENT,
    ),
    "hold_till_order": (
        "POST",
        f"{_LIST}/o1/hold",
        {"expected_version": 3},
        HTTPStatus.CONFLICT,  # `o1` já saiu da fila
    ),
    "resend_till_order": (
        "POST",
        f"{_LIST}/o1/resend",
        {"expected_version": 3},
        HTTPStatus.NO_CONTENT,
    ),
}


@pytest.fixture
def world() -> World:
    world = World()
    world.to_till()
    world.till.answers = [TillAnswer(TillOutcome.UNKNOWN, problem=TillProblem.ANSWER_LOST)]
    world.run("send_due_orders", SendDueOrdersCommand(world.actor, T1, U1))
    world.guard.calls.clear()
    return world


def _provides(use_case: object) -> Callable[[], object]:
    return lambda: use_case


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(till_router.router)
    register_ordering_error_handlers(app)
    app.dependency_overrides[get_access_guard] = lambda: world.guard
    use_cases = world.use_cases()
    for name in _ROUTES:
        provider = getattr(till_router, f"_get_{name}")
        app.dependency_overrides[provider] = _provides(use_cases[name])
    with TestClient(app) as test_client:
        yield test_client


def test_a_tabela_cobre_o_router_inteiro() -> None:
    assert {r.name for r in till_router.router.routes if isinstance(r, APIRoute)} == set(_ROUTES)


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_rota_autoriza_a_unidade_do_path_e_o_use_case_de_novo(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, status = _ROUTES[name]

    response = client.request(method, path, json=body, headers=_ANA)

    assert response.status_code == status, response.text
    assert world.guard.calls == [
        "authenticate",
        "authorize(operate_ordering,None,u1)",
        "authorize(operate_ordering,t1,u1)",
    ]


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_credencial_ou_sem_permissao_nada_e_gravado(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _ = _ROUTES[name]
    world.guard.grants = {g for g in world.guard.grants if g[0] != "operate_ordering"}
    before = copy.deepcopy(vars(world.store))

    with pytest.raises(FakeAuthenticationRejected):
        client.request(method, path, json=body)
    with pytest.raises(FakeAuthorizationRejected):
        client.request(method, path, json=body, headers=_ANA)

    assert repr(vars(world.store)) == repr(before)


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_identificador_invalido_no_path_e_422_sem_autorizar(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _ = _ROUTES[name]
    for identifier in {"u1", "o1"} & set(path.split("/")):
        world.guard.calls.clear()
        response = client.request(
            method, path.replace(f"/{identifier}", "/x%00"), json=body, headers=_ANA
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, response.text
        assert world.guard.calls == ["authenticate"]


def test_diz_se_a_unidade_envia_e_mais_nada(client: TestClient, world: World) -> None:
    """Pedido 444a: a lista vazia não distingue sem pendência de sem envio."""
    assert client.get("/units/u1/till-sending", headers=_ANA).json() == {"sends_orders": True}

    world.till.connected.clear()

    assert client.get("/units/u1/till-sending", headers=_ANA).json() == {"sends_orders": False}


def test_a_lista_diz_o_que_fazer_e_o_que_digitar(client: TestClient) -> None:
    assert client.get(_LIST, headers=_ANA).json() == [
        {
            "order_id": "o1",
            "service_id": "s1",
            "table_name": "2",
            "placed_at": "2026-12-28T20:00:00Z",
            "order_status": "received",
            "items": [
                {
                    "name": "Água",
                    "pos_code": "PDV-9",
                    "unit_price": "5.00",
                    "quantity": 2,
                    "total": "10.00",
                    "left_out": False,
                }
            ],
            "total": "10.00",
            "state": "uncertain",
            "task": "check_order",
            "problem": "answer_lost",
            "attempts": 1,
            "next_attempt_at": None,
            "till_order_id": None,
            "version": 3,
        }
    ]


@pytest.mark.parametrize(
    ("path", "body", "refusal"),
    [
        ("o1/settle", {"task": "type_order", "expected_version": 3}, (409, "till_task_changed")),
        (
            "o1/settle",
            {"task": "check_order", "expected_version": 2},
            (409, "till_submission_conflict"),
        ),
        ("o1/resend", {"expected_version": 10**30}, (409, "till_submission_conflict")),
        ("o1/hold", {"expected_version": 3}, (409, "till_hold_refused")),
        ("o9/resend", {"expected_version": 3}, (404, "till_submission_not_found")),
    ],
)
def test_o_que_a_equipe_nao_pode_fazer(
    client: TestClient, path: str, body: dict[str, Any], refusal: tuple[int, str]
) -> None:
    response = client.post(f"{_LIST}/{path}", json=body, headers=_ANA)

    assert (response.status_code, response.json()["code"]) == refusal


def test_o_que_voltou_para_a_fila_se_tira_dela(client: TestClient) -> None:
    client.post(f"{_LIST}/o1/resend", json={"expected_version": 3}, headers=_ANA)
    held = client.post(f"{_LIST}/o1/hold", json={"expected_version": 4}, headers=_ANA)

    assert held.status_code == HTTPStatus.NO_CONTENT, held.text
    [shown] = client.get(_LIST, headers=_ANA).json()
    assert (shown["task"], shown["problem"]) == ("type_order", "held")


def test_reenviar_o_que_ainda_espera_e_409(client: TestClient) -> None:
    assert client.post(f"{_LIST}/o1/resend", json={"expected_version": 3}, headers=_ANA).is_success
    again = client.post(f"{_LIST}/o1/resend", json={"expected_version": 4}, headers=_ANA)

    assert (again.status_code, again.json()["code"]) == (409, "till_resend_refused")


@pytest.mark.parametrize(
    "body",
    [
        {"task": "burn", "expected_version": 3},
        {"task": "check_order"},
        {"task": "check_order", "expected_version": "3"},
        {"task": "check_order", "expected_version": 3, "extra": 1},
    ],
)
def test_corpo_fora_da_forma_e_422(client: TestClient, body: dict[str, Any]) -> None:
    response = client.post(f"{_LIST}/o1/settle", json=body, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
