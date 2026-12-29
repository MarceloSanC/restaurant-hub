"""Os pedidos do PDV viram entregas, pela API, contra o Postgres e um Eyemobile de loopback.

É o aceite da issue #415.
"""

import asyncio
import logging
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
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
    order,
    order_item,
    shop,
)

pytestmark = pytest.mark.e2e

_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}
_CLIENTE = ("Ana Souza", "98888", "Rua das Flores", "Portão azul")


@pytest.fixture
def eyemobile() -> Iterator[EyemobileState]:
    with eyemobile_server(EyemobileState(shops=[shop("loja-1", "Centro")])) as state:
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


def _pedido(state: EyemobileState, numero: str, **campos: object) -> None:
    """Um pedido registrado agora: o dia da unidade é o de hoje em qualquer fuso."""
    state.orders.insert(0, order(numero, **campos))
    state.order_items[numero] = [order_item(datetime.now(UTC).isoformat(), "45.90")]


def _cancela(state: EyemobileState, numero: str) -> None:
    for item in state.order_items[numero]:
        item["status"] = 8


async def _grava_chaves(client: AsyncClient, cenario: Cenario) -> None:
    resposta = await client.put(
        f"{API}/pos/connection/credentials",
        json={"access_key": ACCESS_KEY, "secret_key": SECRET_KEY},
        headers=auth(cenario.owner),
    )
    assert resposta.is_success, resposta.text


async def _liga(client: AsyncClient, cenario: Cenario) -> None:
    await _grava_chaves(client, cenario)
    resposta = await client.put(
        f"{API}/units/{cenario.unidade_a}/pos-shop",
        json={"shop_id": "loja-1"},
        headers=auth(cenario.owner),
    )
    assert resposta.is_success, resposta.text


async def _importa(
    client: AsyncClient, cenario: Cenario, tokens: dict[str, Any] | None = None, **corpo: object
) -> Response:
    return await client.post(
        f"{API}/units/{cenario.unidade_a}/deliveries/pos-import",
        json=corpo,
        headers=auth(tokens or cenario.owner),
    )


async def _traz(client: AsyncClient, cenario: Cenario) -> dict[str, Any]:
    resposta = await _importa(client, cenario)
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    lido: dict[str, Any] = resposta.json()
    return lido


async def _na_entrega(
    client: AsyncClient, cenario: Cenario, metodo: str, caminho: str, corpo: dict[str, Any]
) -> dict[str, Any]:
    resposta = await client.request(
        metodo,
        f"{API}/units/{cenario.unidade_a}/{caminho}",
        json=corpo,
        headers=auth(cenario.owner),
    )
    assert resposta.is_success, resposta.text
    lido: dict[str, Any] = resposta.json()
    return lido


async def _do_dia(client: AsyncClient, cenario: Cenario) -> list[dict[str, Any]]:
    resposta = await client.get(
        f"{API}/units/{cenario.unidade_a}/deliveries", headers=auth(cenario.owner)
    )
    entregas: list[dict[str, Any]] = resposta.json()["deliveries"]
    return entregas


