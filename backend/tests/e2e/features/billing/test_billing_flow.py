"""A assinatura pela API contra o Postgres: o aceite da issue #356 e a matriz papel x rota."""

import asyncio
from datetime import date, timedelta
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import Engine, text

from tests.e2e.features.staff.conftest import (
    ADMIN_EMAIL,
    API,
    SENHA_PADRAO,
    Cenario,
    auth,
    fazer_login,
)

pytestmark = pytest.mark.e2e

_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}


async def _do_dono(client: AsyncClient, cenario: Cenario) -> dict[str, Any]:
    resposta = await client.get(f"{API}/subscription", headers=auth(cenario.owner))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    corpo: dict[str, Any] = resposta.json()
    return corpo


async def _marca(
    client: AsyncClient, admin: dict[str, Any], cenario: Cenario, periodo: str, valor: str = "20.00"
) -> Response:
    # Um dia já passado: a data do recebimento não pode estar no futuro.
    return await client.put(
        f"{API}/platform/subscriptions/{cenario.restaurante_id}/payments/{periodo}",
        json={"amount": valor, "received_on": "2026-01-01"},
        headers=auth(admin),
    )


async def test_o_restaurante_que_ja_existia_esta_em_teste_e_nada_se_bloqueia(
    client: AsyncClient, cenario: Cenario, engine: Engine
) -> None:
    """Sem linha nenhuma na tabela, como depois da migration num banco com restaurantes."""
    with engine.connect() as conexao:
        assert conexao.execute(text("SELECT count(*) FROM subscriptions")).scalar_one() == 0

    corpo = await _do_dono(client, cenario)

    assert (corpo["tenant_id"], corpo["restaurant_name"]) == (
        cenario.restaurante_id,
        "Cantina do Zé",
    )
    assert (corpo["status"], corpo["trial_ends_on"], corpo["paid_through"]) == ("trial", None, None)
    assert (corpo["unit_count"], corpo["unit_price"], corpo["monthly_amount"]) == (2, None, None)


async def test_suspensa_o_restaurante_continua_entrando(
    client: AsyncClient, cenario: Cenario, engine: Engine
) -> None:
    """Com o bloqueio desligado, o padrão; ligado, é `test_overdue_access.py`."""
    with engine.begin() as conexao:
        conexao.execute(
            text("INSERT INTO subscriptions VALUES (:t, NULL, '2026-01-31', 31, NULL)"),
            {"t": cenario.restaurante_id},
        )

    assert (await _do_dono(client, cenario))["status"] == "suspended"
    assert (await fazer_login(client, "gerente@cantina.com"))["access_token"]
    equipe = await client.get(f"{API}/me", headers=auth(cenario.manager))
    estoque = await client.get(
        f"{API}/units/{cenario.unidade_a}/stock", headers=auth(cenario.manager)
    )
    assert (equipe.status_code, estoque.status_code) == (HTTPStatus.OK, HTTPStatus.OK)


async def test_marcar_o_mesmo_pagamento_duas_vezes_nao_estende_duas_vezes(
    client: AsyncClient, cenario: Cenario
) -> None:
    admin = await fazer_login(client, ADMIN_EMAIL)
    periodo = (await _do_dono(client, cenario))["next_period"]

    juntas = await asyncio.gather(
        *(_marca(client, admin, cenario, periodo["starts_on"]) for _ in range(4))
    )
    outra_vez = await _marca(client, admin, cenario, periodo["starts_on"])

    assert {r.status_code for r in (*juntas, outra_vez)} == {HTTPStatus.OK}, juntas[0].text
    vista = await _do_dono(client, cenario)
    assert all(r.json() == vista for r in (*juntas, outra_vez))
    assert (vista["status"], vista["paid_through"]) == ("active", periodo["ends_on"])
    seguinte = date.fromisoformat(periodo["ends_on"]) + timedelta(days=1)
    assert vista["next_period"]["starts_on"] == seguinte.isoformat()

    # O mês seguinte é outro pagamento, e esse estende.
    adiantada = await _marca(client, admin, cenario, seguinte.isoformat())
    assert adiantada.json()["paid_through"] == vista["next_period"]["ends_on"]


