"""O ponto de reposição e o aviso pela API contra o Postgres: o aceite da issue #384."""

import asyncio
from http import HTTPStatus
from typing import Any

import pytest
from httpx import AsyncClient, Response

from tests.e2e.features.identity.conftest import login_do_dono
from tests.e2e.features.inventory.test_inventory_flow import (
    _CORPO_403,
    _cadastra,
    _conta,
    _lanca,
)
from tests.e2e.features.staff.conftest import ADMIN_EMAIL, API, Cenario, auth, fazer_login
from tests.fakes.shared.recording_email_sender import RecordingEmailSender

pytestmark = pytest.mark.e2e

_ASSUNTO = "Estoque para repor: Filial Centro"


async def _liga(client: AsyncClient, tokens: dict[str, Any], unidade: str) -> Response:
    return await client.put(
        f"{API}/units/{unidade}/stock-alert", json={"enabled": True}, headers=auth(tokens)
    )


async def _com_ponto(client: AsyncClient, cenario: Cenario, saldo: str, ponto: str) -> str:
    insumo = await _cadastra(client, cenario)
    await _lanca(client, cenario, insumo, "receipts", {"quantity": saldo})
    definido = await client.put(
        f"{API}/units/{cenario.unidade_a}/stock/{insumo}/reorder-point",
        json={"quantity": ponto},
        headers=auth(cenario.manager),
    )
    assert definido.status_code == HTTPStatus.OK, definido.text
    return insumo


def _avisos(caixa: RecordingEmailSender) -> list[str]:
    return [m.to for m in caixa.sent if m.subject == _ASSUNTO]


