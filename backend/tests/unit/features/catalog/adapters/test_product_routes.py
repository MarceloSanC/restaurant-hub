"""As rotas de catalog com o router e os handlers reais, sobre os fakes, sem banco.

O guard fake autentica por `Bearer <user_id>`; as sentinelas dele ganham 401 e 403 só aqui, no
papel que as exceções de identity têm na app real (provada no e2e).
"""

from collections.abc import Callable
from http import HTTPStatus
from typing import Any

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from restaurant_hub.features.catalog.adapters.inbound.http import dependencies
from restaurant_hub.features.catalog.adapters.inbound.http import router as router_module
from restaurant_hub.features.catalog.adapters.inbound.http.error_handlers import (
    register_catalog_error_handlers,
)
from restaurant_hub.features.catalog.adapters.inbound.http.schemas import (
    CreateProductRequest,
    UpdateProductRequest,
)
from restaurant_hub.features.catalog.application.errors import (
    PosNotReadyError,
    PosUnavailableError,
    PosUnexpectedAnswerError,
)
from restaurant_hub.features.catalog.application.ports.out.pos_product_reader import PosProduct
from restaurant_hub.shared.infrastructure.http.error_handlers import register_error_handlers
from tests.fakes.features.catalog.in_memory_access_guard import (
    FakeAuthenticationRejected,
    FakeAuthorizationRejected,
)
from tests.unit.features.catalog.application.support import T1, World

pytestmark = pytest.mark.unit

_DONO = {"authorization": "Bearer dono-1"}
_OUTRO_DONO = {"authorization": "Bearer dono-2"}


def _client(world: World) -> TestClient:
    app = FastAPI()
    register_error_handlers(app)
    register_catalog_error_handlers(app)

    @app.exception_handler(FakeAuthenticationRejected)
    async def _nao_autenticado(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=HTTPStatus.UNAUTHORIZED, content={})

    @app.exception_handler(FakeAuthorizationRejected)
    async def _negado(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=HTTPStatus.FORBIDDEN, content={})

    provedores: dict[Callable[..., Any], Callable[..., Any]] = {
        dependencies.get_access_guard: lambda: world.guard,
        router_module._get_create_product: lambda: world.create,
        router_module._get_list_products: lambda: world.list,
        router_module._get_update_product: lambda: world.update,
        router_module._get_edit_menu_item: lambda: world.edit_menu,
        router_module._get_get_unit_menu: lambda: world.unit_menu,
        router_module._get_list_menu_items: lambda: world.list_menu,
        router_module._get_set_sold_out: lambda: world.sold_out,
        router_module._get_import_pos_products: lambda: world.import_products,
        router_module._get_preview_pos_import: lambda: world.preview_import,
    }
    app.dependency_overrides.update(provedores)
    app.include_router(router_module.router)
    return TestClient(app)


def _edicao(**campos: object) -> dict[str, object]:
    return {
        "name": "Moqueca",
        "group": None,
        "pos_code": None,
        "active": True,
        "expected_version": 1,
        **campos,
    }


def test_cadastrar_editar_e_listar() -> None:
    client = _client(World())
    criado = client.post(
        "/products", json={"name": "Moqueca", "group": "Pratos", "pos_code": "001"}, headers=_DONO
    )
    assert criado.status_code == HTTPStatus.CREATED
    assert criado.json() == {
        "id": "00000000-0000-0000-0000-000000000001",
        "name": "Moqueca",
        "group": "Pratos",
        "pos_code": "001",
        "active": True,
        "version": 1,
    }
    editado = client.put(
        f"/products/{criado.json()['id']}", json=_edicao(active=False), headers=_DONO
    )
    assert editado.status_code == HTTPStatus.OK
    assert editado.json() == {
        **criado.json(),
        "group": None,
        "pos_code": None,
        "active": False,
        "version": 2,
    }
    assert client.get("/products", headers=_DONO).json() == {"products": [], "has_more": False}
    todos = client.get("/products", params={"include_inactive": True}, headers=_DONO)
    assert todos.json() == {"products": [editado.json()], "has_more": False}


def test_a_pagina_vem_dos_parametros() -> None:
    world = World()
    for nome in ("A", "B", "C"):
        world.created(nome)
    client = _client(world)
    pagina = client.get("/products", params={"limit": 1, "offset": 1}, headers=_DONO).json()
    assert ([p["name"] for p in pagina["products"]], pagina["has_more"]) == (["B"], True)


