"""O cardápio pela API real, sobre o Postgres: quem edita, quem esgota, conflito e isolamento."""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient, Response

from restaurant_hub.features.catalog.adapters.inbound.http.router import router
from tests.e2e.features.catalog.test_products_flow import _conta, _editar, _outro_dono, _produto
from tests.e2e.features.staff.conftest import ADMIN_EMAIL, API, Cenario, auth, fazer_login
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

type Corpo = dict[str, Any]

_EDICAO: Corpo = {
    "price": "89.9",
    "description": "Com pirão",
    "position": 1,
    "on_menu": True,
    "expected_version": 0,
}

# Cada rota do cardápio, um corpo aceito, o status do sucesso e os papéis que a alcançam.
_GESTAO = {"owner", "manager"}
_EQUIPE = {"owner", "manager", "hr", "employee"}
_ROTAS: dict[tuple[str, str], tuple[Corpo | None, HTTPStatus, set[str]]] = {
    ("GET", "/menu/items"): (None, HTTPStatus.OK, _GESTAO),
    ("PUT", "/menu/items/{product_id}"): (_EDICAO, HTTPStatus.OK, _GESTAO),
    ("GET", "/units/{unit_id}/menu"): (None, HTTPStatus.OK, _EQUIPE),
    ("PUT", "/units/{unit_id}/menu/{product_id}/sold-out"): (
        {"sold_out": True},
        HTTPStatus.NO_CONTENT,
        _EQUIPE,
    ),
}


async def _por_no_cardapio(
    client: AsyncClient, tokens: Corpo, product_id: object, **campos: object
) -> Response:
    corpo = {**_EDICAO, **campos}
    return await client.put(f"{API}/menu/items/{product_id}", json=corpo, headers=auth(tokens))


async def _esgotar(
    client: AsyncClient, tokens: Corpo, unidade: str, product_id: object, *, sold_out: bool = True
) -> Response:
    return await client.put(
        f"{API}/units/{unidade}/menu/{product_id}/sold-out",
        json={"sold_out": sold_out},
        headers=auth(tokens),
    )


async def _cardapio(client: AsyncClient, tokens: Corpo, unidade: str) -> list[Corpo]:
    resposta = await client.get(f"{API}/units/{unidade}/menu", headers=auth(tokens))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    grupos: list[Corpo] = resposta.json()["groups"]
    return grupos


def _esgotados(grupos: list[Corpo]) -> dict[str, bool]:
    return {p["name"]: p["sold_out"] for g in grupos for p in g["products"]}


def test_a_tabela_de_rotas_e_o_router() -> None:
    assert set(_ROTAS) == {
        (metodo, rota.path)
        for rota in router.routes
        if isinstance(rota, APIRoute) and not rota.path.startswith("/products")
        for metodo in rota.methods or ()
    }


@pytest.mark.parametrize("papel", ["owner", "manager", "hr", "employee", "platform_admin"])
async def test_a_matriz_de_papel_por_rota_na_unidade_do_ator(
    client: AsyncClient, cenario: Cenario, papel: str
) -> None:
    criado = await _produto(client, cenario.owner)
    if papel == "platform_admin":
        tokens = await fazer_login(client, ADMIN_EMAIL)
    elif papel in {"owner", "manager"}:
        tokens = getattr(cenario, papel)
    else:
        tokens = await _conta(client, cenario, papel)
    for (metodo, caminho), (corpo, sucesso, papeis) in _ROTAS.items():
        rota = API + caminho.format(product_id=criado["id"], unit_id=cenario.unidade_a)
        resposta = await client.request(metodo, rota, json=corpo, headers=auth(tokens))
        esperado = sucesso if papel in papeis else HTTPStatus.FORBIDDEN
        assert resposta.status_code == esperado, (metodo, caminho, resposta.text)


@pytest.mark.parametrize("papel", ["manager", "hr", "employee"])
async def test_quem_nao_e_membro_da_unidade_nao_ve_nem_esgota_nela(
    client: AsyncClient, cenario: Cenario, papel: str
) -> None:
    criado = await _produto(client, cenario.owner)
    assert (await _por_no_cardapio(client, cenario.owner, criado["id"])).is_success
    tokens = await _conta(client, cenario, papel)  # membro só da unidade A
    for unidade in (cenario.unidade_b, "nao-existe"):
        leitura = await client.get(f"{API}/units/{unidade}/menu", headers=auth(tokens))
        marca = await _esgotar(client, tokens, unidade, criado["id"])
        assert (leitura.status_code, marca.status_code) == (403, 403)
    assert _esgotados(await _cardapio(client, cenario.owner, cenario.unidade_b)) == {
        "Moqueca": False
    }


