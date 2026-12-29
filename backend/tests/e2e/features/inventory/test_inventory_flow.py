"""O estoque pela API contra o Postgres: o aceite da issue #341 e a matriz papel x rota."""

import asyncio
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import uuid4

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


async def _cadastra(
    client: AsyncClient, cenario: Cenario, nome: str = "Tomate", medida: str = "kg"
) -> str:
    resposta = await client.post(
        f"{API}/units/{cenario.unidade_a}/ingredients",
        json={"name": nome, "measure": medida},
        headers=auth(cenario.manager),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["ingredient_id"])


async def _lanca(
    client: AsyncClient, cenario: Cenario, insumo: str, rota: str, corpo: dict[str, Any]
) -> Response:
    return await client.post(
        f"{API}/units/{cenario.unidade_a}/stock/{insumo}/{rota}",
        json=corpo,
        headers=auth(cenario.manager),
    )


async def _estoque(client: AsyncClient, cenario: Cenario, unidade: str) -> dict[str, Any]:
    resposta = await client.get(f"{API}/units/{unidade}/stock", headers=auth(cenario.manager))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return {item["ingredient_id"]: item for item in resposta.json()}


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


async def test_da_entrada_a_contagem_com_autor_e_instante(
    client: AsyncClient, cenario: Cenario
) -> None:
    insumo = await _cadastra(client, cenario)
    for quantidade in ("0.1", "0.1", "0.1"):
        entrada = await _lanca(client, cenario, insumo, "receipts", {"quantity": quantidade})
        assert entrada.status_code == HTTPStatus.CREATED, entrada.text
    assert entrada.json()["balance_after"] == "0.300"  # em ponto flutuante, 0.30000000000000004

    perda = await _lanca(client, cenario, insumo, "losses", {"quantity": "1", "note": "caiu"})
    assert (perda.json()["balance_after"], perda.json()["negative"]) == ("-0.700", True)
    estorno = await _lanca(client, cenario, insumo, "reversals", {"entry_number": 4})
    assert estorno.json()["balance_after"] == "0.300"
    contagem = await _lanca(
        client, cenario, insumo, "counts", {"counted_quantity": "0.25", "note": "fechamento"}
    )
    assert contagem.status_code == HTTPStatus.CREATED, contagem.text

    eu = (await client.get(f"{API}/me", headers=auth(cenario.manager))).json()
    corpo = contagem.json()
    assert (corpo["kind"], corpo["delta"], corpo["balance_after"]) == ("count", "-0.050", "0.250")
    assert corpo["recorded_by"] == eu["user_id"]
    assert corpo["recorded_at"].endswith("Z")

    # O dono lê o nome de quem lançou; o gerente não veria a conta do dono (issue #437).
    nomeado = await client.put(
        f"{API}/me/name", json={"name": "Zé Ø"}, headers=auth(cenario.manager)
    )
    assert nomeado.status_code == HTTPStatus.NO_CONTENT, nomeado.text
    historico = await client.get(
        f"{API}/units/{cenario.unidade_a}/stock/{insumo}/entries", headers=auth(cenario.owner)
    )
    assert [e["number"] for e in historico.json()] == [6, 5, 4, 3, 2, 1]
    assert historico.json()[0] == {**corpo, "recorded_by_name": "Zé Ø"}

    # O insumo é do restaurante; o saldo é da unidade.
    na_a = await _estoque(client, cenario, cenario.unidade_a)
    na_b = await _estoque(client, cenario, cenario.unidade_b)
    assert (na_a[insumo]["balance"], na_b[insumo]["balance"]) == ("0.250", "0.000")


async def test_pedidos_concorrentes_nao_perdem_lancamento(
    client: AsyncClient, cenario: Cenario
) -> None:
    insumo = await _cadastra(client, cenario)

    respostas = await asyncio.gather(
        *(_lanca(client, cenario, insumo, "receipts", {"quantity": "0.7"}) for _ in range(12)),
        *(_lanca(client, cenario, insumo, "losses", {"quantity": "0.2"}) for _ in range(12)),
    )

    assert {r.status_code for r in respostas} == {HTTPStatus.CREATED}
    assert sorted(r.json()["number"] for r in respostas) == list(range(1, 25))
    saldo = (await _estoque(client, cenario, cenario.unidade_a))[insumo]["balance"]
    assert Decimal(saldo) == Decimal("6.0")


@pytest.mark.parametrize(("rota", "saldo"), [("receipts", "2.000"), ("losses", "-2.000")])
async def test_o_envio_repetido_ao_mesmo_tempo_grava_um_lancamento(
    client: AsyncClient, cenario: Cenario, rota: str, saldo: str
) -> None:
    insumo = await _cadastra(client, cenario)
    corpo = {"quantity": "2", "note": "feira", "request_id": str(uuid4())}

    respostas = await asyncio.gather(
        *(_lanca(client, cenario, insumo, rota, corpo) for _ in range(4))
    )
    outro = await _lanca(client, cenario, insumo, rota, {**corpo, "quantity": "3"})

    assert {r.status_code for r in respostas} == {HTTPStatus.CREATED}
    assert all(r.json() == respostas[0].json() for r in respostas)
    assert (outro.status_code, outro.json()["code"]) == (409, "entry_request_reused")
    na_unidade = await _estoque(client, cenario, cenario.unidade_a)
    assert na_unidade[insumo]["balance"] == saldo


