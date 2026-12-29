"""As rotas de ordering sobre os use cases reais e os fakes, sem banco."""

import copy
from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from restaurant_hub.features.ordering.adapters.inbound.http import router as router_module
from restaurant_hub.features.ordering.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.ordering.adapters.inbound.http.error_handlers import (
    register_ordering_error_handlers,
)
from tests.fakes.features.ordering.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.ordering.application.support import T1, World

pytestmark = pytest.mark.unit

_ANA = {"Authorization": "Bearer ana"}
_ITEM = {"product_id": "p1", "quantity": 2}

# nome → (método, caminho, corpo, status, permissão). `m1` livre; `m2` ocupada, com `s1` e `o1`.
_ROUTES: dict[str, tuple[str, str, Any, HTTPStatus, str]] = {
    "list_tables": ("GET", "/units/u1/tables", None, HTTPStatus.OK, "operate_ordering"),
    "create_table": (
        "POST",
        "/units/u1/tables",
        {"name": "9"},
        HTTPStatus.CREATED,
        "manage_tables",
    ),
    "update_table": (
        "PATCH",
        "/units/u1/tables/m1",
        {"name": "Varanda"},
        HTTPStatus.OK,
        "manage_tables",
    ),
    "rotate_table_code": (
        "POST",
        "/units/u1/tables/m1/code",
        None,
        HTTPStatus.OK,
        "manage_tables",
    ),
    "open_table_service": (
        "POST",
        "/units/u1/tables/m1/services",
        None,
        HTTPStatus.CREATED,
        "operate_ordering",
    ),
    "get_table_service": (
        "GET",
        "/units/u1/table-services/s1",
        None,
        HTTPStatus.OK,
        "operate_ordering",
    ),
    "close_table_service": (
        "POST",
        "/units/u1/table-services/s1/close",
        None,
        HTTPStatus.CONFLICT,  # `o1` está por entregar
        "operate_ordering",
    ),
    "place_order": (
        "POST",
        "/units/u1/table-services/s1/orders",
        {"items": [_ITEM]},
        HTTPStatus.CREATED,
        "operate_ordering",
    ),
    "list_kitchen_queue": (
        "GET",
        "/units/u1/kitchen-queue",
        None,
        HTTPStatus.OK,
        "operate_ordering",
    ),
    "change_order_status": (
        "PATCH",
        "/units/u1/orders/o1",
        {"status": "preparing", "expected_version": 1},
        HTTPStatus.OK,
        "operate_ordering",
    ),
}


@pytest.fixture
def world() -> World:
    return World()


def _provides(use_case: object) -> Callable[[], object]:
    return lambda: use_case


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router_module.router)
    register_ordering_error_handlers(app)
    app.dependency_overrides[get_access_guard] = lambda: world.guard
    use_cases = world.use_cases()
    for name in _ROUTES:
        provider = getattr(router_module, f"_get_{name}")
        app.dependency_overrides[provider] = _provides(use_cases[name])
    with TestClient(app) as test_client:
        yield test_client


def _json(client: TestClient, method: str, path: str, body: object = None) -> Any:  # noqa: ANN401
    response = client.request(method, f"/units/u1{path}", json=body, headers=_ANA)
    assert response.is_success, response.text
    return response.json()


