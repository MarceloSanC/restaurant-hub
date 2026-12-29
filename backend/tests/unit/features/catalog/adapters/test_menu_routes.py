"""As rotas do cardápio com o router e os handlers reais, sobre os fakes, sem banco."""

from http import HTTPStatus
from typing import Any

import pytest

from restaurant_hub.features.catalog.adapters.inbound.http.schemas import (
    EditMenuItemRequest,
    SetSoldOutRequest,
)
from tests.unit.features.catalog.adapters.test_product_routes import _DONO, _client
from tests.unit.features.catalog.application.support import World

pytestmark = pytest.mark.unit


def _corpo(**campos: object) -> dict[str, object]:
    return {
        "price": "89.9",
        "description": None,
        "position": 1,
        "on_menu": True,
        "expected_version": 0,
        **campos,
    }


# (método, rota, corpo aceito, a autorização da borda)
_ROTAS: list[tuple[str, str, object, str]] = [
    ("GET", "/menu/items", None, "authorize_tenant(manage_products,None)"),
    ("PUT", "/menu/items/p1", _corpo(), "authorize_tenant(manage_products,None)"),
    ("GET", "/units/u1/menu", None, "authorize(operate_menu,None,u1)"),
    (
        "PUT",
        "/units/u1/menu/p1/sold-out",
        {"sold_out": True},
        "authorize(operate_menu,None,u1)",
    ),
]


def test_editar_marcar_esgotado_e_ver() -> None:
    world = World()
    criado = world.created("Moqueca", group="Pratos", pos_code="001")
    client = _client(world)

    editado = client.put(
        f"/menu/items/{criado.id}", json=_corpo(description="Com pirão"), headers=_DONO
    )
    assert editado.status_code == HTTPStatus.OK
    assert editado.json() == {
        "product_id": criado.id,
        "name": "Moqueca",
        "group": "Pratos",
        "active": True,
        "price": "89.90",
        "description": "Com pirão",
        "position": 1,
        "on_menu": True,
        "version": 1,
    }
    lista = client.get("/menu/items", headers=_DONO)
    assert lista.json() == {"items": [editado.json()], "has_more": False}

    marcado = client.put(
        f"/units/u1/menu/{criado.id}/sold-out", json={"sold_out": True}, headers=_DONO
    )
    assert (marcado.status_code, marcado.content) == (HTTPStatus.NO_CONTENT, b"")
    produto = {
        "product_id": criado.id,
        "name": "Moqueca",
        "description": "Com pirão",
        "price": "89.90",
        "sold_out": True,
    }
    assert client.get("/units/u1/menu", headers=_DONO).json() == {
        "groups": [{"name": "Pratos", "products": [produto]}]
    }
    da_outra = client.get("/units/u2/menu", headers=_DONO).json()
    assert da_outra["groups"][0]["products"] == [{**produto, "sold_out": False}]


def test_a_lista_de_edicao_usa_os_parametros_da_pagina() -> None:
    world = World()
    for nome in ("A", "B", "C"):
        world.created(nome)
    client = _client(world)
    pagina = client.get("/menu/items", params={"limit": 1, "offset": 1}, headers=_DONO).json()
    assert ([i["name"] for i in pagina["items"]], pagina["has_more"]) == (["B"], True)
    assert pagina["items"][0]["price"] is None


