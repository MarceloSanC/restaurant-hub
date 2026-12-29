"""As entregas pela API contra o Postgres: o aceite da issue #355 e a matriz papel x rota."""

import asyncio
import logging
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
_CLIENTE = {
    "customer_name": "Maria Souza",
    "address": "Rua das Flores, 10",
    "customer_phone": "(11) 98888-7777",
    "amount_due": "45.90",
    "note": "Portão azul",
}
_ENTREGADOR = {"name": "João Pereira", "phone": "11 97777-6666"}


async def _posta(
    client: AsyncClient, cenario: Cenario, caminho: str, corpo: dict[str, Any]
) -> Response:
    return await client.post(
        f"{API}/units/{cenario.unidade_a}/{caminho}", json=corpo, headers=auth(cenario.manager)
    )


async def _entregador(client: AsyncClient, cenario: Cenario) -> str:
    resposta = await _posta(client, cenario, "couriers", _ENTREGADOR)
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["courier_id"])


async def _entrega(client: AsyncClient, cenario: Cenario) -> str:
    resposta = await _posta(client, cenario, "deliveries", _CLIENTE)
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return str(resposta.json()["delivery_id"])


async def _lista(client: AsyncClient, cenario: Cenario, unidade: str) -> dict[str, Any]:
    resposta = await client.get(f"{API}/units/{unidade}/deliveries", headers=auth(cenario.owner))
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    corpo: dict[str, Any] = resposta.json()
    return corpo


async def _conta(client: AsyncClient, cenario: Cenario, papel: str, unidade: str) -> dict[str, Any]:
    email = f"{papel}-{unidade[:8]}@cantina.com"
    resposta = await client.post(
        f"{API}/users",
        json={"email": email, "password": SENHA_PADRAO, "role": papel, "unit_ids": [unidade]},
        headers=auth(cenario.owner),
    )
    assert resposta.status_code == HTTPStatus.CREATED, resposta.text
    return await fazer_login(client, email)