def test_a_tabela_cobre_o_router_inteiro() -> None:
    routes = {r.name for r in router_module.router.routes if isinstance(r, APIRoute)}

    assert routes == set(_ROUTES)


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_rota_autoriza_a_unidade_do_path_e_o_use_case_de_novo(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, status, permission = _ROUTES[name]

    response = client.request(method, path, json=body, headers=_ANA)

    assert response.status_code == status, response.text
    assert world.guard.calls == [
        "authenticate",
        f"authorize({permission},None,u1)",
        f"authorize({permission},t1,u1)",
    ]


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_credencial_ou_sem_permissao_a_recusa_sobe_e_nada_e_gravado(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _, permission = _ROUTES[name]
    # Só a permissão da rota sai: a outra, concedida, não pode servir no lugar dela.
    world.guard.grants = {g for g in world.guard.grants if g[0] != permission}
    before = copy.deepcopy(vars(world.store))

    with pytest.raises(FakeAuthenticationRejected):
        client.request(method, path, json=body)
    with pytest.raises(FakeAuthorizationRejected):
        client.request(method, path, json=body, headers=_ANA)

    assert world.guard.calls == [
        "authenticate",
        "authenticate",
        f"authorize({permission},None,u1)",
    ]
    assert repr(vars(world.store)) == repr(before)


def test_o_fluxo_pela_borda(world: World, client: TestClient) -> None:
    mesa = _json(client, "POST", "/tables", {"name": "9"})
    assert set(mesa) == {"table_id", "name", "code", "active"}
    aberto = _json(client, "POST", f"/tables/{mesa['table_id']}/services")
    conta = f"/table-services/{aberto['service_id']}"
    pedido = _json(client, "POST", f"{conta}/orders", {"items": [{**_ITEM, "note": "sem coentro"}]})

    assert pedido == {
        "order_id": pedido["order_id"],
        "service_id": aberto["service_id"],
        "table_id": mesa["table_id"],
        "author_kind": "attendant",
        "author_id": "ana",
        "items": [
            {
                **_ITEM,
                "name": "Moqueca",
                "unit_price": "89.90",
                "note": "sem coentro",
                "total": "179.80",
            }
        ],
        "total": "179.80",
        "placed_at": "2026-12-28T20:00:00Z",
        "status": "received",
        "status_changed_by": None,
        "status_changed_at": None,
        "version": 1,
    }
    world.authors.set_name(T1, "ana", "Ana")
    lido = {**pedido, "author_name": "Ana"}
    assert {"table_name": "9", "order": lido} in _json(client, "GET", "/kitchen-queue")

    for versao, estado in enumerate(("preparing", "ready", "delivered"), start=1):
        mudado = _json(
            client,
            "PATCH",
            f"/orders/{pedido['order_id']}",
            {"status": estado, "expected_version": versao},
        )
        assert (mudado["status"], mudado["version"]) == (estado, versao + 1)
        assert mudado["status_changed_by"] == "ana"
    assert _json(client, "GET", conta) == {
        "service": aberto,
        "table_name": "9",
        "orders": [{**mudado, "author_name": "Ana"}],
        "total": "179.80",
    }

    fechado = _json(client, "POST", f"{conta}/close")
    assert fechado == {**aberto, "closed_by": "ana", "closed_at": "2026-12-28T20:00:00Z"}


def test_a_lista_mostra_as_ocupadas_e_as_desativadas(client: TestClient) -> None:
    mesas = {mesa["name"]: mesa for mesa in _json(client, "GET", "/tables")}

    assert {n: (m["active"], m["open_service"] is not None) for n, m in mesas.items()} == {
        "1": (True, False),
        "2": (True, True),
        "3": (False, False),
    }
    assert mesas["2"]["open_service"]["service_id"] == "s1"


def test_editar_a_mesa_muda_so_o_que_veio(client: TestClient) -> None:
    antes = _json(client, "GET", "/tables")[0]
    renomeada = _json(client, "PATCH", "/tables/m1", {"name": "Varanda"})
    desativada = _json(client, "PATCH", "/tables/m1", {"active": False})
    trocada = _json(client, "POST", "/tables/m1/code")

    assert (renomeada["name"], renomeada["active"]) == ("Varanda", True)
    assert (desativada["name"], desativada["active"]) == ("Varanda", False)
    assert antes["code"] == desativada["code"] != trocada["code"]


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_identificador_invalido_no_path_e_422_sem_autorizar(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _, _ = _ROUTES[name]
    ids = [part for part in path.split("/") if part in {"u1", "m1", "s1", "o1"}]

    for identifier in ids:
        world.guard.calls.clear()
        response = client.request(
            method, path.replace(f"/{identifier}", "/x%00"), json=body, headers=_ANA
        )
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, response.text
        assert response.json()["code"] == "invalid_identifier"
        assert world.guard.calls == ["authenticate"]


@pytest.mark.parametrize(
    ("item", "refusal"),
    [
        ({"quantity": 0}, (422, "invalid_order_item")),
        ({"quantity": 10**30}, (422, "invalid_order_item")),
        ({"note": "x\x00"}, (422, "invalid_order_item")),
        ({"product_id": "p\x00"}, (409, "product_not_on_menu")),
        ({"product_id": "de outra unidade"}, (409, "product_not_on_menu")),
    ],
)
def test_item_recusado(
    client: TestClient, item: dict[str, object], refusal: tuple[int, str]
) -> None:
    response = client.post(
        "/units/u1/table-services/s1/orders", json={"items": [{**_ITEM, **item}]}, headers=_ANA
    )

    assert (response.status_code, response.json()["code"]) == refusal


@pytest.mark.parametrize("version", [0, -1, 2, 10**30])
def test_versao_que_nao_e_a_gravada_e_409(client: TestClient, version: int) -> None:
    response = client.patch(
        "/units/u1/orders/o1",
        json={"status": "preparing", "expected_version": version},
        headers=_ANA,
    )

    assert (response.status_code, response.json()["code"]) == (409, "order_version_conflict")


def test_o_envio_repetido_responde_o_mesmo_pedido(client: TestClient) -> None:
    path = "/units/u1/table-services/s1/orders"
    body = {"items": [_ITEM], "request_id": "6f1c1f0e-6a55-4d5c-9a53-0d8f6f1f2a11"}
    first = client.post(path, json=body, headers=_ANA)

    again = client.post(path, json=body, headers=_ANA)
    other = client.post(path, json={**body, "items": [_ITEM, _ITEM]}, headers=_ANA)
    malformed = client.post(path, json={**body, "request_id": "1"}, headers=_ANA)

    assert (first.status_code, again.status_code) == (HTTPStatus.CREATED, HTTPStatus.CREATED)
    assert again.json() == first.json()
    assert (other.status_code, other.json()["code"]) == (409, "order_request_reused")
    assert malformed.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