async def test_as_recusas_de_negocio(client: AsyncClient, cenario: Cenario) -> None:
    insumo = await _cadastra(client, cenario)
    gerente = auth(cenario.manager)
    unidade = f"{API}/units/{cenario.unidade_a}"
    repetido = await client.post(
        f"{unidade}/ingredients", json={"name": "Tomate", "measure": "g"}, headers=gerente
    )
    casas = await _lanca(client, cenario, insumo, "receipts", {"quantity": "0.0001"})
    await _lanca(client, cenario, insumo, "receipts", {"quantity": "100"})
    await _lanca(client, cenario, insumo, "counts", {"counted_quantity": "10"})
    anterior = await _lanca(client, cenario, insumo, "reversals", {"entry_number": 1})
    contagem = await _lanca(client, cenario, insumo, "reversals", {"entry_number": 2})
    em_uso = await client.delete(f"{unidade}/ingredients/{insumo}", headers=gerente)
    inexistente = await _lanca(client, cenario, "nada", "receipts", {"quantity": "1"})

    assert [
        (r.status_code, r.json()["code"])
        for r in (repetido, casas, anterior, contagem, em_uso, inexistente)
    ] == [
        (409, "duplicate_ingredient_name"),
        (422, "invalid_quantity"),
        (409, "entry_precedes_count"),
        (409, "entry_not_reversible"),
        (409, "ingredient_in_use"),
        (404, "ingredient_not_found"),
    ]


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Dono e gerente na unidade deles; RH, funcionário e admin sem acesso (ADR 9.2.0002)."""
    admin = await fazer_login(client, ADMIN_EMAIL)
    como_dono = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert como_dono.status_code == HTTPStatus.OK, como_dono.text
    unidade = cenario.unidade_a
    # ator → (alcança a unidade A, renomeia insumo)
    atores: dict[str, tuple[dict[str, Any], bool, bool]] = {
        "dono": (cenario.owner, True, True),
        "gerente da unidade": (await _conta(client, cenario, "manager", unidade), True, False),
        "gerente de outra": (
            await _conta(client, cenario, "manager", cenario.unidade_b),
            False,
            False,
        ),
        "rh": (await _conta(client, cenario, "hr", unidade), False, False),
        "funcionario": (await _conta(client, cenario, "employee", unidade), False, False),
        "admin": (admin, False, False),
        "admin como dono": (como_dono.json(), True, True),
    }

    for numero, (ator, (tokens, alcanca, renomeia)) in enumerate(atores.items()):
        insumo = await _cadastra(client, cenario, f"Insumo {numero}")
        descartavel = await _cadastra(client, cenario, f"Descartável {numero}")
        livro = f"{API}/units/{unidade}/stock/{insumo}"
        semente = await _lanca(client, cenario, insumo, "receipts", {"quantity": "5"})
        assert semente.status_code == HTTPStatus.CREATED, semente.text
        rotas: list[tuple[str, str, Any, HTTPStatus, bool]] = [
            ("GET", f"{API}/units/{unidade}/stock", None, HTTPStatus.OK, alcanca),
            ("GET", f"{livro}/entries", None, HTTPStatus.OK, alcanca),
            ("POST", f"{livro}/reversals", {"entry_number": 1}, HTTPStatus.CREATED, alcanca),
            ("POST", f"{livro}/receipts", {"quantity": "1"}, HTTPStatus.CREATED, alcanca),
            ("POST", f"{livro}/losses", {"quantity": "1"}, HTTPStatus.CREATED, alcanca),
            ("POST", f"{livro}/counts", {"counted_quantity": "1"}, HTTPStatus.CREATED, alcanca),
            (
                "POST",
                f"{API}/units/{unidade}/ingredients",
                {"name": f"Novo {numero}", "measure": "piece"},
                HTTPStatus.CREATED,
                alcanca,
            ),
            (
                "DELETE",
                f"{API}/units/{unidade}/ingredients/{descartavel}",
                None,
                HTTPStatus.NO_CONTENT,
                alcanca,
            ),
            (
                "PATCH",
                f"{API}/ingredients/{insumo}",
                {"name": f"Renomeado {numero}"},
                HTTPStatus.OK,
                renomeia,
            ),
        ]
        for metodo, caminho, corpo, sucesso, permitido in rotas:
            resposta = await client.request(metodo, caminho, json=corpo, headers=auth(tokens))
            caso = f"{ator}: {metodo} {caminho} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (sucesso if permitido else HTTPStatus.FORBIDDEN), caso
            if not permitido:
                assert resposta.json() == _CORPO_403, caso


async def test_unidade_inexistente_e_403_como_a_alheia(
    client: AsyncClient, cenario: Cenario
) -> None:
    resposta = await client.get(f"{API}/units/nao-existe/stock", headers=auth(cenario.owner))

    assert (resposta.status_code, resposta.json()) == (HTTPStatus.FORBIDDEN, _CORPO_403)


async def test_rh_continua_criando_gerente(client: AsyncClient, cenario: Cenario) -> None:
    """`manage_stock` é do gerente e não do RH; a decisão da issue #269 segue valendo."""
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
