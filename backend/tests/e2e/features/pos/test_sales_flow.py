"""A venda diária pela API contra o Postgres: o aceite da issue #353 e a matriz papel x rota."""

import asyncio
import pathlib
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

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
_MODELO = pathlib.Path(__file__).resolve().parents[4] / "docs/domain/pos/daily-sales-template.csv"


def _planilha(*linhas: str) -> bytes:
    """O que o Excel brasileiro grava em "CSV (separado por vírgulas)": cp1252 e CRLF."""
    return "\r\n".join(("dia;codigo;nome;quantidade;valor_total", *linhas, "")).encode("cp1252")


async def _envia(
    client: AsyncClient, tokens: dict[str, Any], unidade: str, conteudo: bytes
) -> Response:
    return await client.post(
        f"{API}/units/{unidade}/sales/imports",
        content=conteudo,
        headers={**auth(tokens), "Content-Type": "text/csv"},
    )


async def _dia(client: AsyncClient, cenario: Cenario, unidade: str, dia: str) -> Response:
    return await client.get(f"{API}/units/{unidade}/sales/days/{dia}", headers=auth(cenario.owner))


async def _conta(client: AsyncClient, cenario: Cenario, papel: str, unidade: str) -> dict[str, Any]:
    email = f"{papel}-{unidade[:8]}@cantina.com"
    resposta = await client.post(
        f"{API}/users",
        json={
            "email": email,
            "password": SENHA_PADRAO,
            "role": papel,
            "unit_ids": [unidade],
        },
        headers=auth(cenario.owner),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await fazer_login(client, email)


async def test_do_arquivo_modelo_aos_totais_e_a_reimportacao(
    client: AsyncClient, cenario: Cenario
) -> None:
    unidade = cenario.unidade_a
    primeira = await _envia(client, cenario.manager, unidade, _MODELO.read_bytes())
    assert primeira.status_code == HTTPStatus.OK, primeira.text
    assert [(d["day"], d["replaced"], d["amount"]) for d in primeira.json()["days"]] == [
        ("2026-12-01", False, "3898.02"),
        ("2026-12-02", False, "1789.90"),
    ]

    segunda = await _envia(
        client,
        cenario.owner,
        unidade,
        _planilha("02/12/2026;102;Café expresso;0,1;0,10", "02/12/2026;9;Pão;0,2;0,20"),
    )
    assert segunda.json()["days"] == [
        {"day": "2026-12-02", "replaced": True, "product_count": 2, "amount": "0.30"}
    ]

    nomeado = await client.put(f"{API}/me/name", json={"name": "Bia"}, headers=auth(cenario.owner))
    assert nomeado.status_code == HTTPStatus.NO_CONTENT, nomeado.text
    dia = (await _dia(client, cenario, unidade, "2026-12-02")).json()
    dono = (await client.get(f"{API}/me", headers=auth(cenario.owner))).json()
    assert (dia["amount"], dia["imported_by"]) == ("0.30", dono["user_id"])
    assert dia["imported_by_name"] == "Bia"
    assert [(p["product_code"], p["product_name"], p["quantity"]) for p in dia["products"]] == [
        ("102", "Café expresso", "0.100"),
        ("9", "Pão", "0.200"),
    ]
    mes = await client.get(
        f"{API}/units/{unidade}/sales", params={"month": "2026-12"}, headers=auth(cenario.manager)
    )
    assert mes.json()["amount"] == "3898.32"
    assert [d["day"] for d in mes.json()["days"]] == ["2026-12-01", "2026-12-02"]

    # A venda é da unidade: a outra não tem nada.
    outra = await _dia(client, cenario, cenario.unidade_b, "2026-12-01")
    assert (outra.status_code, outra.json()["code"]) == (404, "sales_day_not_found")


async def test_linha_invalida_recusa_tudo_e_diz_onde(client: AsyncClient, cenario: Cenario) -> None:
    unidade = cenario.unidade_a
    recusa = await _envia(
        client,
        cenario.manager,
        unidade,
        _planilha("01/12/2026;1;Pão;1;1,00", "02/12/2026;1;Pão;1;1.50", "03/12/2026;;Pão;0;1"),
    )

    assert recusa.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    corpo = recusa.json()
    assert (corpo["type"], corpo["code"]) == ("pos_error", "sales_file_rejected")
    assert [(p["line"], p["column"]) for p in corpo["problems"]] == [
        (3, "valor_total"),
        (4, "codigo"),
        (4, "quantidade"),
    ]
    assert (await _dia(client, cenario, unidade, "2026-12-01")).status_code == HTTPStatus.NOT_FOUND


async def test_envios_simultaneos_nao_somam_nem_se_misturam(
    client: AsyncClient, cenario: Cenario
) -> None:
    unidade = cenario.unidade_a
    planilhas = [
        _planilha(*(f"01/12/2026;{envio}-{n};Pão;1;{envio}" for n in range(20)))
        for envio in range(1, 7)
    ]

    respostas = await asyncio.gather(
        *(_envia(client, cenario.manager, unidade, planilha) for planilha in planilhas)
    )

    assert {r.status_code for r in respostas} == {HTTPStatus.OK}
    assert [r.json()["days"][0]["replaced"] for r in respostas].count(False) == 1
    dia = (await _dia(client, cenario, unidade, "2026-12-01")).json()
    envios = {p["product_code"].split("-")[0] for p in dia["products"]}
    assert (len(envios), len(dia["products"])) == (1, 20)
    assert dia["amount"] == f"{20 * int(envios.pop())}.00"


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Dono e gerente na unidade deles; RH, funcionário e admin sem acesso (ADR 10.1.0003)."""
    admin = await fazer_login(client, ADMIN_EMAIL)
    como_dono = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert como_dono.status_code == HTTPStatus.OK, como_dono.text
    unidade = cenario.unidade_a
    atores: dict[str, tuple[dict[str, Any], bool]] = {
        "dono": (cenario.owner, True),
        "gerente da unidade": (await _conta(client, cenario, "manager", unidade), True),
        "gerente de outra": (await _conta(client, cenario, "manager", cenario.unidade_b), False),
        "rh": (await _conta(client, cenario, "hr", unidade), False),
        "funcionario": (await _conta(client, cenario, "employee", unidade), False),
        "admin": (admin, False),
        "admin como dono": (como_dono.json(), True),
    }
    planilha = _planilha("01/12/2026;1;Pão;1;1")

    for ator, (tokens, permitido) in atores.items():
        respostas = [
            await _envia(client, tokens, unidade, planilha),
            await client.get(f"{API}/units/{unidade}/sales/days/2026-12-01", headers=auth(tokens)),
            await client.get(
                f"{API}/units/{unidade}/sales", params={"month": "2026-12"}, headers=auth(tokens)
            ),
        ]
        for resposta in respostas:
            caso = f"{ator}: {resposta.request.url} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (HTTPStatus.OK if permitido else 403), caso
            if not permitido:
                assert resposta.json() == _CORPO_403, caso


async def test_rh_continua_criando_gerente(client: AsyncClient, cenario: Cenario) -> None:
    """`manage_sales` é do gerente e não do RH; a decisão da issue #269 segue valendo."""
    rh = await _conta(client, cenario, "hr", cenario.unidade_a)
    resposta = await client.post(
        f"{API}/users",
        json={
            "email": "gerente-do-rh@cantina.com",
            "password": SENHA_PADRAO,
            "role": "manager",
            "unit_ids": [cenario.unidade_a],
        },
        headers=auth(rh),
    )

    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
