"""Os produtos pela API real, sobre o Postgres: quem pode, isolamento, unicidade e versão."""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient, Response

from restaurant_hub.features.catalog.adapters.inbound.http.router import router
from tests.e2e.features.identity.conftest import login_do_dono
from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    Cenario,
    auth,
    fazer_login,
)
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

type Corpo = dict[str, Any]

# Cada rota do cadastro e um corpo que ela aceita. As do cardápio: `test_menu_flow.py`.
_ROTAS: dict[tuple[str, str], object] = {
    ("POST", "/products"): {"name": "Moqueca"},
    ("GET", "/products"): None,
    ("PUT", "/products/{product_id}"): {
        "name": "Moqueca",
        "group": None,
        "pos_code": None,
        "active": True,
        "expected_version": 1,
    },
    # Stage 10.5: o caminho com o PDV está em `test_pos_import_flow.py`.
    ("GET", "/products/pos-import"): None,
    ("POST", "/products/pos-import"): {"create": [{"pos_code": "9", "name": "Do PDV"}]},
}


async def _criar(client: AsyncClient, tokens: Corpo, **campos: object) -> Response:
    corpo = {"name": "Moqueca", **campos}
    return await client.post(f"{API}/products", json=corpo, headers=auth(tokens))


async def _produto(client: AsyncClient, tokens: Corpo, **campos: object) -> Corpo:
    resposta = await _criar(client, tokens, **campos)
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    criado: Corpo = resposta.json()
    return criado


async def _editar(client: AsyncClient, tokens: Corpo, produto: Corpo, **campos: object) -> Response:
    corpo = {k: v for k, v in produto.items() if k not in {"id", "version"}}
    corpo |= {"expected_version": produto["version"], **campos}
    return await client.put(f"{API}/products/{produto['id']}", json=corpo, headers=auth(tokens))


async def _nomes(client: AsyncClient, tokens: Corpo, **parametros: object) -> list[str]:
    resposta = await client.get(f"{API}/products", params=parametros, headers=auth(tokens))  # type: ignore[arg-type]
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return [p["name"] for p in resposta.json()["products"]]


