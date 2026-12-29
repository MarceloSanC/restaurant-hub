"""As saídas pela API contra o Postgres: o aceite da issue #386 e a matriz papel x rota."""

import asyncio
import logging
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qs, urlsplit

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
_CLIENTE = {
    "customer_name": "Maria Souza",
    "address": "Rua das Flores, 10",
    "customer_phone": "(11) 98888-7777",
    "amount_due": "45.90",
    "note": "Portão azul",
}
_ENTREGADOR = {"name": "João Pereira", "phone": "11 97777-6666"}


async def _posta(
    client: AsyncClient,
    cenario: Cenario,
    caminho: str,
    corpo: dict[str, Any] | None = None,
    unidade: str | None = None,
) -> Response:
    return await client.post(
        f"{API}/units/{unidade or cenario.unidade_a}/{caminho}",
        json=corpo,
        headers=auth(cenario.owner),
    )


async def _novo(
    client: AsyncClient,
    cenario: Cenario,
    caminho: str,
    corpo: dict[str, Any],
    unidade: str | None = None,
) -> dict[str, Any]:
    resposta = await _posta(client, cenario, caminho, corpo, unidade)
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    criado: dict[str, Any] = resposta.json()
    return criado


async def _entregador(client: AsyncClient, cenario: Cenario) -> str:
    return str((await _novo(client, cenario, "couriers", _ENTREGADOR))["courier_id"])


async def _entrega(client: AsyncClient, cenario: Cenario) -> str:
    return str((await _novo(client, cenario, "deliveries", _CLIENTE))["delivery_id"])


def _paradas(*entregas: str, versao: int = 1) -> list[dict[str, Any]]:
    return [{"delivery_id": entrega, "expected_version": versao} for entrega in entregas]


async def _saida(
    client: AsyncClient, cenario: Cenario, entregador: str, *entregas: str, versao: int = 1
) -> dict[str, Any]:
    corpo = {"courier_id": entregador, "stops": _paradas(*entregas, versao=versao)}
    return await _novo(client, cenario, "runs", corpo)


async def _passa(
    client: AsyncClient, cenario: Cenario, caminho: str, corpo: dict[str, Any] | None = None
) -> dict[str, Any]:
    resposta = await _posta(client, cenario, caminho, corpo)
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    lido: dict[str, Any] = resposta.json()
    return lido


async def _estados(client: AsyncClient, cenario: Cenario) -> dict[str, str]:
    resposta = await client.get(
        f"{API}/units/{cenario.unidade_a}/deliveries", headers=auth(cenario.owner)
    )
    return {e["delivery_id"]: e["status"] for e in resposta.json()["deliveries"]}


