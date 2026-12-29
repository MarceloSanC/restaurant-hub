"""As rotas de pos sobre os use cases reais e os fakes, sem banco."""

from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.pos.adapters.inbound.http import router as router_module
from restaurant_hub.features.pos.adapters.inbound.http.dependencies import (
    MAX_FILE_BYTES,
    get_access_guard,
    sales_file_content,
)
from restaurant_hub.features.pos.adapters.inbound.http.error_handlers import (
    register_pos_error_handlers,
)
from restaurant_hub.features.pos.application.errors import (
    SalesFeedBusyError,
    SalesFeedCredentialsRefusedError,
    SalesFeedUnavailableError,
    SalesFeedUnexpectedAnswerError,
    SalesFileTooLargeError,
)
from restaurant_hub.features.pos.application.ports.out.access_guard import AuthorizedScope
from tests.contract.features.pos.support import D1, D2, T1, U1, sales_day, sold
from tests.fakes.features.pos.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.fakes.features.pos.in_memory_sales_feed import FeedSale
from tests.unit.features.pos.application.support import World, sheet

pytestmark = pytest.mark.unit

_ANA = {"Authorization": "Bearer ana"}
_SALES = "/units/u1/sales"
_SHEET = sheet("01/12/2026;1;Café;0,5;13,9", "01/12/2026;2;Pão;1;0,10")

_CONNECTION = "/pos/connection"
_SHOP = "/units/u1/pos-shop"
_KEYS = {"access_key": "chave-nova", "secret_key": "segredo-novo"}

_ROUTES: dict[str, tuple[str, str]] = {
    "import_sales_file": ("POST", f"{_SALES}/imports"),
    "read_sales_day": ("GET", f"{_SALES}/days/2026-12-01"),
    "read_sales_month": ("GET", f"{_SALES}?month=2026-12"),
    "sync_sales": ("POST", f"{_SALES}/syncs"),
    "read_pos_connection": ("GET", _CONNECTION),
    "save_pos_credentials": ("PUT", f"{_CONNECTION}/credentials"),
    "delete_pos_credentials": ("DELETE", f"{_CONNECTION}/credentials"),
    "list_pos_shops": ("GET", "/pos/shops"),
    "link_unit_shop": ("PUT", _SHOP),
    "unlink_unit_shop": ("DELETE", _SHOP),
}
_BODIES: dict[str, dict[str, Any]] = {
    "import_sales_file": {"content": _SHEET},
    "sync_sales": {"json": {"first_day": "2026-12-01", "last_day": "2026-12-02"}},
    "save_pos_credentials": {"json": _KEYS},
    "link_unit_shop": {"json": {"shop_id": "loja-2"}},
}
_OF_UNIT = sorted(name for name, (_, path) in _ROUTES.items() if "/u1/" in path)
_TENANT = "authorize_tenant(manage_pos_connection,{})"


def _authorization(name: str, tenant: str | None) -> str:
    if name not in _OF_UNIT:
        return _TENANT.format(tenant)
    permission = "manage_pos_connection" if name.endswith("unit_shop") else "manage_sales"
    return f"authorize({permission},{tenant},u1)"


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = FastAPI()
    app.include_router(router_module.router)
    register_pos_error_handlers(app)

    @app.exception_handler(FakeAuthenticationRejected)
    @app.exception_handler(FakeAuthorizationRejected)
    async def refuse(request: object, exc: Exception) -> JSONResponse:
        status = 401 if isinstance(exc, FakeAuthenticationRejected) else 403
        return JSONResponse(status_code=status, content={})

    def provide(value: object) -> Callable[[], object]:
        return lambda: value

    app.dependency_overrides[get_access_guard] = provide(world.guard)
    use_cases = world.use_cases()
    for name in _ROUTES:
        use_case = use_cases[name]
        app.dependency_overrides[getattr(router_module, f"_get_{name}")] = provide(use_case)
    with TestClient(app) as test_client:
        yield test_client


def _call(client: TestClient, name: str, headers: dict[str, str] = _ANA) -> Response:
    method, path = _ROUTES[name]
    response: Response = client.request(method, path, headers=headers, **_BODIES.get(name, {}))
    return response


def test_a_tabela_cobre_o_router() -> None:
    routes = {route.name for route in router_module.router.routes if isinstance(route, APIRoute)}
    assert routes == set(_ROUTES)