async def test_o_pedido_vira_entrega_pendente_e_o_sem_endereco_volta_com_o_motivo(
    client: AsyncClient,
    cenario: Cenario,
    engine: Engine,
    eyemobile: EyemobileState,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await _liga(client, cenario)
    _pedido(eyemobile, "p1")
    _pedido(eyemobile, "p2", address=None)
    _pedido(eyemobile, "p3", provider=1)

    with caplog.at_level(logging.DEBUG):
        feito = await _traz(client, cenario)

    (entrega,) = feito["imported"]
    assert entrega["customer"] == {
        "name": "Ana Souza",
        "address": "Rua das Flores, 10 - apto 3, Centro, Belo Horizonte - MG, 30110-000",
        "phone": "31 98888-7777",
    }
    assert (entrega["status"], entrega["amount_due"], entrega["note"]) == (
        "pending",
        "45.90",
        "Portão azul",
    )
    assert [(p["order_id"], p["reason"]) for p in feito["skipped"]] == [("p2", "address_missing")]
    assert (feito["cancelled"], feito["cancelled_after_leaving"]) == ([], [])
    assert await _do_dia(client, cenario) == [entrega]

    # Do cliente, só o que a entrega guarda, e nada no log.
    with engine.connect() as connection:
        banco = "".join(
            str(connection.execute(text(f"SELECT * FROM {tabela}")).all())
            for tabela in ("deliveries", "delivery_pos_orders")
        )
    for marca in CUSTOMER_MARKS:
        assert marca not in f"{banco} {feito} {caplog.text}", marca
    for marca in (*_CLIENTE, ACCESS_KEY, SECRET_KEY):
        assert marca not in caplog.text, marca


async def test_trazer_de_novo_nao_duplica_nem_desfaz_o_que_foi_feito_aqui(
    client: AsyncClient, cenario: Cenario, eyemobile: EyemobileState
) -> None:
    await _liga(client, cenario)
    _pedido(eyemobile, "p1")
    _pedido(eyemobile, "p2")
    duas = await asyncio.gather(_importa(client, cenario), _importa(client, cenario))
    assert [r.status_code for r in duas] == [HTTPStatus.OK] * 2
    criadas = [e["delivery_id"] for r in duas for e in r.json()["imported"]]
    assert len(criadas) == len({"p1", "p2"})

    editada = await _na_entrega(
        client,
        cenario,
        "PUT",
        f"deliveries/{criadas[0]}",
        {
            "customer_name": "Bia",
            "address": "Rua Nova, 2",
            "amount_due": "0",
            "expected_version": 1,
        },
    )
    falhou = await _na_entrega(
        client,
        cenario,
        "POST",
        f"deliveries/{criadas[1]}/failure",
        {"reason": "customer_absent", "expected_version": 1},
    )
    antes = await _do_dia(client, cenario)
    assert {e["delivery_id"]: e for e in antes} == {
        criadas[0]: editada,
        criadas[1]: falhou,
    }

    outra_vez = await _traz(client, cenario)

    assert outra_vez == {
        "day": outra_vez["day"],
        "imported": [],
        "cancelled": [],
        "cancelled_after_leaving": [],
        "skipped": [],
    }
    assert await _do_dia(client, cenario) == antes


async def test_a_venda_cancelada_encerra_a_pendente_e_so_avisa_da_que_saiu(
    client: AsyncClient, cenario: Cenario, eyemobile: EyemobileState
) -> None:
    await _liga(client, cenario)
    _pedido(eyemobile, "p1", name="Fica")
    _pedido(eyemobile, "p2", name="Saiu")
    criadas = {e["customer"]["name"]: e for e in (await _traz(client, cenario))["imported"]}
    entregador = await _na_entrega(
        client, cenario, "POST", "couriers", {"name": "João", "phone": "11 97777-6666"}
    )
    saiu = await _na_entrega(
        client,
        cenario,
        "POST",
        f"deliveries/{criadas['Saiu']['delivery_id']}/dispatch",
        {"courier_id": entregador["courier_id"], "expected_version": 1},
    )
    _cancela(eyemobile, "p1")
    _cancela(eyemobile, "p2")

    primeira, segunda = await _traz(client, cenario), await _traz(client, cenario)

    (encerrada,) = primeira["cancelled"]
    assert encerrada["delivery_id"] == criadas["Fica"]["delivery_id"]
    assert (encerrada["status"], encerrada["not_delivered_reason"]) == (
        "not_delivered",
        "cancelled",
    )
    assert primeira["cancelled_after_leaving"] == segunda["cancelled_after_leaving"] == [saiu]
    assert segunda["cancelled"] == []


async def test_sem_o_pdv_a_resposta_diz_o_que_falta(
    client: AsyncClient, cenario: Cenario, eyemobile: EyemobileState
) -> None:
    sem_chaves = await _importa(client, cenario)
    await _grava_chaves(client, cenario)
    sem_loja = await _importa(client, cenario)
    await _liga(client, cenario)
    eyemobile.scripted["/orders"] = [ScriptedAnswer(body=b"<html>")]
    torta = await _importa(client, cenario)
    antiga = await _importa(
        client, cenario, day=(datetime.now(UTC) - timedelta(days=4)).date().isoformat()
    )

    assert [(r.status_code, r.json()["code"]) for r in (sem_chaves, sem_loja, torta, antiga)] == [
        (409, "pos_keys_needed"),
        (409, "pos_shop_needed"),
        (502, "pos_unexpected_answer"),
        (422, "invalid_import_day"),
    ]
    assert await _do_dia(client, cenario) == []


async def test_matriz_de_papeis(
    client: AsyncClient, cenario: Cenario, eyemobile: EyemobileState
) -> None:
    await _liga(client, cenario)
    _pedido(eyemobile, "p1")

    async def conta(papel: str, unidade: str) -> dict[str, Any]:
        email = f"{papel}-{unidade[:8]}@cantina.com"
        corpo = {"email": email, "password": SENHA_PADRAO, "role": papel, "unit_ids": [unidade]}
        resposta = await client.post(f"{API}/users", json=corpo, headers=auth(cenario.owner))
        assert resposta.status_code == HTTPStatus.CREATED, resposta.text
        return await fazer_login(client, email)

    for negado in (
        await conta("manager", cenario.unidade_b),
        await conta("hr", cenario.unidade_a),
        await conta("employee", cenario.unidade_a),
        await fazer_login(client, ADMIN_EMAIL),
    ):
        resposta = await _importa(client, cenario, negado)
        assert (resposta.status_code, resposta.json()) == (HTTPStatus.FORBIDDEN, _CORPO_403)
    assert eyemobile.paths().count("/orders") == 0

    gerente = await _importa(client, cenario, await conta("manager", cenario.unidade_a))
    assert len(gerente.json()["imported"]) == 1