async def test_da_montagem_a_segunda_tentativa(
    client: AsyncClient, cenario: Cenario, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        entregador = await _entregador(client, cenario)
        um, dois, tres = [await _entrega(client, cenario) for _ in range(3)]
        montada = await _saida(client, cenario, entregador, um, dois)
        rota = f"runs/{montada['run_id']}"
        reordenada = await client.put(
            f"{API}/units/{cenario.unidade_a}/{rota}",
            json={
                "courier_id": entregador,
                "stops": [*_paradas(tres), *_paradas(um, versao=2)],
                "expected_version": montada["version"],
            },
            headers=auth(cenario.owner),
        )
        em_rota = await _passa(client, cenario, f"{rota}/departure", {"expected_version": 2})
        na_rua = await _estados(client, cenario)
        # Uma parada pela saída, a outra pela rota da entrega sozinha.
        falhou = await _passa(
            client, cenario, f"{rota}/stops/{um}/failure", {"reason": "customer_absent"}
        )
        versao = falhou["stops"][0]["delivery"]["version"]
        await _passa(client, cenario, f"deliveries/{tres}/completion", {"expected_version": versao})
        lida = await client.get(
            f"{API}/units/{cenario.unidade_a}/{rota}", headers=auth(cenario.owner)
        )
        atrasada = await _posta(
            client, cenario, "runs", {"courier_id": entregador, "stops": _paradas(um)}
        )
        segunda = await _saida(client, cenario, entregador, um, versao=4)
        do_dia = await client.get(
            f"{API}/units/{cenario.unidade_a}/runs", headers=auth(cenario.owner)
        )

    assert reordenada.status_code == HTTPStatus.OK, reordenada.text
    assert [s["delivery"]["delivery_id"] for s in em_rota["stops"]] == [tres, um]
    assert na_rua == {um: "en_route", dois: "pending", tres: "en_route"}
    assert falhou["status"] == "en_route"
    encerrada = lida.json()
    assert encerrada["status"] == "finished"
    assert [s["outcome"] for s in encerrada["stops"]] == ["delivered", "not_delivered"]
    assert (atrasada.status_code, atrasada.json()["code"]) == (409, "delivery_version_conflict")
    assert segunda["stops"][0]["delivery"]["status"] == "pending"
    assert [r["run_id"] for r in do_dia.json()["runs"]] == [montada["run_id"], segunda["run_id"]]
    # O link leva só o endereço.
    link = urlsplit(montada["stops"][0]["map_url"])
    assert parse_qs(link.query) == {"api": ["1"], "destination": [_CLIENTE["address"]]}
    for pessoal in ("Maria Souza", "Flores", "98888", "Portão", "João Pereira", "97777"):
        assert pessoal not in caplog.text


async def test_duas_saidas_simultaneas_nao_levam_a_mesma_entrega(
    client: AsyncClient, cenario: Cenario
) -> None:
    entregador = await _entregador(client, cenario)
    entrega = await _entrega(client, cenario)
    corpo = {"courier_id": entregador, "stops": _paradas(entrega)}

    respostas = await asyncio.gather(
        *(_posta(client, cenario, "runs", corpo) for _ in range(4)),
        _posta(
            client,
            cenario,
            f"deliveries/{entrega}/dispatch",
            {"courier_id": entregador, "expected_version": 1},
        ),
    )

    venceram = [r for r in respostas if r.status_code < HTTPStatus.BAD_REQUEST]
    perderam = [r for r in respostas if r.status_code >= HTTPStatus.BAD_REQUEST]
    assert len(venceram) == 1, [r.text for r in respostas]
    assert {r.status_code for r in perderam} == {HTTPStatus.CONFLICT}
    assert {r.json()["code"] for r in perderam} <= {
        "delivery_in_open_run",
        "delivery_version_conflict",
        "invalid_delivery_transition",
    }


async def test_as_recusas_de_negocio(client: AsyncClient, cenario: Cenario) -> None:
    entregador = await _entregador(client, cenario)
    de_fora = await _novo(client, cenario, "couriers", _ENTREGADOR, cenario.unidade_b)
    inativo = await _entregador(client, cenario)
    await client.put(
        f"{API}/units/{cenario.unidade_a}/couriers/{inativo}",
        json={**_ENTREGADOR, "active": False, "expected_version": 1},
        headers=auth(cenario.owner),
    )
    entrega, outra = await _entrega(client, cenario), await _entrega(client, cenario)
    alheia = await _novo(client, cenario, "deliveries", _CLIENTE, cenario.unidade_b)
    saida = await _saida(client, cenario, entregador, entrega)
    vazia = await _saida(client, cenario, entregador)
    rota = f"runs/{saida['run_id']}"

    async def abre(por: str, *entregas: str, versao: int = 1) -> Response:
        corpo = {"courier_id": por, "stops": _paradas(*entregas, versao=versao)}
        return await _posta(client, cenario, "runs", corpo)

    antes_de_sair = [
        await abre(inativo, outra),
        await abre(de_fora["courier_id"], outra),
        await abre(entregador, alheia["delivery_id"]),
        await abre(entregador, entrega, versao=2),
        await abre(entregador, outra, outra),
        await _posta(client, cenario, f"{rota}/stops/{entrega}/completion"),
        await _posta(client, cenario, f"runs/{vazia['run_id']}/departure", {"expected_version": 1}),
        await _posta(client, cenario, f"{rota}/departure", {"expected_version": 9}),
        await _posta(
            client, cenario, f"{rota}/departure", {"expected_version": 1}, cenario.unidade_b
        ),
    ]
    await _passa(client, cenario, f"{rota}/departure", {"expected_version": 1})
    na_rua = [
        await _posta(client, cenario, f"{rota}/cancellation", {"expected_version": 2}),
        await _posta(client, cenario, f"{rota}/stops/{outra}/completion"),
    ]
    await _passa(client, cenario, f"{rota}/stops/{entrega}/completion")
    repetido = await _posta(client, cenario, f"{rota}/stops/{entrega}/completion")

    assert [(r.status_code, r.json()["code"]) for r in (*antes_de_sair, *na_rua, repetido)] == [
        (409, "inactive_courier"),
        (404, "courier_not_found"),
        (404, "delivery_not_found"),
        (409, "delivery_in_open_run"),
        (422, "invalid_run_stops"),
        (409, "invalid_run_status"),
        (409, "empty_run"),
        (409, "run_version_conflict"),
        (404, "run_not_found"),
        (409, "invalid_run_status"),
        (404, "delivery_not_in_run"),
        (409, "stop_already_settled"),
    ]


async def _conta(client: AsyncClient, cenario: Cenario, papel: str, unidade: str) -> dict[str, Any]:
    email = f"{papel}-{unidade[:8]}@cantina.com"
    resposta = await client.post(
        f"{API}/users",
        json={"email": email, "password": SENHA_PADRAO, "role": papel, "unit_ids": [unidade]},
        headers=auth(cenario.owner),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await fazer_login(client, email)


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """A permissão é a das entregas: dono e gerente na unidade deles (ADR 12.2.0001)."""
    unidade = cenario.unidade_a
    atores: dict[str, tuple[dict[str, Any], bool]] = {
        "dono": (cenario.owner, True),
        "gerente da unidade": (await _conta(client, cenario, "manager", unidade), True),
        "gerente de outra": (await _conta(client, cenario, "manager", cenario.unidade_b), False),
        "rh": (await _conta(client, cenario, "hr", unidade), False),
        "funcionario": (await _conta(client, cenario, "employee", unidade), False),
        "admin": (await fazer_login(client, ADMIN_EMAIL), False),
    }
    entregador = await _entregador(client, cenario)

    for ator, (tokens, alcanca) in atores.items():
        base = f"{API}/units/{unidade}/runs"
        um, dois = await _entrega(client, cenario), await _entrega(client, cenario)
        plano = {"courier_id": entregador, "stops": _paradas(um, dois, versao=2)}
        saida = f"{base}/{(await _saida(client, cenario, entregador, um, dois))['run_id']}"
        desistida = f"{base}/{(await _saida(client, cenario, entregador))['run_id']}"
        rotas: list[tuple[str, str, Any, HTTPStatus]] = [
            ("GET", base, None, HTTPStatus.OK),
            ("POST", base, {**plano, "stops": []}, HTTPStatus.CREATED),
            ("GET", saida, None, HTTPStatus.OK),
            ("PUT", saida, {**plano, "expected_version": 1}, HTTPStatus.OK),
            ("POST", f"{desistida}/cancellation", {"expected_version": 1}, HTTPStatus.OK),
            ("POST", f"{saida}/departure", {"expected_version": 2}, HTTPStatus.OK),
            ("POST", f"{saida}/stops/{um}/completion", None, HTTPStatus.OK),
            ("POST", f"{saida}/stops/{dois}/failure", {"reason": "other"}, HTTPStatus.OK),
        ]
        for metodo, caminho, corpo, sucesso in rotas:
            resposta = await client.request(metodo, caminho, json=corpo, headers=auth(tokens))
            caso = f"{ator}: {metodo} {caminho} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (sucesso if alcanca else HTTPStatus.FORBIDDEN), caso
            if not alcanca:
                assert resposta.json() == _CORPO_403, caso