def test_o_caminho_feliz_com_dinheiro_e_quantidade_em_texto(
    world: World, client: TestClient
) -> None:
    imported = _call(client, "import_sales_file")
    world.authors.set_name(T1, "ana", "Ana")
    day = _call(client, "read_sales_day")
    month = _call(client, "read_sales_month")

    assert [r.status_code for r in (imported, day, month)] == [HTTPStatus.OK] * 3
    assert imported.json() == {
        "days": [{"day": "2026-12-01", "replaced": False, "product_count": 2, "amount": "14.00"}]
    }
    assert day.json() == {
        "day": "2026-12-01",
        "source": "file",
        "imported_by": "ana",
        "imported_by_name": "Ana",
        "imported_at": "2026-12-28T09:30:15.123456Z",
        "amount": "14.00",
        "products": [
            {
                "product_code": "1",
                "product_name": "Café",
                "quantity": "0.500",
                "amount": "13.90",
            },
            {"product_code": "2", "product_name": "Pão", "quantity": "1.000", "amount": "0.10"},
        ],
    }
    assert month.json() == {
        "month": "2026-12",
        "amount": "14.00",
        "days": [
            {
                "day": "2026-12-01",
                "source": "file",
                "imported_at": "2026-12-28T09:30:15.123456Z",
                "product_count": 2,
                "amount": "14.00",
            }
        ],
    }


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_rota_autoriza_e_o_use_case_autoriza_de_novo(
    client: TestClient, world: World, name: str
) -> None:
    _call(client, "import_sales_file")
    world.guard.calls.clear()

    assert _call(client, name).is_success
    assert world.guard.calls == [
        "authenticate",
        _authorization(name, None),
        _authorization(name, "t1"),
    ]


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_sem_credencial_401_e_sem_permissao_403(
    client: TestClient, world: World, name: str
) -> None:
    before = (dict(world.credentials.stored), dict(world.links.stored))
    assert _call(client, name, {}).status_code == HTTPStatus.UNAUTHORIZED
    world.revoke()
    assert _call(client, name).status_code == HTTPStatus.FORBIDDEN
    assert world.sales.stored == {}
    assert (world.credentials.stored, world.links.stored) == before
    assert world.feed.calls == []


@pytest.mark.parametrize("name", _OF_UNIT)
@pytest.mark.parametrize("unit", ["%00", "%20"])
def test_unidade_malformada_e_422_antes_do_guard(
    client: TestClient, world: World, name: str, unit: str
) -> None:
    method, path = _ROUTES[name]
    response = client.request(
        method, path.replace("u1", unit), headers=_ANA, **_BODIES.get(name, {})
    )

    assert (response.status_code, response.json()["code"]) == (422, "invalid_identifier")
    assert world.guard.calls == ["authenticate"]


def test_o_arquivo_no_limite_e_lido_e_um_byte_a_mais_e_413(client: TestClient) -> None:
    exact = _SHEET + b"\n" * (MAX_FILE_BYTES - len(_SHEET))
    path = _ROUTES["import_sales_file"][1]

    assert client.post(path, content=exact, headers=_ANA).status_code == HTTPStatus.OK
    refused = client.post(path, content=exact + b"\n", headers=_ANA)
    assert (refused.status_code, refused.json()["code"]) == (413, "sales_file_too_large")
    assert "2048 KB" in refused.json()["detail"]


async def test_quem_passa_do_limite_nao_e_lido_ate_o_fim() -> None:
    received = 0

    async def endless() -> dict[str, Any]:
        nonlocal received
        received += 1
        return {"type": "http.request", "body": b"x" * (1024 * 1024), "more_body": True}

    request = Request({"type": "http"}, endless)
    with pytest.raises(SalesFileTooLargeError):
        await sales_file_content(request, AuthorizedScope(T1, U1, "ana"))
    assert received == 3  # noqa: PLR2004 — 2 MB cabem; o terceiro passa


def test_quem_nao_pode_importar_nao_faz_o_servidor_receber_o_arquivo(
    client: TestClient, world: World
) -> None:
    world.guard.grants.clear()
    too_large = b"x" * (MAX_FILE_BYTES + 1)

    response = client.post(_ROUTES["import_sales_file"][1], content=too_large, headers=_ANA)

    assert response.status_code == HTTPStatus.FORBIDDEN


@pytest.mark.parametrize(
    "path",
    [
        f"{_SALES}/days/2026-13-01",
        f"{_SALES}/days/01-12-2026",
        _SALES,
        f"{_SALES}?month=2026-13",
        f"{_SALES}?month=2026-00",
        f"{_SALES}?month=0000-01",
        f"{_SALES}?month=2026-1",
        f"{_SALES}?month=2026-12-01",
        f"{_SALES}?month=٢٠٢٦-12",
    ],
)
def test_data_malformada_e_422(client: TestClient, path: str) -> None:
    assert client.get(path, headers=_ANA).status_code == HTTPStatus.UNPROCESSABLE_ENTITY


@pytest.mark.parametrize("month", ["1000-01", "9999-12"])
def test_os_meses_das_pontas_nao_quebram(client: TestClient, month: str) -> None:
    response = client.get(f"{_SALES}?month={month}", headers=_ANA)

    assert response.json() == {"month": month, "amount": "0.00", "days": []}


def test_o_dia_nao_importado_e_404(client: TestClient) -> None:
    response = _call(client, "read_sales_day")

    assert (response.status_code, response.json()["code"]) == (404, "sales_day_not_found")


