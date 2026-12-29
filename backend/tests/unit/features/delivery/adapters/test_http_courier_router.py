"""As rotas sem login sobre os use cases reais e os fakes (Stage 12.4, ADR 12.4.0001)."""

from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.delivery.adapters.inbound.http import courier_router as module
from restaurant_hub.features.delivery.adapters.inbound.http.error_handlers import (
    register_delivery_error_handlers,
)
from restaurant_hub.features.delivery.application.dtos.commands import IssueCourierLinkCommand
from restaurant_hub.features.delivery.domain.value_objects.identifiers import RunId
from tests.fakes.shared.fake_request_limiter import RETRY_AFTER
from tests.unit.features.delivery.application.support import LIMITS, World
from tests.unit.features.delivery.domain.support import T1, U1

pytestmark = pytest.mark.unit

_ROUTES = {
    "get_courier_run": ("GET", "/courier-run"),
    "record_courier_outcome": ("PUT", "/courier-run/stops/{delivery_id}/outcome"),
}
_LINK = {"Courier-Token": "token-1"}
_DELIVERED = {"outcome": "delivered"}


@pytest.fixture
def world() -> World:
    """`d1` na rua, na saída `r1`, com o link `token-1`."""
    world = World()
    world.plan_run(departed=True)
    world.use_cases()["issue_courier_link"].execute(
        IssueCourierLinkCommand(world.actor, T1, U1, RunId("r1"))
    )
    return world


def _provides(use_case: object) -> Callable[[], object]:
    return lambda: use_case


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(module.router)
    register_delivery_error_handlers(app)
    use_cases = world.use_cases()
    for name in _ROUTES:
        app.dependency_overrides[getattr(module, f"_get_{name}")] = _provides(use_cases[name])
    with TestClient(app) as test_client:
        yield test_client


def _call(
    client: TestClient,
    name: str,
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
) -> Response:
    method, path = _ROUTES[name]
    response: Response = client.request(
        method,
        path.format(delivery_id="d1"),
        json=(body or _DELIVERED) if method == "PUT" else None,
        headers=_LINK if headers is None else headers,
    )
    return response


def test_as_duas_rotas_e_so_elas_e_nenhuma_diz_de_que_saida_se_trata() -> None:
    routes = {
        route.name: (*sorted(route.methods or ()), route.path)
        for route in module.router.routes
        if isinstance(route, APIRoute)
    }

    assert routes == _ROUTES


def test_o_que_o_entregador_ve_e_o_que_volta_ao_marcar(client: TestClient) -> None:
    seen = _call(client, "get_courier_run").json()
    body = {"outcome": "not_delivered", "reason": "customer_absent"}
    marked = _call(client, "record_courier_outcome", body=body)

    assert seen["stops"][0].pop("map_url").startswith("https://www.google.com/maps/dir/?api=1&")
    assert seen == {
        "status": "en_route",
        "stops": [
            {
                "delivery_id": "d1",
                "customer": {
                    "name": "Maria Souza",
                    "address": "Rua das Flores, 10",
                    "phone": "(11) 98888-7777",
                },
                "amount_due": "45.90",
                "note": "Portão azul",
                "outcome": None,
                "not_delivered_reason": None,
            }
        ],
    }
    assert marked.status_code == HTTPStatus.OK, marked.text
    assert marked.json() == {
        "delivery_id": "d1",
        "outcome": "not_delivered",
        "not_delivered_reason": "customer_absent",
        "finished_at": "2026-12-28T22:00:00Z",
        "run_finished": True,
    }


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_link_valido_a_resposta_e_uma_so_e_nao_fica_em_cache(
    client: TestClient, world: World, name: str
) -> None:
    refusals = [
        _call(client, name, headers)
        for headers in (
            {},
            {"Courier-Token": ""},
            {"Courier-Token": "token-2"},
            {"Courier-Token": "x" * 5000},
            # O token da equipe não abre esta porta.
            {"Authorization": "Bearer ana"},
        )
    ]
    world.links.links.clear()
    refusals.append(_call(client, name))

    assert {r.status_code for r in refusals} == {HTTPStatus.NOT_FOUND}
    assert len({r.text for r in refusals}) == 1
    assert refusals[0].json()["code"] == "courier_link_not_available"
    assert {r.headers["cache-control"] for r in refusals} == {"no-store"}
    assert world.guard.calls == ["authorize(manage_deliveries,t1,u1)"], "só a de gerar o link"


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_resposta_boa_tambem_nao_fica_em_cache(client: TestClient, name: str) -> None:
    response = _call(client, name)

    assert response.is_success, response.text
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "body",
    [
        {"outcome": "not_delivered"},
        {"outcome": "not_delivered", "reason": "rain"},
        {"outcome": "delivered", "reason": "other"},
        {"outcome": "en_route"},
        {"reason": "other"},
        {**_DELIVERED, "run_id": "r1"},
    ],
)
def test_o_desfecho_mal_formado_e_422_e_nao_marca(
    client: TestClient, world: World, body: dict[str, Any]
) -> None:
    response = _call(client, "record_courier_outcome", body=body)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, response.text
    run = world.runs.find_by_id(T1, U1, RunId("r1"))
    assert run is not None
    assert run.stops[0].outcome is None


@pytest.mark.parametrize("delivery_id", ["d2", "d%00", "x" * 300])
def test_a_entrega_que_nao_e_da_saida(client: TestClient, delivery_id: str) -> None:
    path = f"/courier-run/stops/{delivery_id}/outcome"
    response = client.put(path, json=_DELIVERED, headers=_LINK)

    assert response.status_code in {HTTPStatus.NOT_FOUND, HTTPStatus.UNPROCESSABLE_ENTITY}
    assert response.json()["code"] in {"delivery_not_in_run", "invalid_identifier"}


def test_passado_o_limite_a_resposta_diz_quando_voltar(client: TestClient) -> None:
    for _ in range(LIMITS.per_run):
        assert _call(client, "get_courier_run").is_success

    refused = _call(client, "get_courier_run")

    assert (refused.status_code, refused.json()["code"]) == (429, "too_many_requests")
    assert refused.headers["retry-after"] == str(RETRY_AFTER)
    assert refused.headers["cache-control"] == "no-store"


def test_a_origem_e_a_da_conexao_e_nao_a_que_o_cabecalho_diz(
    client: TestClient, world: World
) -> None:
    for number in range(3):
        spoofed = {"X-Forwarded-For": f"10.0.0.{number}", "Forwarded": f"for=10.0.0.{number}"}
        _call(client, "get_courier_run", {**_LINK, **spoofed})

    assert {key for key in world.limiter.hits if key.startswith("origin:")} == {"origin:testclient"}
