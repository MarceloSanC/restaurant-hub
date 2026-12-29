"""A ficha técnica pela API contra o Postgres: o aceite da issue #359 e a matriz papel x rota."""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.identity.conftest import login_do_dono
from tests.e2e.features.inventory.test_inventory_flow import _cadastra, _conta, _lanca
from tests.e2e.features.staff.conftest import ADMIN_EMAIL, API, Cenario, auth, fazer_login
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}


async def _produto(client: AsyncClient, tokens: dict[str, Any], nome: str = "Moqueca") -> str:
    resposta = await client.post(f"{API}/products", json={"name": nome}, headers=auth(tokens))
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["id"])


async def _grava(
    client: AsyncClient,
    tokens: dict[str, Any],
    produto: str,
    itens: dict[str, str],
    versao: int = 0,
) -> Response:
    corpo = {
        "items": [{"ingredient_id": i, "quantity": q} for i, q in itens.items()],
        "expected_version": versao,
    }
    return await client.put(f"{API}/products/{produto}/recipe", json=corpo, headers=auth(tokens))


async def _pendentes(client: AsyncClient, tokens: dict[str, Any]) -> list[str]:
    resposta = await client.get(f"{API}/products-without-recipe", headers=auth(tokens))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return [produto["name"] for produto in resposta.json()]


async def test_da_ficha_gravada_a_recusa_de_apagar_o_insumo(
    client: AsyncClient, cenario: Cenario
) -> None:
    gerente = cenario.manager
    peixe = await _cadastra(client, cenario, "Peixe")
    sal = await _cadastra(client, cenario, "Sal", "g")
    moqueca = await _produto(client, gerente)
    assert await _pendentes(client, gerente) == ["Moqueca"]

    gravada = await _grava(client, gerente, moqueca, {sal: "5", peixe: "0.35"})
    assert gravada.status_code == HTTPStatus.OK, gravada.text
    assert gravada.json() == {
        "product_id": moqueca,
        "version": 1,
        "items": [
            {"ingredient_id": peixe, "name": "Peixe", "measure": "kg", "quantity": "0.350"},
            {"ingredient_id": sal, "name": "Sal", "measure": "g", "quantity": "5"},
        ],
    }
    lida = await client.get(f"{API}/products/{moqueca}/recipe", headers=auth(cenario.owner))
    assert lida.json() == gravada.json()
    assert await _pendentes(client, gerente) == []

    # Com lançamento também, a recusa continua levando os produtos.
    await _lanca(client, cenario, peixe, "receipts", {"quantity": "3"})
    for insumo in (peixe, sal):
        recusa = await client.delete(
            f"{API}/units/{cenario.unidade_a}/ingredients/{insumo}", headers=auth(gerente)
        )
        assert recusa.status_code == HTTPStatus.CONFLICT, recusa.text
        assert recusa.json()["code"] == "ingredient_in_recipe"
        assert recusa.json()["products"] == [
            {"product_id": moqueca, "name": "Moqueca", "active": True}
        ]

    # Esvaziada a ficha, o produto volta à lista e o insumo sem lançamento se apaga.
    vazia = await _grava(client, gerente, moqueca, {}, versao=1)
    assert (vazia.json()["version"], vazia.json()["items"]) == (2, [])
    assert await _pendentes(client, gerente) == ["Moqueca"]
    apagado = await client.delete(
        f"{API}/units/{cenario.unidade_a}/ingredients/{sal}", headers=auth(gerente)
    )
    assert apagado.status_code == HTTPStatus.NO_CONTENT, apagado.text


async def test_de_duas_edicoes_simultaneas_vale_uma(client: AsyncClient, cenario: Cenario) -> None:
    insumo = await _cadastra(client, cenario)
    produto = await _produto(client, cenario.owner)

    respostas = await asyncio.gather(
        *(_grava(client, cenario.owner, produto, {insumo: str(q)}) for q in range(1, 7))
    )

    assert sorted(r.status_code for r in respostas) == [200, 409, 409, 409, 409, 409]
    recusa = next(r.json() for r in respostas if r.status_code == HTTPStatus.CONFLICT)
    assert recusa["code"] == "recipe_version_conflict"
    assert (recusa["expected_version"], recusa["current_version"]) == (0, 1)


