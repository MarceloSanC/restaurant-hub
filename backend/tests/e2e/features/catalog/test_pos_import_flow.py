"""A importação dos produtos do PDV pela API, contra o Postgres e um Eyemobile de loopback."""

from collections.abc import Iterator
from http import HTTPStatus
from typing import Any

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient, Response
from pydantic import SecretStr

from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.e2e.features.staff.conftest import API, Cenario, auth
from tests.fakes.features.pos.eyemobile_server import (
    ACCESS_KEY,
    SECRET_KEY,
    EyemobileState,
    ScriptedAnswer,
    eyemobile_server,
    product,
)

pytestmark = pytest.mark.e2e

_IMPORTACAO = f"{API}/products/pos-import"


@pytest.fixture
def eyemobile() -> Iterator[EyemobileState]:
    state = EyemobileState(
        products=[product(1, "Café"), product(2, "Pão"), product(3, "Suco", status=0)]
    )
    with eyemobile_server(state):
        yield state


@pytest.fixture
def settings_e2e(database_url: str, eyemobile: EyemobileState) -> Settings:
    """Os `Settings` do e2e com o Eyemobile de loopback; nada sai da máquina."""
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=database_url,
        jwt_secret_key="segredo-de-teste-e2e-com-32-bytes-ou-mais",
        eyemobile_base_url=eyemobile.base_url,
        pos_credential_keys=SecretStr(f"teste:{Fernet.generate_key().decode()}"),
    )


async def _liga_o_pdv(client: AsyncClient, tokens: dict[str, Any]) -> None:
    resposta = await client.put(
        f"{API}/pos/connection/credentials",
        json={"access_key": ACCESS_KEY, "secret_key": SECRET_KEY},
        headers=auth(tokens),
    )
    assert resposta.is_success, resposta.text


async def _previa(client: AsyncClient, tokens: dict[str, Any]) -> Response:
    return await client.get(_IMPORTACAO, headers=auth(tokens))


async def test_o_dono_liga_e_o_gerente_importa(client: AsyncClient, cenario: Cenario) -> None:
    await _liga_o_pdv(client, cenario.owner)
    criado = await client.post(
        f"{API}/products",
        json={"name": "café", "group": "Bebidas quentes"},
        headers=auth(cenario.owner),
    )
    meu = criado.json()

    previa = await _previa(client, cenario.manager)
    assert previa.status_code == HTTPStatus.OK, previa.text
    itens = previa.json()["items"]
    assert [(i["pos_code"], i["name"], i["active"], i["status"]) for i in itens] == [
        ("1", "Café", True, "new"),
        ("2", "Pão", True, "new"),
        ("3", "Suco", False, "new"),
    ]
    assert itens[0]["same_name"] == [meu]

    pedido = {
        "create": [{"pos_code": "2", "name": "Pão francês", "group": "Padaria"}],
        "link": [{"pos_code": "1", "product_id": meu["id"]}],
    }
    feito = await client.post(_IMPORTACAO, json=pedido, headers=auth(cenario.manager))
    assert feito.status_code == HTTPStatus.OK, feito.text
    assert feito.json()["linked"] == [{**meu, "pos_code": "1", "version": 2}]
    assert feito.json()["skipped"] == []

    repetido = await client.post(_IMPORTACAO, json=pedido, headers=auth(cenario.owner))
    assert [i["reason"] for i in repetido.json()["skipped"]] == ["code_taken", "already_linked"]
    lista = await client.get(f"{API}/products", headers=auth(cenario.owner))
    assert [(p["name"], p["group"], p["pos_code"]) for p in lista.json()["products"]] == [
        ("Pão francês", "Padaria", "2"),
        ("café", "Bebidas quentes", "1"),
    ]
    depois = (await _previa(client, cenario.owner)).json()["items"]
    assert [i["status"] for i in depois] == ["linked", "linked", "new"]


async def test_sem_o_pdv_ligado_a_previa_e_409(client: AsyncClient, cenario: Cenario) -> None:
    resposta = await _previa(client, cenario.owner)
    assert resposta.status_code == HTTPStatus.CONFLICT
    assert resposta.json()["code"] == "pos_not_ready"


async def test_chaves_recusadas_nao_aparecem_na_resposta(
    client: AsyncClient, cenario: Cenario, eyemobile: EyemobileState
) -> None:
    await _liga_o_pdv(client, cenario.owner)
    eyemobile.scripted["/products"] = [ScriptedAnswer(status=401)]
    resposta = await _previa(client, cenario.manager)
    assert (resposta.status_code, resposta.json()["code"]) == (409, "pos_not_ready")
    assert ACCESS_KEY not in resposta.text
    assert SECRET_KEY not in resposta.text
