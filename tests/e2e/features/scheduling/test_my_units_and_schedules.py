"""O critério de aceite da issue #258, só pela API, contra Postgres real.

"Um funcionário com registros em duas unidades consegue, só pela API, listar as próprias
unidades e ler os próprios turnos de cada uma, sem ver turno de outro registro."

Dani é uma conta `employee` membro das unidades A e B, vinculada (R18) a um registro em
cada uma. As duas escalas são publicadas com Dani **e** outra pessoa no mesmo turno: em A,
a Ana (que tem login); em B, o Edu (sem login). Dani descobre as unidades em `GET /me` e
lê "minha escala" em cada uma — só o turno do próprio registro daquela unidade.
"""

from http import HTTPStatus

import pytest
from httpx import AsyncClient

from tests.e2e.features.scheduling.conftest import (
    API,
    DOMINGO,
    SEGUNDA,
    SENHA_PADRAO,
    Escala,
    auth,
    criar_escala,
    criar_funcao,
    criar_funcionario,
    fazer_login,
)

pytestmark = pytest.mark.e2e


def _lote(sufixo: str, funcao: str, pessoas: list[str]) -> list[dict[str, object]]:
    """Faixa de segunda 10h-16h, demanda para todas as pessoas e uma alocação de cada."""
    faixa = f"{sufixo}1111111-1111-4111-8111-111111111111"
    demanda = f"{sufixo}2222222-2222-4222-8222-222222222222"
    return [
        {
            "op": "enable_band",
            "band_id": faixa,
            "start": f"{SEGUNDA}T10:00:00",
            "end": f"{SEGUNDA}T16:00:00",
        },
        {
            "op": "declare_demand",
            "demand_id": demanda,
            "band_id": faixa,
            "job_function_id": funcao,
            "quantity": len(pessoas),
        },
        *(
            {
                "op": "assign_employee",
                "assignment_id": f"{sufixo}333333{i}-3333-4333-8333-333333333333",
                "demand_id": demanda,
                "employee_id": pessoa,
            }
            for i, pessoa in enumerate(pessoas)
        ),
    ]


async def _publicar(
    client: AsyncClient, gerente: dict[str, str], unidade: str, lote: list[dict[str, object]]
) -> None:
    """Publica o lote; se o servidor pedir aceite de aviso, aceita e publica de novo."""
    sid = await criar_escala(client, gerente, unidade)
    url = f"{API}/units/{unidade}/schedules/{sid}/publications"
    corpo: dict[str, object] = {"expected_version": 1, "operations": lote}
    resposta = await client.post(url, json=corpo, headers=gerente)
    if resposta.status_code == HTTPStatus.UNPROCESSABLE_ENTITY:
        corpo["acknowledgements"] = [
            {"key": v["key"], "observed": v["observed"], "limit": v["limit"]}
            for v in resposta.json()["violations"]
        ]
        resposta = await client.post(url, json=corpo, headers=gerente)
    assert resposta.status_code == HTTPStatus.OK, resposta.text


async def _minha_escala(client: AsyncClient, unidade: str, tokens: dict) -> list[dict]:
    resposta = await client.get(
        f"{API}/units/{unidade}/my-schedule",
        params={"first_day": SEGUNDA, "last_day": DOMINGO},
        headers=auth(tokens),
    )
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return list(resposta.json()["shifts"])


async def test_funcionario_de_duas_unidades_lista_as_unidades_e_le_so_os_proprios_turnos(
    client: AsyncClient, escala: Escala
) -> None:
    base = escala.base
    gerente = auth(base.manager)
    a, b = base.unidade_a, base.unidade_b

    # Uma terceira unidade do mesmo restaurante, sem vínculo de Dani: um `GET /me` que
    # listasse o tenant inteiro, e não as unidades do login, reprova abaixo.
    terceira = await client.post(
        f"{API}/restaurants/{base.restaurante_id}/units",
        json={"name": "Filial Serra"},
        headers=auth(base.owner),
    )
    assert terceira.status_code == HTTPStatus.CREATED, terceira.text

    # A conta de Dani, membro de A e B, criada pelo dono; um registro em cada unidade.
    conta = await client.post(
        f"{API}/users",
        json={
            "email": "dani@cantina.com",
            "password": SENHA_PADRAO,
            "role": "employee",
            "unit_ids": [a, b],
        },
        headers=auth(base.owner),
    )
    assert conta.status_code == HTTPStatus.CREATED, conta.text
    funcao_b = await criar_funcao(client, gerente, [b], "Chapeiro")
    dani_a = await criar_funcionario(client, gerente, a, "Dani", escala.funcao)
    dani_b = await criar_funcionario(client, gerente, b, "Dani", funcao_b)
    edu_b = await criar_funcionario(client, gerente, b, "Edu", funcao_b)
    for unidade, registro in ((a, dani_a), (b, dani_b)):
        vinculo = await client.post(
            f"{API}/units/{unidade}/employees/{registro}/login-link",
            json={"email": "dani@cantina.com"},
            headers=gerente,
        )
        assert vinculo.status_code == HTTPStatus.OK, vinculo.text

    # Duas escalas, cada uma com Dani e outra pessoa no mesmo turno.
    await _publicar(client, gerente, a, _lote("a", escala.funcao, [dani_a, escala.ana_id]))
    await _publicar(client, gerente, b, _lote("b", funcao_b, [edu_b, dani_b]))

    dani = await fazer_login(client, "dani@cantina.com")

    # Só pela API: as unidades vêm de `GET /me`.
    me = await client.get(f"{API}/me", headers=auth(dani))
    assert me.status_code == HTTPStatus.OK, me.text
    unidades = [u["id"] for u in me.json()["units"]]
    assert sorted(unidades) == sorted([a, b])
    assert terceira.json()["id"] not in unidades

    # E em cada uma, só o turno do próprio registro daquela unidade.
    proprio = {a: dani_a, b: dani_b}
    for unidade in unidades:
        turnos = await _minha_escala(client, unidade, dani)
        assert [t["employee_id"] for t in turnos] == [proprio[unidade]]
        assert (turnos[0]["start"], turnos[0]["end"]) == (
            f"{SEGUNDA}T10:00:00",
            f"{SEGUNDA}T16:00:00",
        )

    # Quem divide o turno com Dani continua vendo só o próprio.
    assert [t["employee_id"] for t in await _minha_escala(client, a, escala.ana)] == [escala.ana_id]
