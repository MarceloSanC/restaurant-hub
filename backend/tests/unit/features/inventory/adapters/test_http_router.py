"""As rotas de inventory sobre os use cases reais e os fakes, sem banco."""

from collections.abc import Callable, Iterator
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx import Response

from restaurant_hub.features.inventory.adapters.inbound.http import (
    invoices_router,
    replenishment_router,
    sales_depletions_router,
)
from restaurant_hub.features.inventory.adapters.inbound.http import router as router_module
from restaurant_hub.features.inventory.adapters.inbound.http.dependencies import get_access_guard
from restaurant_hub.features.inventory.adapters.inbound.http.error_handlers import (
    register_inventory_error_handlers,
)
from restaurant_hub.features.inventory.application.ports.out.invoice_reader import (
    MAX_INVOICE_BYTES,
)
from tests.fakes.features.inventory.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.fakes.features.inventory.nfe_builder import SUPPLIER, Line, access_key, nfe
from tests.fakes.shared.fake_id_generator import FakeIdGenerator
from tests.unit.features.inventory.application.support import T1, World

pytestmark = pytest.mark.unit

_ANA = {"Authorization": "Bearer ana"}
_STOCK = "/units/u1/stock/i1"
_INVOICES = "/units/u1/invoices"
_DEPLETION = "/units/u1/sales-depletions/2026-12-27"
_FIRST_ID = FakeIdGenerator().next_id()
_XML = nfe().encode()
_LINK = {
    "supplier_tax_id": SUPPLIER,
    "item_code": "TOM-01",
    "item_unit": "CX",
    "ingredient_id": "i1",
    "factor": "20",
}
_MARK = {
    "supplier_tax_id": SUPPLIER,
    "item_code": "FRETE",
    "item_unit": "UN",
    "not_stock": True,
}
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
    "preview_invoice": ("POST", f"{_INVOICES}/preview", _XML, HTTPStatus.OK, _UNIT_CALLS),
    "receive_invoice": ("POST", _INVOICES, _XML, HTTPStatus.CREATED, _UNIT_CALLS),
    "list_invoices": ("GET", _INVOICES, None, HTTPStatus.OK, _UNIT_CALLS),
    "reverse_invoice": (
        "POST",
        f"{_INVOICES}/{_FIRST_ID}/reversals",
        {},
        HTTPStatus.CREATED,
        _UNIT_CALLS,
    ),
    "link_supplier_item": (
        "PUT",
        "/units/u1/supplier-items",
        _LINK,
        HTTPStatus.OK,
        _UNIT_CALLS,
    ),
    "set_not_stock": (
        "PUT",
        "/units/u1/supplier-items/not-stock",
        _MARK,
        HTTPStatus.OK,
        _UNIT_CALLS,
    ),
    "deplete_sales_day": ("PUT", _DEPLETION, None, HTTPStatus.OK, _UNIT_CALLS),
    "get_sales_depletion": ("GET", _DEPLETION, None, HTTPStatus.OK, _UNIT_CALLS),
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
    # Stage 9.7.
    "list_reorder_points": ("GET", "/units/u1/reorder-points", None, HTTPStatus.OK, _UNIT_CALLS),
    "set_reorder_point": (
        "PUT",
        f"{_STOCK}/reorder-point",
        {"quantity": "1"},
        HTTPStatus.OK,
        _UNIT_CALLS,
    ),
    "clear_reorder_point": (
        "DELETE",
        f"{_STOCK}/reorder-point",
        None,
        HTTPStatus.NO_CONTENT,
        _UNIT_CALLS,
    ),
    "get_stock_alert": ("GET", "/units/u1/stock-alert", None, HTTPStatus.OK, _UNIT_CALLS),
    "set_stock_alert": (
        "PUT",
        "/units/u1/stock-alert",
        {"enabled": True},
        HTTPStatus.OK,
        _UNIT_CALLS,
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
    app.include_router(invoices_router.router)
    app.include_router(sales_depletions_router.router)
    app.include_router(replenishment_router.router)
    register_inventory_error_handlers(app)
    app.dependency_overrides[get_access_guard] = lambda: world.guard
    for name, use_case in world.use_cases().items():
        modules = (router_module, invoices_router, sales_depletions_router, replenishment_router)
        provider = next(getattr(m, f"_get_{name}") for m in modules if hasattr(m, f"_get_{name}"))
        app.dependency_overrides[provider] = _provides(use_case)
    with TestClient(app) as test_client:
        yield test_client


def _send(
    client: TestClient,
    method: str,
    path: str,
    body: object,
    headers: dict[str, str] | None = None,
) -> Response:
    """O corpo de uma nota é o arquivo; o das outras rotas, JSON."""
    if isinstance(body, bytes):
        enviada: Response = client.request(method, path, content=body, headers=headers)
    else:
        enviada = client.request(method, path, json=body, headers=headers)
    return enviada


def _post(client: TestClient, path: str, body: dict[str, Any]) -> Response:
    response: Response = client.post(f"{_STOCK}/{path}", json=body, headers=_ANA)
    return response


def test_a_tabela_cobre_o_router_inteiro() -> None:
    modulos = (router_module, invoices_router, sales_depletions_router, replenishment_router)
    todas = [rota for modulo in modulos for rota in modulo.router.routes]
    routes = {r.name for r in todas if isinstance(r, APIRoute)}

    assert routes == set(_ROUTES)


@pytest.mark.parametrize("name", sorted(_ROUTES))
def test_a_rota_autoriza_a_unidade_do_path_e_o_use_case_de_novo(
    client: TestClient, world: World, name: str
) -> None:
    method, path, body, status, calls = _ROUTES[name]
    if name == "reverse_entry":
        _post(client, "receipts", {"quantity": "1"})
    if name in {"receive_invoice", "reverse_invoice"}:
        client.put("/units/u1/supplier-items", json=_LINK, headers=_ANA)
    if name in {"deplete_sales_day", "get_sales_depletion"}:
        world.import_sales()
    if name == "reverse_invoice":
        client.post(_INVOICES, content=_XML, headers=_ANA)
    world.guard.calls.clear()

    response = _send(client, method, path, body, headers=_ANA)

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
        _send(client, method, path, body)
    with pytest.raises(FakeAuthorizationRejected):
        _send(client, method, path, body, headers=_ANA)

    assert world.guard.calls == ["authenticate", "authenticate", calls[0]]
    assert [i.name for i in world.ingredients.list_all("t1")] == ["Tomate"]  # type: ignore[arg-type]
    assert world.ingredients.ledger == {}
    assert world.ingredients.recipes == {}
    assert world.points.list_by_unit("t1", "u1") == ()  # type: ignore[arg-type]
    assert world.alerts.list_subscribers("t1", "u1") == frozenset()  # type: ignore[arg-type]


def test_o_fluxo_pela_borda(world: World, client: TestClient) -> None:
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
        "invoice_id": None,
        "sales_day": None,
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
    world.authors.set_name(T1, "ana", "Ana")
    historico = client.get(
        f"{_STOCK}/entries", params={"before": 4, "limit": 2}, headers=_ANA
    ).json()
    assert historico == [{**e, "recorded_by_name": "Ana"} for e in (estorno, perdido)]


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

    response = _send(client, method, path.replace("i1", "i%00"), body, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"]


@pytest.mark.parametrize(
    "params", [{"limit": 10**30}, {"limit": 0}, {"before": 0}, {"before": 2**31}]
)
def test_recorte_extremo_e_422_e_nunca_500(client: TestClient, params: dict[str, int]) -> None:
    response = client.get(f"{_STOCK}/entries", params=params, headers=_ANA)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_nota_pela_borda(world: World, client: TestClient) -> None:
    ligada = client.put("/units/u1/supplier-items", json=_LINK, headers=_ANA)
    duas = nfe(Line(), Line("X", "OUTRO", "UN", "1.0000", "5.00")).encode()
    previa = client.post(f"{_INVOICES}/preview", content=duas, headers=_ANA).json()
    pendente = client.post(_INVOICES, content=duas, headers=_ANA)
    recebida = client.post(_INVOICES, content=_XML, headers=_ANA).json()
    repetida = client.post(_INVOICES, content=_XML, headers=_ANA)
    historico = client.get(f"{_STOCK}/entries", headers=_ANA).json()
    avulso = _post(client, "reversals", {"entry_number": 1})
    estornada = client.post(
        f"{_INVOICES}/{recebida['invoice_id']}/reversals", json={"note": "errada"}, headers=_ANA
    ).json()
    world.authors.set_name(T1, "ana", "Ana")
    lista = client.get(_INVOICES, params={"limit": 1}, headers=_ANA).json()

    tomate = {"ingredient_id": "i1", "name": "Tomate", "measure": "kg"}
    assert ligada.json() == {
        "supplier_tax_id": SUPPLIER,
        "item_code": "TOM-01",
        "item_unit": "CX",
        "ingredient": tomate,
        "factor": "20.000000",
    }
    assert previa == {
        "access_key": access_key(),
        "series": 1,
        "number": 1234,
        "supplier_tax_id": SUPPLIER,
        "supplier_name": "Hortifruti Fictício Ltda",
        "issued_at": "2026-12-27T11:30:00Z",
        "already_received": False,
        "items": [
            {
                "item_number": 1,
                "item_code": "TOM-01",
                "description": "TOMATE ITALIANO CX 20KG",
                "item_unit": "CX",
                "sold_quantity": "2.0000",
                "total": "180.00",
                "ingredient": tomate,
                "factor": "20.000000",
                "quantity": "40.000",
                "pending": False,
                "not_stock": False,
            },
            {
                "item_number": 2,
                "item_code": "X",
                "description": "OUTRO",
                "item_unit": "UN",
                "sold_quantity": "1.0000",
                "total": "5.00",
                "ingredient": None,
                "factor": None,
                "quantity": None,
                "pending": True,
                "not_stock": False,
            },
        ],
    }
    assert recebida == {
        "invoice_id": recebida["invoice_id"],
        "access_key": access_key(),
        "series": 1,
        "number": 1234,
        "supplier_tax_id": SUPPLIER,
        "supplier_name": "Hortifruti Fictício Ltda",
        "issued_at": "2026-12-27T11:30:00Z",
        "received_by": "ana",
        "received_at": "2026-12-28T09:00:00Z",
        "reversed_by": None,
        "reversed_at": None,
        "not_stock_items": [],
    }
    assert [(r.status_code, r.json()["code"]) for r in (pendente, repetida, avulso)] == [
        (409, "invoice_items_pending"),
        (409, "invoice_already_received"),
        (409, "entry_belongs_to_invoice"),
    ]
    assert [(e["kind"], e["delta"], e["invoice_id"]) for e in historico] == [
        ("invoice", "40.000", recebida["invoice_id"])
    ]
    assert estornada == {
        **recebida,
        "reversed_by": "ana",
        "reversed_at": "2026-12-28T09:00:00Z",
    }
    assert lista == [{**estornada, "received_by_name": "Ana", "reversed_by_name": "Ana"}]


@pytest.mark.parametrize("rota", ["", "/preview"])
def test_arquivo_grande_demais_e_413_e_o_resto_nao_e_lido(client: TestClient, rota: str) -> None:
    lidos = 0

    def pedacos() -> Iterator[bytes]:
        nonlocal lidos
        for _ in range(64):
            lidos += 1
            yield b" " * 64 * 1024

    grande = client.post(f"{_INVOICES}{rota}", content=pedacos(), headers=_ANA)
    no_limite = client.post(f"{_INVOICES}{rota}", content=b" " * MAX_INVOICE_BYTES, headers=_ANA)
    vazio = client.post(f"{_INVOICES}{rota}", headers=_ANA)

    assert (grande.status_code, grande.json()["code"]) == (413, "invoice_too_large")
    assert [(r.status_code, r.json()["code"]) for r in (no_limite, vazio)] == [
        (422, "unreadable_invoice")
    ] * 2


def test_xml_hostil_e_422_e_nunca_500(client: TestClient) -> None:
    hostil = nfe(prolog='<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>').encode()

    resposta = client.post(_INVOICES, content=hostil, headers=_ANA)

    assert (resposta.status_code, resposta.json()["code"]) == (422, "unreadable_invoice")
    assert "passwd" not in resposta.text


@pytest.mark.parametrize(
    ("campo", "valor", "code"),
    [
        ("factor", "1e3", "invalid_conversion_factor"),
        ("factor", "0", "invalid_conversion_factor"),
        ("ingredient_id", "i\x00", "invalid_identifier"),
        ("item_code", "a\x00", "invalid_invoice"),
        pytest.param("item_code", "a" * 5000, "invalid_invoice", id="codigo-longo"),
        ("supplier_tax_id", "1", "invalid_invoice"),
    ],
)
def test_ligacao_invalida_e_422(client: TestClient, campo: str, valor: str, code: str) -> None:
    resposta = client.put("/units/u1/supplier-items", json={**_LINK, campo: valor}, headers=_ANA)

    assert (resposta.status_code, resposta.json()["code"]) == (422, code)


def test_o_item_que_nao_e_estoque_pela_borda(client: TestClient) -> None:
    rota = "/units/u1/supplier-items/not-stock"
    client.put("/units/u1/supplier-items", json=_LINK, headers=_ANA)
    nota = nfe(Line(), Line("FRETE", "FRETE ENTREGA", "UN", "1.0000", "35.00")).encode()

    marcada = client.put(rota, json=_MARK, headers=_ANA)
    item = client.post(f"{_INVOICES}/preview", content=nota, headers=_ANA).json()["items"][1]
    recebida = client.post(_INVOICES, content=nota, headers=_ANA).json()
    desfeita = client.put(rota, json={**_MARK, "not_stock": False}, headers=_ANA)

    assert marcada.json() == _MARK
    assert desfeita.json() == {**_MARK, "not_stock": False}
    assert (item["not_stock"], item["pending"], item["ingredient"]) == (True, False, None)
    assert recebida["not_stock_items"] == [
        {
            "item_number": 2,
            "item_code": "FRETE",
            "description": "FRETE ENTREGA",
            "item_unit": "UN",
            "sold_quantity": "1.0000",
            "total": "35.00",
        }
    ]
    listada = {**recebida, "received_by_name": None, "reversed_by_name": None}
    assert client.get(_INVOICES, headers=_ANA).json() == [listada]


@pytest.mark.parametrize(
    "corpo",
    [
        {**_MARK, "not_stock": "true"},
        {**_MARK, "not_stock": None},
        {k: v for k, v in _MARK.items() if k != "not_stock"},
        {**_MARK, "ingredient_id": "i1"},
        {**_MARK, "item_code": "a\x00"},
        {**_MARK, "item_unit": "CAIXOTE"},
        {**_MARK, "supplier_tax_id": "1"},
    ],
)
def test_marca_invalida_e_422(client: TestClient, corpo: dict[str, Any]) -> None:
    resposta = client.put("/units/u1/supplier-items/not-stock", json=corpo, headers=_ANA)

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_a_pagina_da_lista_comeca_depois_de_uma_nota_da_unidade(client: TestClient) -> None:
    invalida = client.get(_INVOICES, params={"before": "a\x00"}, headers=_ANA)
    alheia = client.get(_INVOICES, params={"before": "nada"}, headers=_ANA)

    assert [(r.status_code, r.json()["code"]) for r in (invalida, alheia)] == [
        (422, "invalid_identifier"),
        (404, "invoice_not_found"),
    ]


def test_o_openapi_diz_que_o_corpo_e_o_xml(client: TestClient) -> None:
    caminhos = client.get("/openapi.json").json()["paths"]

    for caminho in ("/units/{unit_id}/invoices", "/units/{unit_id}/invoices/preview"):
        assert list(caminhos[caminho]["post"]["requestBody"]["content"]) == ["application/xml"]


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


def test_a_baixa_do_dia_pela_borda(client: TestClient, world: World) -> None:
    world.add_product("p2", "Peixada", code="2")
    ficha = {"items": [{"ingredient_id": "i1", "quantity": "0.25"}], "expected_version": 0}
    client.put("/products/p2/recipe", json=ficha, headers=_ANA)
    world.import_sales(("2", "3.5"), ("9", "1"))

    antes = client.get(_DEPLETION, headers=_ANA).json()
    baixado = client.put(_DEPLETION, headers=_ANA)

    assert baixado.status_code == HTTPStatus.OK, baixado.text
    insumo = {
        "ingredient_id": "i1",
        "name": "Tomate",
        "measure": "kg",
        "consumed": "0.875",
        "depleted": "0.875",
        "counted": False,
        "balance": "-0.875",
        "negative": True,
    }
    assert baixado.json() == {
        "day": "2026-12-27",
        "sales_imported_at": "2026-12-28T09:00:00Z",
        "recipes_as_of": "2026-12-28T09:00:00Z",
        "depleted_by": "ana",
        "depleted_at": "2026-12-28T09:00:00Z",
        "up_to_date": True,
        "ingredients": [insumo],
        "not_depleted": [
            {
                "product_code": "9",
                "product_name": "Prato 9",
                "quantity": "1.000",
                "reason": "no_product",
                "product_id": None,
            }
        ],
    }
    assert antes == {
        **baixado.json(),
        "depleted_by": None,
        "depleted_by_name": None,
        "depleted_at": None,
        "up_to_date": False,
        "ingredients": [{**insumo, "depleted": "0.000", "balance": "0.000", "negative": False}],
    }
    # A resposta da escrita não traz o nome; a da consulta, sim (ADR 0.0.0039 §5).
    world.authors.set_name(T1, "ana", "Ana")
    depois = client.get(_DEPLETION, headers=_ANA).json()
    assert depois == {**baixado.json(), "depleted_by_name": "Ana"}
    (lancamento,) = client.get(f"{_STOCK}/entries", headers=_ANA).json()
    assert (lancamento["kind"], lancamento["sales_day"]) == ("sale", "2026-12-27")
    recusa = _post(client, "reversals", {"entry_number": 1})
    assert (recusa.status_code, recusa.json()["code"]) == (409, "entry_belongs_to_sales_day")


@pytest.mark.parametrize("dia", ["2026-02-30", "ontem", "9999-12-31"])
def test_dia_que_nao_existe_ou_nao_foi_importado_nunca_e_500(client: TestClient, dia: str) -> None:
    resposta = client.put(f"/units/u1/sales-depletions/{dia}", headers=_ANA)

    assert resposta.status_code == (404 if dia.startswith("9999") else 422), resposta.text


@pytest.mark.parametrize("method", ["PUT", "GET"])
def test_a_recusa_do_acesso_vem_antes_da_do_dia(client: TestClient, method: str) -> None:
    with pytest.raises(FakeAuthorizationRejected):
        client.request(method, "/units/u2/sales-depletions/ontem", headers=_ANA)


# ---------------------------------------------------------------------------
# Ponto de reposição e aviso (Stage 9.7)
# ---------------------------------------------------------------------------


def test_o_ponto_de_reposicao_pela_borda(client: TestClient) -> None:
    _post(client, "receipts", {"quantity": "2"})

    definido = client.put(f"{_STOCK}/reorder-point", json={"quantity": "2.5"}, headers=_ANA).json()

    assert definido == {
        "ingredient_id": "i1",
        "name": "Tomate",
        "measure": "kg",
        "reorder_point": "2.500",
        "balance": "2.000",
        "shortfall": "0.500",
        "reached": True,
    }
    lista = client.get("/units/u1/reorder-points?only_reached=true", headers=_ANA).json()
    assert lista == [definido]
    _post(client, "receipts", {"quantity": "1"})
    assert client.get("/units/u1/reorder-points?only_reached=true", headers=_ANA).json() == []
    assert [p["reached"] for p in client.get("/units/u1/reorder-points", headers=_ANA).json()] == [
        False
    ]


@pytest.mark.parametrize("rota", ["receipts", "losses"])
def test_o_envio_repetido_responde_o_mesmo_lancamento(client: TestClient, rota: str) -> None:
    corpo = {"quantity": "2", "request_id": "6f1c1f0e-6a55-4d5c-9a53-0d8f6f1f2a11"}
    primeiro = _post(client, rota, corpo).json()

    repetido = _post(client, rota, {**corpo, "request_id": corpo["request_id"].upper()})
    outro = client.post(f"{_STOCK}/{rota}", json={**corpo, "quantity": "3"}, headers=_ANA)
    malformada = client.post(f"{_STOCK}/{rota}", json={**corpo, "request_id": "1"}, headers=_ANA)

    assert repetido.json() == primeiro
    assert (outro.status_code, outro.json()["code"]) == (409, "entry_request_reused")
    assert malformada.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert len(client.get(f"{_STOCK}/entries", headers=_ANA).json()) == 1


@pytest.mark.parametrize(
    ("corpo", "codigo"),
    [
        ({"quantity": "-1"}, "invalid_quantity"),
        ({"quantity": "0.0001"}, "invalid_quantity"),
        ({"quantity": "NaN"}, "invalid_quantity"),
    ],
)
def test_ponto_que_nao_e_quantidade_e_422(
    client: TestClient, corpo: dict[str, Any], codigo: str
) -> None:
    resposta = client.put(f"{_STOCK}/reorder-point", json=corpo, headers=_ANA)

    assert (resposta.status_code, resposta.json()["code"]) == (422, codigo)


@pytest.mark.parametrize("corpo", [{}, {"enabled": "sim"}, {"enabled": 1}, {"enabled": None}])
def test_o_aviso_so_aceita_booleano(client: TestClient, corpo: dict[str, Any]) -> None:
    resposta = client.put("/units/u1/stock-alert", json=corpo, headers=_ANA)

    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_o_aviso_nasce_desligado_e_volta_como_foi_deixado(client: TestClient) -> None:
    estados = [client.get("/units/u1/stock-alert", headers=_ANA).json()]
    for ligado in (True, True, False):
        client.put("/units/u1/stock-alert", json={"enabled": ligado}, headers=_ANA)
        estados.append(client.get("/units/u1/stock-alert", headers=_ANA).json())

    assert estados == [{"enabled": e} for e in (False, True, True, False)]
