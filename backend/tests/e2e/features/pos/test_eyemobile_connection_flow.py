"""A ligação com o Eyemobile pela API, contra o Postgres e um Eyemobile de loopback (issue #372)."""

import json
import logging
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from http import HTTPStatus
from typing import Any

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient, Response
from pydantic import SecretStr
from sqlalchemy import Engine, text

from restaurant_hub.shared.infrastructure.config.settings import Settings
from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    Cenario,
    auth,
    fazer_login,
)
from tests.fakes.features.pos.eyemobile_server import (
    ACCESS_KEY,
    CUSTOMER_MARKS,
    SECRET_KEY,
    EyemobileState,
    ScriptedAnswer,
    eyemobile_server,
    item,
    sale,
    shop,
)

pytestmark = pytest.mark.e2e

_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}
_CHAVES = {"access_key": ACCESS_KEY, "secret_key": f" {SECRET_KEY}\n"}
_LIGACAO = f"{API}/pos/connection"
# Dias passados em qualquer fuso; a hora do teste não muda o resultado.
_DIA_1 = datetime.now(UTC).date() - timedelta(days=5)
_DIA_2 = _DIA_1 + timedelta(days=1)


def _venda(numero: str, dia: date, *itens: dict[str, Any], loja: str = "loja-1") -> dict[str, Any]:
    return sale(numero, f"{dia.isoformat()}T15:00:00.000Z", *itens, shop_id=loja)


@pytest.fixture
def eyemobile() -> Iterator[EyemobileState]:
    state = EyemobileState(
        shops=[shop("loja-1", "Centro"), shop("loja-2", "Praia")],
        sales=[
            _venda("v1", _DIA_1, item("1", "Café", "2", 20), item("2", "Pão", "1", 5)),
            _venda("v2", _DIA_1, item("1", "Café", "1", 10)),
            _venda("v3", _DIA_1, item("9", "Outro", "1", 900), loja="loja-2"),
            _venda("v4", _DIA_2, item("2", "Pão", "3", 15)),
        ],
    )
    with eyemobile_server(state):
        yield state


@pytest.fixture
def chaves_do_servidor() -> str:
    return f"teste:{Fernet.generate_key().decode()}"


@pytest.fixture
def settings_e2e(database_url: str, eyemobile: EyemobileState, chaves_do_servidor: str) -> Settings:
    """Os `Settings` do e2e com o Eyemobile de loopback; nada sai da máquina."""
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        database_url=database_url,
        jwt_secret_key="segredo-de-teste-e2e-com-32-bytes-ou-mais",
        eyemobile_base_url=eyemobile.base_url,
        pos_credential_keys=SecretStr(chaves_do_servidor),
    )


async def _grava_chaves(client: AsyncClient, tokens: dict[str, Any]) -> Response:
    return await client.put(f"{_LIGACAO}/credentials", json=_CHAVES, headers=auth(tokens))


async def _liga(client: AsyncClient, tokens: dict[str, Any], unidade: str, loja: str) -> Response:
    return await client.put(
        f"{API}/units/{unidade}/pos-shop", json={"shop_id": loja}, headers=auth(tokens)
    )


async def _sincroniza(client: AsyncClient, tokens: dict[str, Any], unidade: str) -> Response:
    return await client.post(
        f"{API}/units/{unidade}/sales/syncs",
        json={"first_day": _DIA_1.isoformat(), "last_day": _DIA_2.isoformat()},
        headers=auth(tokens),
    )


async def _dia(client: AsyncClient, cenario: Cenario, unidade: str, dia: date) -> dict[str, Any]:
    resposta = await client.get(
        f"{API}/units/{unidade}/sales/days/{dia.isoformat()}", headers=auth(cenario.owner)
    )
    corpo: dict[str, Any] = resposta.json()
    return corpo