async def test_as_recusas_de_negocio(client: AsyncClient, cenario: Cenario) -> None:
    admin = await fazer_login(client, ADMIN_EMAIL)
    periodo = (await _do_dono(client, cenario))["next_period"]["starts_on"]
    fora_de_vez = await _marca(client, admin, cenario, "2026-01-01")
    invalido = await _marca(client, admin, cenario, periodo, "0")
    await _marca(client, admin, cenario, periodo)
    divergente = await _marca(client, admin, cenario, periodo, "21.00")
    inexistente = await client.put(
        f"{API}/platform/subscriptions/nada/payments/{periodo}",
        json={"amount": "1", "received_on": "2026-01-01"},
        headers=auth(admin),
    )

    assert [
        (r.status_code, r.json()["code"]) for r in (fora_de_vez, invalido, divergente, inexistente)
    ] == [
        (409, "not_the_next_period"),
        (422, "invalid_money"),
        (409, "period_already_paid"),
        (404, "restaurant_not_found"),
    ]
    assert fora_de_vez.json()["expected_period_starts_on"] == periodo


async def _conta(client: AsyncClient, cenario: Cenario, papel: str) -> dict[str, Any]:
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


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """O dono vê a dele; o admin, todas, e marca; quem entrou como dono é dono (ADR 13.2.0001)."""
    admin = await fazer_login(client, ADMIN_EMAIL)
    como_dono = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert como_dono.status_code == HTTPStatus.OK, como_dono.text
    # ator → (vê a do restaurante, age na plataforma)
    atores: dict[str, tuple[dict[str, Any], bool, bool]] = {
        "dono": (cenario.owner, True, False),
        "gerente": (cenario.manager, False, False),
        "rh": (await _conta(client, cenario, "hr"), False, False),
        "funcionario": (await _conta(client, cenario, "employee"), False, False),
        "admin": (admin, False, True),
        "admin como dono": (como_dono.json(), True, False),
    }
    periodo = (await _do_dono(client, cenario))["next_period"]["starts_on"]
    pagamento = f"{API}/platform/subscriptions/{cenario.restaurante_id}/payments/{periodo}"
    corpo = {"amount": "20.00", "received_on": "2026-01-01"}

    for ator, (tokens, ve, plataforma) in atores.items():
        for metodo, caminho, enviado, permitido in (
            ("GET", f"{API}/subscription", None, ve),
            ("GET", f"{API}/platform/subscriptions", None, plataforma),
            ("PUT", pagamento, corpo, plataforma),
        ):
            resposta = await client.request(metodo, caminho, json=enviado, headers=auth(tokens))
            caso = f"{ator}: {metodo} {caminho} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (HTTPStatus.OK if permitido else 403), caso
            if not permitido:
                assert resposta.json() == _CORPO_403, caso


async def test_o_admin_lista_o_restaurante_com_a_mesma_assinatura_do_dono(
    client: AsyncClient, cenario: Cenario
) -> None:
    admin = await fazer_login(client, ADMIN_EMAIL)
    outro = await client.post(
        f"{API}/restaurants",
        json={"name": "Bistrô", "owner": {"email": "dono@bistro.com"}},
        headers=auth(admin),
    )
    assert outro.status_code == HTTPStatus.CREATED, outro.text

    lista = await client.get(f"{API}/platform/subscriptions", headers=auth(admin))

    assert [item["restaurant_name"] for item in lista.json()] == ["Bistrô", "Cantina do Zé"]
    assert lista.json()[1] == await _do_dono(client, cenario)
    assert (lista.json()[0]["unit_count"], lista.json()[0]["status"]) == (0, "trial")