async def test_do_cadastro_ao_cardapio_com_o_esgotado_de_uma_unidade_so(
    client: AsyncClient, cenario: Cenario
) -> None:
    moqueca = await _produto(client, cenario.owner, group="Pratos", pos_code="001")
    suco = await _produto(client, cenario.owner, name="Suco", group="Bebidas")
    sem_preco = await _produto(client, cenario.owner, name="Sem preço")
    editado = await _por_no_cardapio(client, cenario.manager, moqueca["id"], position=2)
    assert editado.json()["price"] == "89.90"
    await _por_no_cardapio(client, cenario.owner, suco["id"], price="0", position=1)
    gravado = await _por_no_cardapio(client, cenario.owner, sem_preco["id"], price=None)
    assert gravado.status_code == HTTPStatus.OK, gravado.text

    funcionario = await _conta(client, cenario, "employee")
    marca = await _esgotar(client, funcionario, cenario.unidade_a, moqueca["id"])
    assert (marca.status_code, marca.content) == (HTTPStatus.NO_CONTENT, b"")

    assert await _cardapio(client, funcionario, cenario.unidade_a) == [
        {
            "name": "Bebidas",
            "products": [
                {
                    "product_id": suco["id"],
                    "name": "Suco",
                    "description": "Com pirão",
                    "price": "0.00",
                    "sold_out": False,
                }
            ],
        },
        {
            "name": "Pratos",
            "products": [
                {
                    "product_id": moqueca["id"],
                    "name": "Moqueca",
                    "description": "Com pirão",
                    "price": "89.90",
                    "sold_out": True,
                }
            ],
        },
    ]
    na_outra = await _cardapio(client, cenario.owner, cenario.unidade_b)
    assert _esgotados(na_outra) == {"Suco": False, "Moqueca": False}

    await _esgotar(client, cenario.manager, cenario.unidade_a, moqueca["id"], sold_out=False)
    assert not any(_esgotados(await _cardapio(client, cenario.owner, cenario.unidade_a)).values())
    # Desativado no cadastro, some do cardápio.
    assert (await _editar(client, cenario.owner, moqueca, active=False)).is_success
    assert _esgotados(await _cardapio(client, cenario.owner, cenario.unidade_a)) == {"Suco": False}


@pytest.mark.parametrize("ja_gravado", [False, True])
async def test_edicoes_simultaneas_do_cardapio_uma_vale_e_a_outra_e_409(
    client: AsyncClient, cenario: Cenario, ja_gravado: bool
) -> None:
    criado = await _produto(client, cenario.owner)
    versao = 0
    if ja_gravado:
        versao = (await _por_no_cardapio(client, cenario.owner, criado["id"])).json()["version"]
    respostas = await asyncio.gather(
        _por_no_cardapio(client, cenario.owner, criado["id"], price="1", expected_version=versao),
        _por_no_cardapio(client, cenario.manager, criado["id"], price="2", expected_version=versao),
    )
    assert sorted(r.status_code for r in respostas) == [HTTPStatus.OK, HTTPStatus.CONFLICT]
    vencedora = next(r for r in respostas if r.status_code == HTTPStatus.OK).json()
    recusa = next(r for r in respostas if r.status_code == HTTPStatus.CONFLICT).json()
    assert recusa["code"] == "menu_item_version_conflict"
    assert (recusa["expected_version"], recusa["current_version"]) == (versao, versao + 1)
    lista = await client.get(f"{API}/menu/items", headers=auth(cenario.owner))
    assert lista.json()["items"] == [vencedora]


async def test_um_restaurante_nao_ve_nem_mexe_no_cardapio_do_outro(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    criado = await _produto(client, cenario.owner)
    assert (await _por_no_cardapio(client, cenario.owner, criado["id"])).is_success
    outro = await _outro_dono(client, caixa_de_entrada)

    lista = await client.get(f"{API}/menu/items", headers=auth(outro))
    assert lista.json() == {"items": [], "has_more": False}
    alheio = await _por_no_cardapio(client, outro, criado["id"], expected_version=1)
    inexistente = await _por_no_cardapio(client, outro, "nao-existe", expected_version=1)
    assert (alheio.status_code, inexistente.status_code) == (404, 404)
    assert alheio.text.replace(str(criado["id"]), "X") == inexistente.text.replace(
        "nao-existe", "X"
    )
    leitura = await client.get(f"{API}/units/{cenario.unidade_a}/menu", headers=auth(outro))
    marca = await _esgotar(client, outro, cenario.unidade_a, criado["id"])
    assert (leitura.status_code, marca.status_code) == (403, 403)
    assert _esgotados(await _cardapio(client, cenario.owner, cenario.unidade_a)) == {
        "Moqueca": False
    }


@pytest.mark.parametrize(
    "campos",
    [
        {"price": "-0.01"},
        {"price": "0.001"},
        {"price": 10},
        {"price": "100000"},
        {"description": "a\x00b"},
        {"position": 10**30},
    ],
    ids=["negativo", "fracao-de-centavo", "numero-json", "teto", "nul", "ordem-enorme"],
)
async def test_o_que_o_dominio_ou_o_banco_recusa_e_422(
    client: AsyncClient, cenario: Cenario, campos: dict[str, object]
) -> None:
    criado = await _produto(client, cenario.owner)
    resposta = await _por_no_cardapio(client, cenario.owner, criado["id"], **campos)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, resposta.text


async def test_versao_enorme_e_conflito_e_nao_500(client: AsyncClient, cenario: Cenario) -> None:
    criado = await _produto(client, cenario.owner)
    resposta = await _por_no_cardapio(client, cenario.owner, criado["id"], expected_version=10**30)
    assert resposta.status_code == HTTPStatus.CONFLICT, resposta.text
