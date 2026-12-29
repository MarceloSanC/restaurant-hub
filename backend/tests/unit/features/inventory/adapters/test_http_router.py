"""As rotas de inventory sobre os use cases reais e os fakes, sem banco."""

from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.inventory.adapters.inbound.http import router as router_module
from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.inventory.adapters.inbound.http.error_handlers import (
    register_inventory_error_handlers,
)
from tests.fakes.features.inventory.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.inventory.application.support import World

pytestmark = pytest.mark.unit

_ANA = {"Authorization": "Bearer ana"}
_STOCK = "/units/u1/stock/i1"
_UNIT_CALLS = ["authorize(manage_stock,None,u1)", "authorize(manage_stock,t1,u1)"]
_TENANT_CALLS = ["authorize_tenant(manage_tenant,None)", "authorize_tenant(manage_tenant,t1)"]
_RECIPE_CALLS = [
    "authorize_tenant(manage_products,None)",
    "authorize_tenant(manage_products,t1)",
]

# (método, caminho, corpo, status, chamadas ao guard) — a da rota sem tenant, a do use case com.
_ROUTES: dict[str, tuple[str, str, Any, HTTPStatus, list[str]]] = {
    "create_ingredient": (
        "POST",
        "/units/u1/ingredients",
        {"name": "Leite", "measure": "l"},
        HTTPStatus.CREATED,
        _UNIT_CALLS,
    ),
    "rename_ingredient": (
        "PATCH",
        "/ingredients/i1",
        {"name": "Tomate italiano"},
        HTTPStatus.OK,
        _TENANT_CALLS,
    ),
    "delete_ingredient": (
        "DELETE",
        "/units/u1/ingredients/i1",
        None,
        HTTPStatus.NO_CONTENT,
        _UNIT_CALLS,
    ),
    "list_stock": ("GET", "/units/u1/stock", None, HTTPStatus.OK, _UNIT_CALLS),
    "list_stock_entries": ("GET", f"{_STOCK}/entries", None, HTTPStatus.OK, _UNIT_CALLS),
    "record_receipt": (
        "POST",
        f"{_STOCK}/receipts",
        {"quantity": "1"},
        HTTPStatus.CREATED,
        _UNIT_CALLS,
    ),
    "record_loss": (
        "POST",
        f"{_STOCK}/losses",
        {"quantity": "1"},
        HTTPStatus.CREATED,
        _UNIT_CALLS,
    ),
    "record_count": (
        "POST",
        f"{_STOCK}/counts",
        {"counted_quantity": "1"},
        HTTPStatus.CREATED,
        _UNIT_CALLS,
    ),
    "reverse_entry": (
        "POST",
        f"{_STOCK}/reversals",
        {"entry_number": 1},
        HTTPStatus.CREATED,
        _UNIT_CALLS,
    ),
    "get_recipe": ("GET", "/products/p1/recipe", None, HTTPStatus.OK, _RECIPE_CALLS),
    "save_recipe": (
        "PUT",
        "/products/p1/recipe",
        {"items": [{"ingredient_id": "i1", "quantity": "0.25"}], "expected_version": 0},
        HTTPStatus.OK,
        _RECIPE_CALLS,
    ),
    "list_products_without_recipe": (
        "GET",
        "/products-without-recipe",
        None,
        HTTPStatus.OK,
        _RECIPE_CALLS,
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
    register_inventory_error_handlers(app)
    app.dependency_overrides[get_access_guard] = lambda: world.guard
    for name, use_case in world.use_cases().items():
        provider = getattr(router_module, f"_get_{name}")
        app.dependency_overrides[provider] = _provides(use_case)
    with TestClient(app) as test_client:
        yield test_client


def _post(client: TestClient, path: str, body: dict[str, Any]) -> Response:
    response: Response = client.post(f"{_STOCK}/{path}", json=body, headers=_ANA)
    return response


def test_a_tabela_cobre_o_router_inteiro() -> None:
    routes = {r.name for r in router_module.router.routes if isinstance(r, APIRoute)}

    assert routes == set(_ROUTES)


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_rota_autoriza_a_unidade_do_path_e_o_use_case_de_novo(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, status, calls = _ROUTES[name]
    if name == "reverse_entry":
        _post(client, "receipts", {"quantity": "1"})
        world.guard.calls.clear()

    response = client.request(method, path, json=body, headers=_ANA)

    assert response.status_code == status, response.text
    assert world.guard.calls == ["authenticate", *calls]


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_credencial_ou_sem_permissao_a_recusa_sobe_e_nada_e_gravado(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _, calls = _ROUTES[name]
    world.guard.grants.clear()
    world.guard.tenant_grants.clear()

    with pytest.raises(FakeAuthenticationRejected):
        client.request(method, path, json=body)
    with pytest.raises(FakeAuthorizationRejected):
        client.request(method, path, json=body, headers=_ANA)

    assert world.guard.calls == ["authenticate", "authenticate", calls[0]]
    assert [i.name for i in world.ingredients.list_all("t1")] == ["Tomate"]  # type: ignore[arg-type]
    assert world.ingredients.ledger == {}
    assert world.ingredients.recipes == {}


def test_o_fluxo_pela_borda(client: TestClient) -> None:
    recebido = _post(client, "receipts", {"quantity": "2.5", "note": "feira"}).json()
    perdido = _post(client, "losses", {"quantity": "4"}).json()
    estorno = _post(client, "reversals", {"entry_number": 2, "note": "era 0.4"}).json()
    contado = _post(client, "counts", {"counted_quantity": "2"}).json()

    assert recebido == {
        "number": 1,
        "kind": "receipt",
        "delta": "2.500",
        "balance_after": "2.500",
        "negative": False,
        "recorded_by": "ana",
        "recorded_at": "2026-12-28T09:00:00Z",
        "note": "feira",
        "reverses": None,
    }
    assert (perdido["balance_after"], perdido["negative"]) == ("-1.500", True)
    assert (estorno["reverses"], estorno["note"], estorno["delta"]) == (2, "era 0.4", "4.000")
    assert (contado["delta"], contado["balance_after"]) == ("-0.500", "2.000")
    assert client.get("/units/u1/stock", headers=_ANA).json() == [
        {
            "ingredient_id": "i1",
            "name": "Tomate",
            "measure": "kg",
            "balance": "2.000",
            "negative": False,
        }
    ]
    historico = client.get(
        f"{_STOCK}/entries", params={"before": 4, "limit": 2}, headers=_ANA
    ).json()
    assert historico == [estorno, perdido]


@pytest.mark.parametrize("path", ["/units/%20/stock", "/units/u%00/stock", "/units/%00/stock"])
def test_identificador_invalido_no_path_e_422_sem_autorizar(
    client: TestClient, world: World, path: str
) -> None:
    response = client.get(path, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"]


@pytest.mark.parametrize("name", [n for n, r in _ROUTES.items() if "i1" in r[1]])
def test_insumo_invalido_no_path_e_422_sem_autorizar(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, _, _ = _ROUTES[name]

    response = client.request(method, path.replace("i1", "i%00"), json=body, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"]


@pytest.mark.parametrize(
    "params", [{"limit": 10**30}, {"limit": 0}, {"before": 0}, {"before": 2**31}]
)
def test_recorte_extremo_e_422_e_nunca_500(client: TestClient, params: dict[str, int]) -> None:
    response = client.get(f"{_STOCK}/entries", params=params, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_ficha_pela_borda(client: TestClient) -> None:
    rota = "/products/p1/recipe"
    assert client.get("/products-without-recipe", headers=_ANA).json() == [
        {"product_id": "p1", "name": "Moqueca"}
    ]
    assert client.get(rota, headers=_ANA).json() == {"product_id": "p1", "version": 0, "items": []}

    corpo = {"items": [{"ingredient_id": "i1", "quantity": "0.25"}], "expected_version": 0}
    gravada = client.put(rota, json=corpo, headers=_ANA).json()

    assert gravada == {
        "product_id": "p1",
        "version": 1,
        "items": [
            {"ingredient_id": "i1", "name": "Tomate", "measure": "kg", "quantity": "0.250"},
        ],
    }
    assert client.get(rota, headers=_ANA).json() == gravada
    assert client.get("/products-without-recipe", headers=_ANA).json() == []


@pytest.mark.parametrize(
    "corpo",
    [
        {"items": []},
        {"expected_version": 0},
        {"items": [], "expected_version": -1},
        {"items": [], "expected_version": 2**31 - 1},
        {"items": [], "expected_version": "0"},
        {"items": [], "expected_version": 0, "unit_id": "u1"},
        {"items": [{"ingredient_id": "i1", "quantity": 1}], "expected_version": 0},
        {"items": [{"ingredient_id": "i1", "quantity": "1,5"}], "expected_version": 0},
        {"items": [{"ingredient_id": "i1"}], "expected_version": 0},
    ],
)
def test_corpo_de_ficha_fora_da_forma_e_422(
    client: TestClient, world: World, corpo: dict[str, Any]
) -> None:
    response = client.put("/products/p1/recipe", json=corpo, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert world.ingredients.recipes == {}


@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_produto_invalido_no_path_e_422_sem_autorizar(
    client: TestClient, world: World, method: str
) -> None:
    corpo = {"items": [], "expected_version": 0}
    response = client.request(method, "/products/p%00/recipe", json=corpo, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"]