async def test_da_chave_a_venda_e_nada_secreto_volta_nem_vai_para_o_log(
    client: AsyncClient,
    cenario: Cenario,
    engine: Engine,
    eyemobile: EyemobileState,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    unidade = cenario.unidade_a
    respostas = [
        await _grava_chaves(client, cenario.owner),
        await client.get(f"{API}/pos/shops", headers=auth(cenario.owner)),
        await _liga(client, cenario.owner, unidade, "loja-1"),
        await _sincroniza(client, cenario.manager, unidade),
        await client.get(_LIGACAO, headers=auth(cenario.owner)),
    ]
    gravou, lojas, _, sincronia, ligacao = respostas

    assert [r.status_code for r in respostas] == [204, 200, 200, 200, 200]
    assert gravou.content == b""
    assert [loja["name"] for loja in lojas.json()["shops"]] == ["Centro", "Praia"]
    assert sincronia.json() == {
        "days": [
            {
                "day": _DIA_1.isoformat(),
                "replaced": False,
                "product_count": 2,
                "amount": "35.00",
            },
            {
                "day": _DIA_2.isoformat(),
                "replaced": False,
                "product_count": 1,
                "amount": "15.00",
            },
        ],
        "kept_days": [],
        "refund_count": 0,
        "unmatched_sale_count": 0,
    }
    corpo = ligacao.json()
    assert (corpo["connected"], corpo["links"][0]["shop_name"]) == (True, "Centro")
    assert set(corpo) == {"connected", "saved_at", "links"}

    dia = await _dia(client, cenario, unidade, _DIA_1)
    gerente = (await client.get(f"{API}/me", headers=auth(cenario.manager))).json()
    assert (dia["source"], dia["imported_by"]) == ("sync", gerente["user_id"])
    assert [(p["product_code"], p["quantity"], p["amount"]) for p in dia["products"]] == [
        ("1", "3.000", "30.00"),
        ("2", "1.000", "5.00"),
    ]

    # Nem a chave nem o cliente final: na resposta, no log ou no banco.
    with engine.connect() as connection:
        banco = "".join(
            str(connection.execute(text(f"SELECT * FROM {tabela}")).all())
            for tabela in ("pos_credentials", "pos_shop_links", "sales_days", "sales_day_products")
        )
    assert "teste" in banco  # a linha da chave está lá, com o id da chave do servidor
    onde = {
        "resposta": "".join(r.text for r in respostas) + json.dumps(dia, ensure_ascii=False),
        "log": caplog.text,
        "banco": banco,
    }
    for lugar, conteudo in onde.items():
        for proibido in (ACCESS_KEY, SECRET_KEY, *CUSTOMER_MARKS):
            assert proibido not in conteudo, f"{proibido!r} em {lugar}"
    assert eyemobile.paths().count("/transactions") == 1


async def test_sincronizar_duas_vezes_substitui_e_a_falha_no_meio_nao_muda_nada(
    client: AsyncClient, cenario: Cenario, eyemobile: EyemobileState
) -> None:
    unidade = cenario.unidade_a
    await _grava_chaves(client, cenario.owner)
    await _liga(client, cenario.owner, unidade, "loja-1")
    await _sincroniza(client, cenario.manager, unidade)

    eyemobile.sales.append(_venda("v5", _DIA_1, item("3", "Suco", "1", 1)))
    segunda = await _sincroniza(client, cenario.manager, unidade)
    assert [(d["replaced"], d["amount"]) for d in segunda.json()["days"]] == [
        (True, "36.00"),
        (True, "15.00"),
    ]
    antes = [await _dia(client, cenario, unidade, dia) for dia in (_DIA_1, _DIA_2)]

    # A primeira página chega cheia, com vendas novas; a segunda vem torta.
    pagina = {
        "limit": 100,
        "offset": 0,
        "has_more": True,
        "data": [_venda(f"n{n}", _DIA_1, item("1", "Café", "1", 9)) for n in range(100)],
    }
    eyemobile.scripted["/transactions"] = [
        ScriptedAnswer(body=json.dumps(pagina).encode()),
        ScriptedAnswer(body=b"{"),
    ]
    falha = await _sincroniza(client, cenario.manager, unidade)

    assert (falha.status_code, falha.json()["code"]) == (502, "sales_feed_unexpected_answer")
    assert eyemobile.scripted["/transactions"] == []
    assert [await _dia(client, cenario, unidade, dia) for dia in (_DIA_1, _DIA_2)] == antes


async def test_o_que_falta_na_ligacao_e_409_e_nunca_401(
    client: AsyncClient, cenario: Cenario, eyemobile: EyemobileState
) -> None:
    a, b, dono = cenario.unidade_a, cenario.unidade_b, cenario.owner

    async def recusa(resposta: Response) -> tuple[int, str]:
        return resposta.status_code, resposta.json()["code"]

    assert await recusa(await _sincroniza(client, dono, a)) == (409, "pos_connection_missing")
    await _grava_chaves(client, dono)
    assert await recusa(await _sincroniza(client, dono, a)) == (409, "unit_not_linked")
    assert await recusa(await _liga(client, dono, a, "loja-9")) == (
        409,
        "sales_feed_shop_not_found",
    )
    assert (await _liga(client, dono, a, "loja-1")).status_code == HTTPStatus.OK
    assert await recusa(await _liga(client, dono, b, "loja-1")) == (409, "shop_already_linked")

    await client.put(
        f"{_LIGACAO}/credentials",
        json={"access_key": "outra", "secret_key": "errada"},
        headers=auth(dono),
    )
    assert await recusa(await _sincroniza(client, dono, a)) == (
        409,
        "sales_feed_credentials_refused",
    )


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Só o dono mexe na chave e na loja; o gerente sincroniza a unidade dele (ADR 10.3.0002)."""
    unidade, outra = cenario.unidade_a, cenario.unidade_b
    admin = await fazer_login(client, ADMIN_EMAIL)
    como_dono = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert como_dono.status_code == HTTPStatus.OK, como_dono.text

    async def conta(papel: str, da_unidade: str) -> dict[str, Any]:
        email = f"{papel}-{da_unidade[:8]}@cantina.com"
        criada = await client.post(
            f"{API}/users",
            json={
                "email": email,
                "password": SENHA_PADRAO,
                "role": papel,
                "unit_ids": [da_unidade],
            },
            headers=auth(cenario.owner),
        )
        assert criada.status_code == HTTPStatus.CREATED, criada.text
        tokens: dict[str, Any] = await fazer_login(client, email)
        return tokens

    await _grava_chaves(client, cenario.owner)
    await _liga(client, cenario.owner, unidade, "loja-1")
    # Cada ator: mexe na ligação? sincroniza a unidade?
    atores: dict[str, tuple[dict[str, Any], bool, bool]] = {
        "dono": (cenario.owner, True, True),
        "admin como dono": (como_dono.json(), True, True),
        "gerente da unidade": (await conta("manager", unidade), False, True),
        "gerente de outra": (await conta("manager", outra), False, False),
        "rh": (await conta("hr", unidade), False, False),
        "funcionario": (await conta("employee", unidade), False, False),
        "admin": (admin, False, False),
    }

    for ator, (tokens, liga, sincroniza) in atores.items():
        sincronia = await _sincroniza(client, tokens, unidade)
        loja = f"{API}/units/{unidade}/pos-shop"
        da_ligacao = [
            await client.get(_LIGACAO, headers=auth(tokens)),
            await client.get(f"{API}/pos/shops", headers=auth(tokens)),
            await client.delete(loja, headers=auth(tokens)),
            await _liga(client, tokens, unidade, "loja-1"),
            await client.delete(f"{_LIGACAO}/credentials", headers=auth(tokens)),
            await _grava_chaves(client, tokens),
        ]
        for resposta, permitido in [(sincronia, sincroniza), *((r, liga) for r in da_ligacao)]:
            caso = f"{ator}: {resposta.request.method} {resposta.request.url}: {resposta.text}"
            assert resposta.is_success is permitido, caso
            if not permitido:
                assert (resposta.status_code, resposta.json()) == (403, _CORPO_403), caso


@pytest.mark.parametrize("chaves_do_servidor", [""])
async def test_sem_chave_de_cifragem_gravar_e_recusado_e_nada_fica(
    client: AsyncClient, cenario: Cenario, engine: Engine
) -> None:
    recusa = await _grava_chaves(client, cenario.owner)

    assert recusa.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert recusa.json()["code"] == "credential_encryption_not_configured"
    assert ACCESS_KEY not in recusa.text
    torta = await client.put(
        f"{_LIGACAO}/credentials", json={"access_key": ACCESS_KEY}, headers=auth(cenario.owner)
    )
    assert torta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert ACCESS_KEY not in torta.text
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM pos_credentials")).scalar_one() == 0
    # O resto do módulo segue: a situação responde, e o envio por arquivo também.
    ligacao = await client.get(_LIGACAO, headers=auth(cenario.owner))
    assert ligacao.json() == {"connected": False, "saved_at": None, "links": []}