def test_o_openapi_declara_o_corpo_csv(client: TestClient) -> None:
    document: dict[str, Any] = client.get("/openapi.json").json()
    operation = document["paths"]["/units/{unit_id}/sales/imports"]["post"]

    assert operation["requestBody"]["required"] is True
    assert set(operation["requestBody"]["content"]) == {"text/csv"}
    assert [parameter["name"] for parameter in operation["parameters"]] == ["unit_id"]


def test_a_situacao_da_ligacao_nunca_traz_a_chave(client: TestClient, world: World) -> None:
    saved = _call(client, "save_pos_credentials")
    connection = _call(client, "read_pos_connection")

    assert (saved.status_code, saved.content) == (HTTPStatus.NO_CONTENT, b"")
    assert connection.json() == {
        "connected": True,
        "saved_at": "2026-12-28T09:30:15.123456Z",
        "links": [
            {
                "unit_id": "u1",
                "shop_id": "loja-1",
                "shop_name": "Centro",
                "linked_at": "2026-12-28T09:30:15.123456Z",
            }
        ],
    }

    assert _call(client, "delete_pos_credentials").status_code == HTTPStatus.NO_CONTENT
    assert _call(client, "unlink_unit_shop").status_code == HTTPStatus.NO_CONTENT
    assert _call(client, "read_pos_connection").json() == {
        "connected": False,
        "saved_at": None,
        "links": [],
    }


def test_listar_ligar_e_sincronizar(client: TestClient, world: World) -> None:
    world.feed.sales = [FeedSale("loja-2", D1, (sold("1", "2", "20"),))]
    world.sales.replace_days(T1, U1, [sales_day(D2, sold("1"))])

    assert _call(client, "list_pos_shops").json() == {
        "shops": [
            {"shop_id": "loja-1", "name": "Centro", "active": True},
            {"shop_id": "loja-2", "name": "Praia", "active": False},
        ]
    }
    assert _call(client, "link_unit_shop").json() == {
        "unit_id": "u1",
        "shop_id": "loja-2",
        "shop_name": "Praia",
        "linked_at": "2026-12-28T09:30:15.123456Z",
    }
    assert _call(client, "sync_sales").json() == {
        "days": [{"day": "2026-12-01", "replaced": False, "product_count": 1, "amount": "20.00"}],
        "kept_days": ["2026-12-02"],
        "refund_count": 0,
        "unmatched_sale_count": 0,
    }


@pytest.mark.parametrize(
    ("name", "body"),
    [
        ("save_pos_credentials", {"access_key": "chave-nova"}),
        ("save_pos_credentials", {**_KEYS, "outra": "chave-nova"}),
        ("save_pos_credentials", {"access_key": "chave nova", "secret_key": "segredo-novo"}),
        ("save_pos_credentials", {"access_key": "chave-nova" * 51, "secret_key": "segredo-novo"}),
        ("link_unit_shop", {"shop_id": ""}),
        ("link_unit_shop", {"shop_id": "x" * 201}),
        ("sync_sales", {"first_day": "2026-12-01"}),
        ("sync_sales", {"first_day": 1, "last_day": 1}),
        ("sync_sales", {"first_day": "2026-12-01T00:00:00", "last_day": "2026-12-01"}),
        ("sync_sales", {"first_day": "2026-02-30", "last_day": "2026-03-01"}),
        ("sync_sales", {"first_day": "20261201", "last_day": "20261201"}),
        ("sync_sales", {"first_day": "2026-12-02", "last_day": "2026-12-01"}),
    ],
)
def test_corpo_malformado_e_422_e_nada_acontece(
    client: TestClient, world: World, name: str, body: dict[str, Any]
) -> None:
    before = (dict(world.credentials.stored), dict(world.links.stored))
    method, path = _ROUTES[name]

    response = client.request(method, path, json=body, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert (world.credentials.stored, world.links.stored) == before
    assert (world.sales.stored, world.feed.calls) == ({}, [])


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (SalesFeedCredentialsRefusedError("x"), 409, "sales_feed_credentials_refused"),
        (SalesFeedBusyError("x"), 503, "sales_feed_busy"),
        (SalesFeedUnavailableError("x"), 503, "sales_feed_unavailable"),
        (SalesFeedUnexpectedAnswerError("x"), 502, "sales_feed_unexpected_answer"),
    ],
)
def test_a_falha_do_pdv_tem_status_e_code_e_nao_grava(
    client: TestClient, world: World, failure: Exception, status: int, code: str
) -> None:
    world.feed.failure = failure

    for name in ("list_pos_shops", "link_unit_shop", "sync_sales"):
        response = _call(client, name)
        assert (response.status_code, response.json()["code"]) == (status, code)
    assert world.sales.stored == {}


def test_o_openapi_nao_tem_a_chave_em_nenhuma_resposta(client: TestClient) -> None:
    document: dict[str, Any] = client.get("/openapi.json").json()
    with_key = {
        name
        for name, schema in document["components"]["schemas"].items()
        if {"access_key", "secret_key"} & set(schema.get("properties", {}))
    }

    assert with_key == {"SavePosCredentialsRequest"}