async def _outro_dono(client: AsyncClient, caixa: RecordingEmailSender) -> Corpo:
    admin = await fazer_login(client, ADMIN_EMAIL)
    resposta = await client.post(
        f"{API}/restaurants",
        json={"name": "Outro Restaurante", "owner": {"email": "dono@outro.com"}},
        headers=auth(admin),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await login_do_dono(client, caixa, "dono@outro.com")


async def _conta(client: AsyncClient, cenario: Cenario, papel: str) -> Corpo:
    email = f"{papel}@cantina.com"
    resposta = await client.post(
        f"{API}/users",
        json={
            "email": email,
            "password": SENHA_PADRAO,
            "role": papel,
            "unit_ids": [cenario.unidade_a],
        },
        headers=auth(cenario.owner),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await fazer_login(client, email)


def test_a_tabela_de_rotas_e_o_router() -> None:
    assert set(_ROTAS) == {
        (metodo, rota.path)
        for rota in router.routes
        if isinstance(rota, APIRoute) and rota.path.startswith("/products")
        for metodo in rota.methods or ()
    }


async def test_dono_e_gerente_cadastram_editam_e_veem_o_mesmo_catalogo(
    client: AsyncClient, cenario: Cenario
) -> None:
    criado = await _produto(client, cenario.owner, group="Pratos", pos_code="001")
    editado = await _editar(client, cenario.manager, criado, name="Moqueca G", active=False)
    assert editado.status_code == HTTPStatus.OK, editado.text
    assert editado.json() == {**criado, "name": "Moqueca G", "active": False, "version": 2}
    assert await _nomes(client, cenario.owner) == []
    assert await _nomes(client, cenario.owner, include_inactive=True) == ["Moqueca G"]
    await _produto(client, cenario.manager, name="Peixada")
    assert await _nomes(client, cenario.owner) == ["Peixada"]


@pytest.mark.parametrize("papel", ["hr", "employee", "platform_admin"])
async def test_rh_funcionario_e_admin_sao_negados_em_toda_rota(
    client: AsyncClient, cenario: Cenario, papel: str
) -> None:
    criado = await _produto(client, cenario.owner)
    if papel == "platform_admin":
        tokens = await fazer_login(client, ADMIN_EMAIL)
    else:
        tokens = await _conta(client, cenario, papel)
    for (metodo, caminho), corpo in _ROTAS.items():
        rota = API + caminho.format(product_id=criado["id"])
        resposta = await client.request(metodo, rota, json=corpo, headers=auth(tokens))
        assert resposta.status_code == HTTPStatus.FORBIDDEN, (metodo, caminho, resposta.text)
    assert await _nomes(client, cenario.owner) == ["Moqueca"]


async def test_o_admin_entrando_como_dono_edita_so_aquele_restaurante(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    alheio = await _produto(client, await _outro_dono(client, caixa_de_entrada), name="Do outro")
    admin = await fazer_login(client, ADMIN_EMAIL)
    entrada = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert entrada.is_success, entrada.text
    como_dono = entrada.json()
    await _produto(client, como_dono)
    assert await _nomes(client, cenario.owner) == ["Moqueca"]
    recusa = await _editar(client, como_dono, alheio)
    assert recusa.status_code == HTTPStatus.NOT_FOUND


async def test_um_restaurante_nao_ve_nem_edita_o_produto_do_outro(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    criado = await _produto(client, cenario.owner, pos_code="001")
    outro = await _outro_dono(client, caixa_de_entrada)

    assert await _nomes(client, outro, include_inactive=True) == []
    alheio = await _editar(client, outro, criado, name="Invadido")
    inexistente = await _editar(client, outro, {**criado, "id": "nao-existe"})
    assert (alheio.status_code, inexistente.status_code) == (404, 404)
    assert alheio.text.replace(criado["id"], "X") == inexistente.text.replace("nao-existe", "X")
    # O mesmo código serve aos dois restaurantes, e a recusa não vaza o do vizinho.
    await _produto(client, outro, name="Do outro", pos_code="001")
    assert await _nomes(client, cenario.owner) == ["Moqueca"]


async def test_codigo_do_pdv_repetido_e_409_no_cadastro_e_na_edicao(
    client: AsyncClient, cenario: Cenario
) -> None:
    await _produto(client, cenario.owner, pos_code="001")
    segundo = await _produto(client, cenario.owner, name="Peixada", pos_code="002")
    for resposta in (
        await _criar(client, cenario.owner, pos_code="001"),
        await _editar(client, cenario.owner, segundo, pos_code="001"),
    ):
        assert resposta.status_code == HTTPStatus.CONFLICT
        assert resposta.json()["code"] == "pos_code_already_used"
    # Sem código não há conflito.
    await _produto(client, cenario.owner, name="A")
    await _produto(client, cenario.owner, name="B")


async def test_edicoes_simultaneas_da_mesma_versao_uma_vale_e_a_outra_e_409(
    client: AsyncClient, cenario: Cenario
) -> None:
    criado = await _produto(client, cenario.owner)
    respostas = await asyncio.gather(
        _editar(client, cenario.owner, criado, name="Do dono"),
        _editar(client, cenario.manager, criado, name="Do gerente"),
    )
    assert sorted(r.status_code for r in respostas) == [HTTPStatus.OK, HTTPStatus.CONFLICT]
    vencedora = next(r for r in respostas if r.status_code == HTTPStatus.OK).json()
    recusa = next(r for r in respostas if r.status_code == HTTPStatus.CONFLICT).json()
    assert (recusa["expected_version"], recusa["current_version"]) == (1, 2)
    assert await _nomes(client, cenario.owner) == [vencedora["name"]]


@pytest.mark.parametrize(
    "campos",
    [
        {"name": "x" * 121},
        {"name": "a\x00b"},
        {"group": "x" * 61},
        {"pos_code": "x" * 61},
        {"pos_code": "\x00"},
    ],
    ids=["nome-longo", "nome-nul", "grupo-longo", "codigo-longo", "codigo-nul"],
)
async def test_texto_que_o_banco_ou_o_limite_recusa_e_422(
    client: AsyncClient, cenario: Cenario, campos: dict[str, str]
) -> None:
    resposta = await _criar(client, cenario.owner, **campos)
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, resposta.text


async def test_surrogate_solto_no_json_e_422(client: AsyncClient, cenario: Cenario) -> None:
    """Escapado no JSON ele chega como `str` que não se codifica em UTF-8."""
    resposta = await client.post(
        f"{API}/products",
        content='{"name": "a\\ud800"}',
        headers={**auth(cenario.owner), "content-type": "application/json"},
    )
    assert resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, resposta.text


async def test_versao_enorme_e_conflito_e_nao_500(client: AsyncClient, cenario: Cenario) -> None:
    criado = await _produto(client, cenario.owner)
    resposta = await _editar(client, cenario.owner, criado, expected_version=10**30)
    assert resposta.status_code == HTTPStatus.CONFLICT, resposta.text


async def test_a_lista_e_paginada_com_teto(client: AsyncClient, cenario: Cenario) -> None:
    for nome in ("C", "A", "B"):
        await _produto(client, cenario.owner, name=nome)
    primeira = await client.get(f"{API}/products", params={"limit": 2}, headers=auth(cenario.owner))
    assert [p["name"] for p in primeira.json()["products"]] == ["A", "B"]
    assert primeira.json()["has_more"] is True
    assert await _nomes(client, cenario.owner, limit=2, offset=2) == ["C"]
    acima = await client.get(f"{API}/products", params={"limit": 201}, headers=auth(cenario.owner))
    assert acima.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


async def test_o_rh_continua_criando_gerente(client: AsyncClient, cenario: Cenario) -> None:
    """A permissão nova do gerente não tira do RH o que a issue #269 devolveu (ADR 9.1.0002)."""
    rh = await _conta(client, cenario, "hr")
    resposta = await client.post(
        f"{API}/users",
        json={
            "email": "gerente2@cantina.com",
            "password": SENHA_PADRAO,
            "role": "manager",
            "unit_ids": [cenario.unidade_a],
        },
        headers=auth(rh),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