async def test_da_digitacao_a_entrega_e_desativar_nao_apaga_o_historico(
    client: AsyncClient, cenario: Cenario, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        entregador = await _entregador(client, cenario)
        entrega = await _entrega(client, cenario)
        saida = await _posta(
            client,
            cenario,
            f"deliveries/{entrega}/dispatch",
            {"courier_id": entregador, "expected_version": 1},
        )
        fim = await _posta(
            client, cenario, f"deliveries/{entrega}/completion", {"expected_version": 2}
        )
        desativado = await client.put(
            f"{API}/units/{cenario.unidade_a}/couriers/{entregador}",
            json={**_ENTREGADOR, "active": False, "expected_version": 1},
            headers=auth(cenario.manager),
        )
        na_a = await _lista(client, cenario, cenario.unidade_a)
        na_b = await _lista(client, cenario, cenario.unidade_b)

    assert (saida.status_code, saida.json()["status"]) == (HTTPStatus.OK, "en_route")
    assert (fim.status_code, fim.json()["status"]) == (HTTPStatus.OK, "delivered")
    assert (desativado.status_code, desativado.json()["active"]) == (HTTPStatus.OK, False)
    assert na_a["deliveries"] == [fim.json()]
    assert fim.json()["courier_id"] == entregador
    assert fim.json()["customer"]["name"] == _CLIENTE["customer_name"]
    assert na_b["deliveries"] == []
    ativos = await client.get(
        f"{API}/units/{cenario.unidade_a}/couriers", headers=auth(cenario.manager)
    )
    todos = await client.get(
        f"{API}/units/{cenario.unidade_a}/couriers",
        params={"include_inactive": True},
        headers=auth(cenario.manager),
    )
    assert (ativos.json(), todos.json()) == ([], [desativado.json()])
    # O aceite: dado pessoal não aparece em log, nem em DEBUG.
    for pessoal in ("Maria Souza", "Flores", "98888", "Portão", "João Pereira", "97777"):
        assert pessoal not in caplog.text


@pytest.mark.parametrize(
    ("caminho", "corpo", "id_"),
    [("couriers", _ENTREGADOR, "courier_id"), ("deliveries", _CLIENTE, "delivery_id")],
)
async def test_o_mesmo_envio_repetido_ao_mesmo_tempo_cria_um_so(
    client: AsyncClient, cenario: Cenario, caminho: str, corpo: dict[str, Any], id_: str
) -> None:
    enviado = {**corpo, "request_id": "6f1c1f0e-6a55-4d5c-9a53-0d8f6f1f2a11"}

    respostas = await asyncio.gather(*(_posta(client, cenario, caminho, enviado) for _ in range(6)))

    assert {r.status_code for r in respostas} == {HTTPStatus.CREATED}
    assert len({r.json()[id_] for r in respostas}) == 1


async def test_duas_mudancas_simultaneas_nao_se_atropelam(
    client: AsyncClient, cenario: Cenario
) -> None:
    entregador = await _entregador(client, cenario)
    entrega = await _entrega(client, cenario)

    saida, desistencia = await asyncio.gather(
        _posta(
            client,
            cenario,
            f"deliveries/{entrega}/dispatch",
            {"courier_id": entregador, "expected_version": 1},
        ),
        _posta(
            client,
            cenario,
            f"deliveries/{entrega}/failure",
            {"reason": "cancelled", "expected_version": 1},
        ),
    )

    venceu, perdeu = sorted((saida, desistencia), key=lambda r: r.status_code)
    assert (venceu.status_code, perdeu.status_code) == (HTTPStatus.OK, HTTPStatus.CONFLICT)
    assert perdeu.json()["code"] == "delivery_version_conflict"
    assert (await _lista(client, cenario, cenario.unidade_a))["deliveries"] == [venceu.json()]


async def test_as_recusas_de_negocio(client: AsyncClient, cenario: Cenario) -> None:
    entregador = await _entregador(client, cenario)
    entrega = await _entrega(client, cenario)
    rota = f"deliveries/{entrega}"
    saida = {"courier_id": entregador, "expected_version": 1}
    sem_sair = await _posta(client, cenario, f"{rota}/completion", {"expected_version": 1})
    sem_entregador = await _posta(
        client, cenario, f"{rota}/dispatch", {**saida, "courier_id": "nada"}
    )
    await client.put(
        f"{API}/units/{cenario.unidade_a}/couriers/{entregador}",
        json={**_ENTREGADOR, "active": False, "expected_version": 1},
        headers=auth(cenario.manager),
    )
    inativo = await _posta(client, cenario, f"{rota}/dispatch", saida)
    falha = await _posta(
        client, cenario, f"{rota}/failure", {"reason": "cancelled", "expected_version": 1}
    )
    assert falha.status_code == HTTPStatus.OK, falha.text
    encerrada = await _posta(
        client, cenario, f"{rota}/failure", {"reason": "other", "expected_version": 2}
    )
    correcao = await client.put(
        f"{API}/units/{cenario.unidade_a}/{rota}",
        json={**_CLIENTE, "expected_version": 2},
        headers=auth(cenario.manager),
    )
    valor = await _posta(client, cenario, "deliveries", {**_CLIENTE, "amount_due": "1.999"})
    de_outra_unidade = await client.post(
        f"{API}/units/{cenario.unidade_b}/{rota}/failure",
        json={"reason": "other", "expected_version": 2},
        headers=auth(cenario.owner),
    )

    assert [
        (r.status_code, r.json()["code"])
        for r in (
            sem_sair,
            sem_entregador,
            inativo,
            encerrada,
            correcao,
            valor,
            de_outra_unidade,
        )
    ] == [
        (409, "invalid_delivery_transition"),
        (404, "courier_not_found"),
        (409, "inactive_courier"),
        (409, "invalid_delivery_transition"),
        (409, "delivery_already_finished"),
        (422, "invalid_amount_due"),
        (404, "delivery_not_found"),
    ]


async def test_o_dia_e_o_do_fuso_da_unidade(client: AsyncClient, cenario: Cenario) -> None:
    """Entre UTC+14 e UTC-11 há 25 horas: "hoje" nunca é o mesmo dia nos dois."""
    entrega = await _entrega(client, cenario)
    dias = []
    for fuso in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
        troca = await client.patch(
            f"{API}/restaurants/{cenario.restaurante_id}/units/{cenario.unidade_a}",
            json={"timezone": fuso},
            headers=auth(cenario.owner),
        )
        assert troca.status_code == HTTPStatus.OK, troca.text
        hoje = await _lista(client, cenario, cenario.unidade_a)
        assert [e["delivery_id"] for e in hoje["deliveries"]] == [entrega]
        dias.append(hoje["day"])

    assert dias[0] > dias[1]


async def test_matriz_papel_por_rota(client: AsyncClient, cenario: Cenario) -> None:
    """Dono e gerente na unidade deles; RH, funcionário e admin sem acesso (ADR 12.2.0001)."""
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
        "gerente de outra": (
            await _conta(client, cenario, "manager", cenario.unidade_b),
            False,
        ),
        "rh": (await _conta(client, cenario, "hr", unidade), False),
        "funcionario": (await _conta(client, cenario, "employee", unidade), False),
        "admin": (admin, False),
        "admin como dono": (como_dono.json(), True),
    }

    for ator, (tokens, alcanca) in atores.items():
        base = f"{API}/units/{unidade}"
        entregador = await _entregador(client, cenario)
        entrega = f"{base}/deliveries/{await _entrega(client, cenario)}"
        cancelada = f"{base}/deliveries/{await _entrega(client, cenario)}"
        rotas: list[tuple[str, str, Any, HTTPStatus]] = [
            ("GET", f"{base}/couriers", None, HTTPStatus.OK),
            ("POST", f"{base}/couriers", _ENTREGADOR, HTTPStatus.CREATED),
            ("GET", f"{base}/deliveries", None, HTTPStatus.OK),
            ("POST", f"{base}/deliveries", _CLIENTE, HTTPStatus.CREATED),
            ("PUT", entrega, {**_CLIENTE, "expected_version": 1}, HTTPStatus.OK),
            (
                "POST",
                f"{entrega}/dispatch",
                {"courier_id": entregador, "expected_version": 2},
                HTTPStatus.OK,
            ),
            ("POST", f"{entrega}/completion", {"expected_version": 3}, HTTPStatus.OK),
            (
                "POST",
                f"{cancelada}/failure",
                {"reason": "cancelled", "expected_version": 1},
                HTTPStatus.OK,
            ),
            (
                "PUT",
                f"{base}/couriers/{entregador}",
                {**_ENTREGADOR, "active": False, "expected_version": 1},
                HTTPStatus.OK,
            ),
        ]
        for metodo, caminho, corpo, sucesso in rotas:
            resposta = await client.request(metodo, caminho, json=corpo, headers=auth(tokens))
            caso = f"{ator}: {metodo} {caminho} -> {resposta.status_code} {resposta.text}"
            assert resposta.status_code == (sucesso if alcanca else HTTPStatus.FORBIDDEN), caso
            if not alcanca:
                assert resposta.json() == _CORPO_403, caso


async def test_unidade_inexistente_e_403_como_a_alheia(
    client: AsyncClient, cenario: Cenario
) -> None:
    resposta = await client.get(f"{API}/units/nao-existe/deliveries", headers=auth(cenario.owner))

    assert (resposta.status_code, resposta.json()) == (HTTPStatus.FORBIDDEN, _CORPO_403)


async def test_rh_continua_criando_gerente(client: AsyncClient, cenario: Cenario) -> None:
    """`manage_deliveries` é do gerente e não do RH; a decisão da issue #269 segue valendo."""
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