async def test_um_email_por_cruzamento_so_para_quem_ligou(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    insumo = await _com_ponto(client, cenario, "10", "5")
    assert (await _liga(client, cenario.owner, cenario.unidade_a)).json() == {"enabled": True}

    await _lanca(client, cenario, insumo, "losses", {"quantity": "5"})
    await _lanca(client, cenario, insumo, "losses", {"quantity": "1"})
    assert _avisos(caixa_de_entrada) == ["dono@cantina.com"]

    await _lanca(client, cenario, insumo, "receipts", {"quantity": "6"})
    await _lanca(client, cenario, insumo, "counts", {"counted_quantity": "2"})
    assert _avisos(caixa_de_entrada) == ["dono@cantina.com"] * 2

    lista = await client.get(
        f"{API}/units/{cenario.unidade_a}/reorder-points",
        params={"only_reached": True},
        headers=auth(cenario.manager),
    )
    assert [(i["balance"], i["shortfall"]) for i in lista.json()] == [("2.000", "3.000")]
    na_outra = await client.get(
        f"{API}/units/{cenario.unidade_b}/reorder-points", headers=auth(cenario.manager)
    )
    assert na_outra.json() == []


async def test_perdas_simultaneas_cruzam_uma_vez(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    insumo = await _com_ponto(client, cenario, "10", "5")
    await _liga(client, cenario.owner, cenario.unidade_a)

    respostas = await asyncio.gather(
        *(_lanca(client, cenario, insumo, "losses", {"quantity": "1"}) for _ in range(10))
    )

    assert {r.status_code for r in respostas} == {HTTPStatus.CREATED}
    assert _avisos(caixa_de_entrada) == ["dono@cantina.com"]


async def test_falha_no_envio_responde_201_e_o_lancamento_fica(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    insumo = await _com_ponto(client, cenario, "10", "5")
    await _liga(client, cenario.owner, cenario.unidade_a)
    caixa_de_entrada.start_failing(RuntimeError("smtp fora do ar"))

    perda = await _lanca(client, cenario, insumo, "losses", {"quantity": "8"})

    assert (perda.status_code, perda.json()["balance_after"]) == (HTTPStatus.CREATED, "2.000")
    historico = await client.get(
        f"{API}/units/{cenario.unidade_a}/stock/{insumo}/entries", headers=auth(cenario.manager)
    )
    assert historico.json()[0] == {**perda.json(), "recorded_by_name": None}


async def test_gerente_que_saiu_da_unidade_para_de_receber(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    insumo = await _com_ponto(client, cenario, "10", "5")
    gerente = await _conta(client, cenario, "manager", cenario.unidade_a)
    await _liga(client, gerente, cenario.unidade_a)
    await _liga(client, cenario.owner, cenario.unidade_a)
    eu = (await client.get(f"{API}/me", headers=auth(gerente))).json()
    saiu = await client.patch(
        f"{API}/users/{eu['user_id']}",
        json={"role": "manager", "unit_ids": [cenario.unidade_b]},
        headers=auth(cenario.owner),
    )
    assert saiu.status_code == HTTPStatus.OK, saiu.text

    await _lanca(client, cenario, insumo, "losses", {"quantity": "8"})

    assert _avisos(caixa_de_entrada) == ["dono@cantina.com"]


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """A mesma do estoque: dono e gerente na unidade deles (ADR 9.2.0002)."""
    insumo = await _com_ponto(client, cenario, "10", "5")
    unidade = cenario.unidade_a
    atores: dict[str, tuple[dict[str, Any], bool]] = {
        "dono": (cenario.owner, True),
        "gerente da unidade": (await _conta(client, cenario, "manager", unidade), True),
        "gerente de outra": (
            await _conta(client, cenario, "manager", cenario.unidade_b),
            False,
        ),
        "rh": (await _conta(client, cenario, "hr", unidade), False),
        "funcionario": (await _conta(client, cenario, "employee", unidade), False),
        "admin": (await fazer_login(client, ADMIN_EMAIL), False),
    }
    ponto = f"{API}/units/{unidade}/stock/{insumo}/reorder-point"
    rotas: list[tuple[str, str, Any, HTTPStatus]] = [
        ("GET", f"{API}/units/{unidade}/reorder-points", None, HTTPStatus.OK),
        ("PUT", ponto, {"quantity": "4"}, HTTPStatus.OK),
        ("DELETE", ponto, None, HTTPStatus.NO_CONTENT),
        ("GET", f"{API}/units/{unidade}/stock-alert", None, HTTPStatus.OK),
        ("PUT", f"{API}/units/{unidade}/stock-alert", {"enabled": True}, HTTPStatus.OK),
    ]

    for ator, (tokens, alcanca) in atores.items():
        for metodo, caminho, corpo, sucesso in rotas:
            resposta = await client.request(metodo, caminho, json=corpo, headers=auth(tokens))
            caso = f"{ator}: {metodo} {caminho} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (sucesso if alcanca else HTTPStatus.FORBIDDEN), caso
            if not alcanca:
                assert resposta.json() == _CORPO_403, caso


async def test_unidade_de_outro_restaurante_e_403(
    client: AsyncClient, cenario: Cenario, caixa_de_entrada: RecordingEmailSender
) -> None:
    admin = await fazer_login(client, ADMIN_EMAIL)
    outro = await client.post(
        f"{API}/restaurants",
        json={"name": "Bistrô", "owner": {"email": "dono@bistro.com"}},
        headers=auth(admin),
    )
    assert outro.status_code == HTTPStatus.CREATED, outro.text
    dono = await login_do_dono(client, caixa_de_entrada, "dono@bistro.com")

    for metodo, caminho, corpo in (
        ("GET", "reorder-points", None),
        ("PUT", "stock-alert", {"enabled": True}),
        ("PUT", "stock/qualquer/reorder-point", {"quantity": "1"}),
    ):
        resposta = await client.request(
            metodo,
            f"{API}/units/{cenario.unidade_a}/{caminho}",
            json=corpo,
            headers=auth(dono),
        )
        assert (resposta.status_code, resposta.json()) == (HTTPStatus.FORBIDDEN, _CORPO_403)