@pytest.mark.parametrize(
    "parametros", [{"limit": 0}, {"limit": 201}, {"offset": -1}, {"offset": 10**30}]
)
def test_pagina_fora_dos_limites_e_422(parametros: dict[str, Any]) -> None:
    resposta = _client(World()).get("/menu/items", params=parametros, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


@pytest.mark.parametrize(
    ("campos", "code"),
    [
        ({"price": "-1"}, "invalid_price"),
        ({"price": "1.999"}, "invalid_price"),
        ({"price": "1e3"}, "invalid_price"),
        ({"price": "NaN"}, "invalid_price"),
        ({"price": "1_0"}, "invalid_price"),
        ({"price": "12,50"}, "invalid_price"),
        ({"price": " 1"}, "invalid_price"),
        ({"price": "1\n"}, "invalid_price"),
        ({"price": "٣"}, "invalid_price"),
        ({"price": ""}, "invalid_price"),
        ({"price": "9" * 5000}, "invalid_price"),
        ({"description": ""}, "invalid_menu_description"),
        ({"description": "x" * 501}, "invalid_menu_description"),
        ({"position": -1}, "invalid_menu_position"),
        ({"position": 10**30}, "invalid_menu_position"),
    ],
)
def test_conteudo_invalido_e_422_com_o_codigo_da_regra(
    campos: dict[str, object], code: str
) -> None:
    world = World()
    criado = world.created("Moqueca")
    resposta = _client(world).put(f"/menu/items/{criado.id}", json=_corpo(**campos), headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert (resposta.json()["type"], resposta.json()["code"]) == ("catalog_error", code)
    assert "save" not in world.menu.calls


@pytest.mark.parametrize(
    "corpo",
    [
        *({k: v for k, v in _corpo().items() if k != esquecido} for esquecido in _corpo()),
        _corpo(price=89.9),
        _corpo(position="1"),
        _corpo(position=1.5),
        _corpo(on_menu="true"),
        _corpo(expected_version=-1),
    ],
)
def test_edicao_mal_formada_e_422(corpo: dict[str, object]) -> None:
    """Campo esquecido não vira "sem preço", e número JSON não vira preço."""
    world = World()
    criado = world.created("Moqueca")
    resposta = _client(world).put(f"/menu/items/{criado.id}", json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert "save" not in world.menu.calls


@pytest.mark.parametrize("corpo", [{}, {"sold_out": "true"}, {"sold_out": None}])
def test_esgotado_mal_formado_e_422(corpo: dict[str, object]) -> None:
    world = World()
    criado = world.created("Moqueca")
    resposta = _client(world).put(f"/units/u1/menu/{criado.id}/sold-out", json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert world.menu.calls == []


def test_versao_velha_e_409_com_as_duas_versoes() -> None:
    world = World()
    criado = world.created("Moqueca")
    client = _client(world)
    client.put(f"/menu/items/{criado.id}", json=_corpo(), headers=_DONO)
    resposta = client.put(f"/menu/items/{criado.id}", json=_corpo(price="1"), headers=_DONO)
    assert resposta.status_code == HTTPStatus.CONFLICT
    corpo = resposta.json()
    assert corpo.pop("detail")
    assert corpo == {
        "type": "catalog_error",
        "code": "menu_item_version_conflict",
        "expected_version": 0,
        "current_version": 1,
    }


@pytest.mark.parametrize(
    ("rota", "corpo"),
    [("/menu/items/{}", _corpo()), ("/units/u1/menu/{}/sold-out", {"sold_out": True})],
)
def test_produto_alheio_e_o_mesmo_404_do_inexistente(rota: str, corpo: object) -> None:
    world = World()
    alheio = world.created("Do outro", by=world.other_owner)
    client = _client(world)
    do_alheio = client.put(rota.format(alheio.id), json=corpo, headers=_DONO)
    inexistente = client.put(rota.format("outro-id"), json=corpo, headers=_DONO)
    assert (do_alheio.status_code, inexistente.status_code) == (404, 404)
    assert do_alheio.text.replace(alheio.id, "X") == inexistente.text.replace("outro-id", "X")


@pytest.mark.parametrize(
    ("metodo", "rota", "corpo"),
    [
        ("PUT", "/menu/items/%20", _corpo()),
        ("PUT", "/menu/items/a%00b", _corpo()),
        ("GET", "/units/a%00b/menu", None),
        ("PUT", "/units/%20/menu/p1/sold-out", {"sold_out": True}),
        ("PUT", "/units/u1/menu/a%00b/sold-out", {"sold_out": True}),
    ],
)
def test_identificador_invalido_e_422_antes_de_autorizar(
    metodo: str, rota: str, corpo: object
) -> None:
    world = World()
    resposta = _client(world).request(metodo, rota, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert resposta.json()["code"] == "invalid_identifier"
    assert world.guard.calls == ["authenticate"]


@pytest.mark.parametrize(("metodo", "rota"), [(m, r) for m, r, *_ in _ROTAS])
def test_sem_credencial_e_401_mesmo_com_corpo_invalido(metodo: str, rota: str) -> None:
    resposta = _client(World()).request(metodo, rota, json=[])
    assert resposta.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.parametrize(("metodo", "rota", "corpo", "autorizacao"), _ROTAS)
def test_sem_permissao_e_403_na_borda_com_a_permissao_da_rota(
    metodo: str, rota: str, corpo: object, autorizacao: str
) -> None:
    world = World()
    world.guard.grants.clear()
    world.guard.unit_grants.clear()
    resposta = _client(world).request(metodo, rota, json=corpo, headers=_DONO)
    assert resposta.status_code == HTTPStatus.FORBIDDEN
    assert world.guard.calls == ["authenticate", autorizacao]
    assert world.products.calls == world.menu.calls == []


def test_nenhum_corpo_aceita_o_restaurante_nem_a_unidade() -> None:
    for schema in (EditMenuItemRequest, SetSoldOutRequest):
        assert not {"tenant_id", "restaurant_id", "unit_id"} & set(schema.model_fields)