@pytest.mark.parametrize(
    "parametros",
    [{"limit": 0}, {"limit": 201}, {"offset": -1}, {"offset": 10**30}, {"limit": "x"}],
)
def test_pagina_fora_dos_limites_e_422(parametros: dict[str, Any]) -> None:
    resposta = _client(World()).get("/products", params=parametros, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


@pytest.mark.parametrize(
    ("corpo", "code"),
    [
        ({"name": ""}, "invalid_product_name"),
        ({"name": "x" * 121}, "invalid_product_name"),
        ({"name": "a", "group": ""}, "invalid_product_group"),
        ({"name": "a", "pos_code": " 1"}, "invalid_pos_code"),
        ({"name": "a", "pos_code": "x" * 61}, "invalid_pos_code"),
    ],
)
def test_conteudo_invalido_e_422_com_o_codigo_da_regra(corpo: dict[str, str], code: str) -> None:
    resposta = _client(World()).post("/products", json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert (resposta.json()["type"], resposta.json()["code"]) == ("catalog_error", code)


@pytest.mark.parametrize(
    "corpo",
    [
        {k: v for k, v in _edicao().items() if k != "group"},
        _edicao(expected_version=0),
        _edicao(expected_version="1"),
        _edicao(active="true"),
    ],
    ids=["campo-esquecido", "versao-zero", "versao-texto", "ativo-texto"],
)
def test_edicao_mal_formada_e_422(corpo: dict[str, object]) -> None:
    world = World()
    criado = world.created("Moqueca")
    resposta = _client(world).put(f"/products/{criado.id}", json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "update" not in world.products.calls


def test_codigo_repetido_e_409() -> None:
    world = World()
    world.created("Moqueca", pos_code="001")
    resposta = _client(world).post(
        "/products", json={"name": "Peixada", "pos_code": "001"}, headers=_DONO
    )
    assert resposta.status_code == HTTPStatus.CONFLICT
    assert resposta.json()["code"] == "pos_code_already_used"


def test_versao_velha_e_409_com_as_duas_versoes() -> None:
    world = World()
    criado = world.created("Moqueca")
    client = _client(world)
    client.put(f"/products/{criado.id}", json=_edicao(), headers=_DONO)
    resposta = client.put(f"/products/{criado.id}", json=_edicao(), headers=_DONO)
    assert resposta.status_code == HTTPStatus.CONFLICT
    corpo = resposta.json()
    assert corpo.pop("detail")
    assert corpo == {
        "type": "catalog_error",
        "code": "product_version_conflict",
        "expected_version": 1,
        "current_version": 2,
    }


def test_produto_alheio_e_o_mesmo_404_do_inexistente() -> None:
    world = World()
    criado = world.created("Moqueca")
    client = _client(world)
    alheio = client.put(f"/products/{criado.id}", json=_edicao(), headers=_OUTRO_DONO)
    inexistente = client.put("/products/outro-id", json=_edicao(), headers=_OUTRO_DONO)
    assert (alheio.status_code, inexistente.status_code) == (404, 404)
    assert alheio.text.replace(criado.id, "X") == inexistente.text.replace("outro-id", "X")


@pytest.mark.parametrize("identificador", ["%20", "a%00b"])
def test_identificador_invalido_e_422_antes_de_autorizar(identificador: str) -> None:
    world = World()
    resposta = _client(world).put(f"/products/{identificador}", json=_edicao(), headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert resposta.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"]


@pytest.mark.parametrize(
    ("metodo", "rota"), [("POST", "/products"), ("GET", "/products"), ("PUT", "/products/p1")]
)
def test_sem_credencial_e_401_mesmo_com_corpo_invalido(metodo: str, rota: str) -> None:
    resposta = _client(World()).request(metodo, rota, json=[])
    assert resposta.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.parametrize(
    ("metodo", "rota", "corpo"),
    [
        ("POST", "/products", {"name": "a"}),
        ("GET", "/products", None),
        ("PUT", "/products/p1", _edicao()),
    ],
)
def test_sem_permissao_e_403_na_borda_sem_nome_de_tenant(
    metodo: str, rota: str, corpo: object
) -> None:
    world = World()
    world.guard.grants.clear()
    resposta = _client(world).request(metodo, rota, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.FORBIDDEN
    assert world.guard.calls == ["authenticate", "authorize_tenant(manage_products,None)"]
    assert world.products.calls == []


def test_nenhum_corpo_aceita_o_restaurante() -> None:
    for schema in (CreateProductRequest, UpdateProductRequest):
        assert not {"tenant_id", "tenant", "restaurant_id"} & set(schema.model_fields)


def test_provedor_sem_wiring_levanta() -> None:
    for provedor in (
        dependencies.get_access_guard,
        router_module._get_create_product,
        router_module._get_list_products,
        router_module._get_update_product,
        router_module._get_edit_menu_item,
        router_module._get_get_unit_menu,
        router_module._get_list_menu_items,
        router_module._get_set_sold_out,
    ):
        with pytest.raises(RuntimeError, match="catalog_"):
            provedor()


# ---------------------------------------------------------------------------
# Importação do PDV (Stage 10.5)
# ---------------------------------------------------------------------------


def test_previa_e_confirmacao_da_importacao() -> None:
    world = World()
    meu = world.created("Café")
    world.pos.products[T1] = (
        PosProduct("1", "CAFÉ", active=True),
        PosProduct("2", "Pão", active=False),
    )
    client = _client(world)

    previa = client.get("/products/pos-import", headers=_DONO)
    assert previa.status_code == HTTPStatus.OK
    cafe = {
        "id": meu.id,
        "name": "Café",
        "group": None,
        "pos_code": None,
        "active": True,
        "version": 1,
    }
    vazio = {"problem": None, "product": None}
    assert previa.json() == {
        "items": [
            {
                "pos_code": "1",
                "name": "CAFÉ",
                "active": True,
                "status": "new",
                "same_name": [cafe],
                **vazio,
            },
            {
                "pos_code": "2",
                "name": "Pão",
                "active": False,
                "status": "new",
                "same_name": [],
                **vazio,
            },
        ]
    }

    pedido = {
        "create": [{"pos_code": "2", "name": "Pão francês", "group": "Padaria"}],
        "link": [{"pos_code": "1", "product_id": meu.id}],
    }
    feito = client.post("/products/pos-import", json=pedido, headers=_DONO)
    assert feito.status_code == HTTPStatus.OK
    corpo = feito.json()
    assert corpo["linked"] == [{**cafe, "pos_code": "1", "version": 2}]
    assert [(p["name"], p["group"], p["pos_code"]) for p in corpo["created"]] == [
        ("Pão francês", "Padaria", "2")
    ]
    assert corpo["skipped"] == []

    repetido = client.post("/products/pos-import", json=pedido, headers=_DONO).json()
    assert (repetido["created"], repetido["linked"]) == ([], [])
    assert repetido["skipped"] == [
        {"pos_code": "2", "reason": "code_taken", "product": corpo["created"][0]},
        {"pos_code": "1", "reason": "already_linked", "product": corpo["linked"][0]},
    ]


@pytest.mark.parametrize(
    ("falha", "status", "code"),
    [
        (PosNotReadyError("x"), HTTPStatus.CONFLICT, "pos_not_ready"),
        (PosUnavailableError("x"), HTTPStatus.SERVICE_UNAVAILABLE, "pos_unavailable"),
        (PosUnexpectedAnswerError("x"), HTTPStatus.BAD_GATEWAY, "pos_unexpected_answer"),
    ],
)
def test_a_falha_do_pdv_na_previa_tem_status_e_code(
    falha: Exception, status: HTTPStatus, code: str
) -> None:
    world = World()
    world.pos.failure = falha
    resposta = _client(world).get("/products/pos-import", headers=_DONO)
    assert (resposta.status_code, resposta.json()["code"]) == (status, code)


@pytest.mark.parametrize(
    ("corpo", "code"),
    [
        ({}, "invalid_pos_import"),
        ({"create": [{"pos_code": "1", "name": ""}]}, "invalid_product_name"),
        ({"link": [{"pos_code": "1", "product_id": " "}]}, "invalid_identifier"),
        ({"link": [{"pos_code": "1", "product_id": "\x00"}]}, "invalid_identifier"),
    ],
)
def test_importacao_invalida_e_422_e_nada_e_gravado(corpo: dict[str, Any], code: str) -> None:
    world = World()
    resposta = _client(world).post("/products/pos-import", json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert resposta.json()["code"] == code
    assert world.products.calls == []
