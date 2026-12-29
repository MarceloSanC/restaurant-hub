"""As rotas sem login sobre os use cases reais e os fakes (Stage 11.4, ADR 11.4.0001)."""

from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.ordering.adapters.inbound.http import public_router as module
from restaurant_hub.features.ordering.adapters.inbound.http.error_handlers import (
    register_ordering_error_handlers,
)
from tests.fakes.features.ordering.fake_request_limiter import RETRY_AFTER
from tests.unit.features.ordering.application.support import (
    BUSY,
    LIMITS,
    O1,
    OFF,
    World,
    seed_code,
)

pytestmark = pytest.mark.unit

_ITEM = {"product_id": "p1", "quantity": 2, "note": "sem coentro"}
_ROUTES = {
    "get_customer_menu": ("GET", "/table-ordering/menu"),
    "get_customer_orders": ("GET", "/table-ordering/orders"),
    "place_customer_order": ("POST", "/table-ordering/orders"),
}
_CODE = {"Table-Code": seed_code(BUSY).value}


@pytest.fixture
def world() -> World:
    return World()


def _provides(use_case: object) -> Callable[[], object]:
    return lambda: use_case


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(module.router)
    register_ordering_error_handlers(app)
    use_cases = world.use_cases()
    for name in _ROUTES:
        app.dependency_overrides[getattr(module, f"_get_{name}")] = _provides(use_cases[name])
    with TestClient(app) as test_client:
        yield test_client


def _order(**changed: object) -> dict[str, Any]:
    return {"visit_id": "s1", "request_id": str(uuid4()), "items": [_ITEM], **changed}


def _call(client: TestClient, name: str, headers: dict[str, str] | None = None) -> Response:
    method, path = _ROUTES[name]
    body = _order() if method == "POST" else None
    response: Response = client.request(
        method, path, json=body, headers=_CODE if headers is None else headers
    )
    return response


def test_as_tres_rotas_e_so_elas_e_nenhuma_diz_de_que_mesa_se_trata() -> None:
    routes = {
        route.name: (*sorted(route.methods or ()), route.path)
        for route in module.router.routes
        if isinstance(route, APIRoute)
    }

    assert routes == _ROUTES


def test_o_que_o_cliente_ve(client: TestClient) -> None:
    menu = _call(client, "get_customer_menu").json()
    assert menu == {
        "table_name": "2",
        "visit_id": "s1",
        "groups": [
            {
                "name": "Pratos",
                "products": [
                    {
                        "product_id": "p1",
                        "name": "Moqueca",
                        "description": None,
                        "price": "89.90",
                        "sold_out": False,
                    },
                    {
                        "product_id": "p2",
                        "name": "Suco",
                        "description": None,
                        "price": "7.50",
                        "sold_out": False,
                    },
                ],
            }
        ],
    }

    placed = client.post("/table-ordering/orders", json=_order(), headers=_CODE)
    assert placed.status_code == HTTPStatus.CREATED, placed.text
    assert placed.json() == {
        "items": [
            {
                "name": "Moqueca",
                "unit_price": "89.90",
                "quantity": 2,
                "note": "sem coentro",
                "total": "179.80",
            }
        ],
        "total": "179.80",
        "placed_at": "2026-12-28T20:00:00Z",
        "status": "received",
    }

    seen = _call(client, "get_customer_orders").json()
    assert set(seen) == {"table_name", "visit_id", "orders", "total"}
    assert placed.json() in seen["orders"]
    assert (len(seen["orders"]), seen["total"]) == (2, "189.80")


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_codigo_valido_a_resposta_e_uma_so_e_nao_fica_em_cache(
    client: TestClient, world: World, name: str
) -> None:
    refusals = [
        _call(client, name, headers)
        for headers in (
            {},
            {"Table-Code": ""},
            {"Table-Code": "n" * 22},
            {"Table-Code": "x" * 5000},
            {"Table-Code": seed_code(OFF).value},
            # O token da equipe não abre esta porta.
            {"Authorization": "Bearer ana"},
        )
    ]
    world.modules.enabled.clear()
    refusals.append(_call(client, name))

    assert {r.status_code for r in refusals} == {HTTPStatus.NOT_FOUND}
    assert len({r.text for r in refusals}) == 1
    assert refusals[0].json()["code"] == "table_not_available"
    assert {r.headers["cache-control"] for r in refusals} == {"no-store"}
    assert set(world.store.orders) == {O1}
    assert world.guard.calls == []


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_resposta_boa_tambem_nao_fica_em_cache(client: TestClient, name: str) -> None:
    response = _call(client, name)

    assert response.is_success, response.text
    assert response.headers["cache-control"] == "no-store"


def test_o_envio_repetido_responde_o_mesmo_e_grava_uma_vez(
    client: TestClient, world: World
) -> None:
    body = _order()
    answers = [client.post("/table-ordering/orders", json=body, headers=_CODE) for _ in range(3)]

    assert {r.status_code for r in answers} == {HTTPStatus.CREATED}
    assert len({r.text for r in answers}) == 1
    assert len(world.store.orders) == 2  # noqa: PLR2004

    other = {**body, "items": [{**_ITEM, "quantity": 3}]}
    reused = client.post("/table-ordering/orders", json=other, headers=_CODE)
    assert (reused.status_code, reused.json()["code"]) == (409, "order_request_reused")


@pytest.mark.parametrize(
    ("changed", "refusal"),
    [
        ({"visit_id": "outro"}, (409, "table_service_closed")),
        ({"items": []}, (422, "invalid_order")),
        ({"items": [{**_ITEM, "product_id": "p\x00"}]}, (409, "product_not_on_menu")),
        ({"items": [{**_ITEM, "quantity": 0}]}, (422, "invalid_order_item")),
    ],
)
def test_as_recusas_do_pedido(
    client: TestClient, world: World, changed: dict[str, object], refusal: tuple[int, str]
) -> None:
    response = client.post("/table-ordering/orders", json=_order(**changed), headers=_CODE)

    assert (response.status_code, response.json()["code"]) == refusal
    assert set(world.store.orders) == {O1}


def test_passado_o_limite_a_resposta_diz_quando_voltar(client: TestClient) -> None:
    for _ in range(LIMITS.per_table):
        assert _call(client, "get_customer_orders").is_success

    refused = _call(client, "get_customer_orders")

    assert (refused.status_code, refused.json()["code"]) == (429, "too_many_requests")
    assert refused.headers["retry-after"] == str(RETRY_AFTER)


def test_a_origem_e_a_da_conexao_e_nao_a_que_o_cabecalho_diz(
    client: TestClient, world: World
) -> None:
    for number in range(3):
        spoofed = {"X-Forwarded-For": f"10.0.0.{number}", "Forwarded": f"for=10.0.0.{number}"}
        _call(client, "get_customer_menu", {**_CODE, **spoofed})

    assert {key for key in world.limiter.hits if key.startswith("origin:")} == {"origin:testclient"}


@pytest.mark.parametrize(
    ("host", "counted_as"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("fe80::1%eth0", "fe80::/64"),
        ("testclient", "testclient"),
        (None, "unknown"),
    ],
)
def test_a_origem_ipv6_e_a_rede_do_assinante(host: str | None, counted_as: str) -> None:
    assert module.origin_of(host) == counted_as