async def test_as_recusas_de_negocio(client: AsyncClient, cenario: Cenario) -> None:
    insumo = await _cadastra(client, cenario)
    produto = await _produto(client, cenario.owner)
    casas = await _grava(client, cenario.owner, produto, {insumo: "0.0001"})
    zero = await _grava(client, cenario.owner, produto, {insumo: "0"})
    sem_insumo = await _grava(client, cenario.owner, produto, {"nada": "1"})
    repetido = await client.put(
        f"{API}/products/{produto}/recipe",
        json={
            "items": [{"ingredient_id": insumo, "quantity": "1"}] * 2,
            "expected_version": 0,
        },
        headers=auth(cenario.owner),
    )

    assert [(r.status_code, r.json()["code"]) for r in (casas, zero, sem_insumo, repetido)] == [
        (422, "invalid_quantity"),
        (422, "invalid_quantity"),
        (404, "ingredient_not_found"),
        (422, "duplicate_recipe_ingredient"),
    ]


async def test_produto_e_insumo_de_outro_restaurante_nao_sao_aceitos_nem_revelados(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    insumo = await _cadastra(client, cenario)
    produto = await _produto(client, cenario.owner)
    await _grava(client, cenario.owner, produto, {insumo: "1"})
    admin = await fazer_login(client, ADMIN_EMAIL)
    criado = await client.post(
        f"{API}/restaurants",
        json={"name": "Outro Restaurante", "owner": {"email": "dono@outro.com"}},
        headers=auth(admin),
    )
    assert criado.status_code == HTTPStatus.CREATED, criado.text
    outro = await login_do_dono(client, caixa_de_entrada, "dono@outro.com")

    async def recusas(alvo: str) -> list[tuple[int, str]]:
        leitura = await client.get(f"{API}/products/{alvo}/recipe", headers=auth(outro))
        gravacao = await _grava(client, outro, alvo, {})
        return [(r.status_code, r.text.replace(alvo, "X")) for r in (leitura, gravacao)]

    alheio = await recusas(produto)
    assert alheio == await recusas("nao-existe")
    assert {status for status, _ in alheio} == {404}
    assert await _pendentes(client, outro) == []

    proprio = await _produto(client, outro, "Do outro")
    com_insumo_alheio = await _grava(client, outro, proprio, {insumo: "1"})
    com_insumo_inexistente = await _grava(client, outro, proprio, {"nada": "1"})
    assert com_insumo_alheio.status_code == HTTPStatus.NOT_FOUND
    assert com_insumo_alheio.text.replace(insumo, "X") == com_insumo_inexistente.text.replace(
        "nada", "X"
    )


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Dono e gerente, de qualquer unidade; RH, funcionário e admin sem acesso (ADR 9.5.0001)."""
    admin = await fazer_login(client, ADMIN_EMAIL)
    como_dono = await client.post(
        f"{API}/auth/impersonation",
        json={"restaurant_id": cenario.restaurante_id},
        headers=auth(admin),
    )
    assert como_dono.status_code == HTTPStatus.OK, como_dono.text
    insumo = await _cadastra(client, cenario)
    atores: dict[str, tuple[dict[str, Any], bool]] = {
        "dono": (cenario.owner, True),
        "gerente": (await _conta(client, cenario, "manager", cenario.unidade_b), True),
        "rh": (await _conta(client, cenario, "hr", cenario.unidade_a), False),
        "funcionario": (await _conta(client, cenario, "employee", cenario.unidade_a), False),
        "admin": (admin, False),
        "admin como dono": (como_dono.json(), True),
    }

    for ator, (tokens, permitido) in atores.items():
        produto = await _produto(client, cenario.owner, f"Prato de {ator}")
        respostas = [
            await client.get(f"{API}/products/{produto}/recipe", headers=auth(tokens)),
            await _grava(client, tokens, produto, {insumo: "1"}),
            await client.get(f"{API}/products-without-recipe", headers=auth(tokens)),
        ]
        esperado = HTTPStatus.OK if permitido else HTTPStatus.FORBIDDEN
        assert [r.status_code for r in respostas] == [esperado] * 3, ator
        if not permitido:
            assert [r.json() for r in respostas] == [_CORPO_403] * 3, ator
