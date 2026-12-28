"""E2E do auto-preenchimento — gerar → revisar → aplicar, contra Postgres real (Stage 5.2).

O DoD do roadmap: a prévia mostra a proposta e as vagas descobertas, sem gravar; aplicar é
publicar as operações como vieram, sem aceite (ADR 5.2.0001). Os insumos vêm todos pela API:
a preferência de turno e a indisponibilidade de staff, e a escala da semana anterior.
"""

from http import HTTPStatus
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.e2e.features.scheduling.conftest import (
    SEGUNDA,
    Escala,
    criar_escala,
    criar_funcao,
)
from tests.e2e.features.staff.conftest import API, auth

pytestmark = pytest.mark.e2e

Json = dict[str, Any]

_SEGUNDA_ANTERIOR = "2029-12-31"
_SABADO_ANTERIOR = "2030-01-05"
_SABADO = "2030-01-12"
_CORPO_403 = {"detail": "acesso negado", "type": "forbidden"}


def _faixa(dia: str, das: int, ate: int, funcao: str, alvo: int) -> tuple[str, list[Json]]:
    """O id da demanda e as operações que abrem a faixa com ela."""
    faixa, demanda = str(uuid4()), str(uuid4())
    return demanda, [
        {
            "op": "enable_band",
            "band_id": faixa,
            "start": f"{dia}T{das:02}:00:00",
            "end": f"{dia}T{ate:02}:00:00",
        },
        {
            "op": "declare_demand",
            "demand_id": demanda,
            "band_id": faixa,
            "job_function_id": funcao,
            "quantity": alvo,
        },
    ]


async def _publicar(
    client: AsyncClient, h: dict[str, str], url: str, versao: int, operacoes: list[Json]
) -> Json:
    resposta = await client.post(
        f"{url}/publications",
        json={"expected_version": versao, "operations": operacoes},
        headers=h,
    )
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    return dict(resposta.json())


async def test_gerar_revisar_e_aplicar(client: AsyncClient, escala: Escala) -> None:
    gerente = auth(escala.base.manager)
    funcionarios = f"{API}/units/{escala.unidade}/employees"
    # Ana prefere a noite; Bruno não pode na segunda. Na semana anterior, Ana fez o sábado.
    preferencia = await client.put(
        f"{funcionarios}/{escala.ana_id}/shift-preference",
        json={"shift_preference": ["night"]},
        headers=gerente,
    )
    assert preferencia.status_code == HTTPStatus.OK, preferencia.text
    folga = await client.post(
        f"{funcionarios}/{escala.bruno_id}/unavailabilities",
        json={"start": f"{SEGUNDA}T00:00:00", "end": f"{SEGUNDA}T23:59:00"},
        headers=gerente,
    )
    assert folga.is_success, folga.text
    barman = await criar_funcao(client, gerente, [escala.unidade], "Barman")

    passada = await criar_escala(client, gerente, escala.unidade, _SEGUNDA_ANTERIOR)
    demanda, abre = _faixa(_SABADO_ANTERIOR, 18, 23, escala.funcao, 1)
    await _publicar(
        client,
        gerente,
        f"{API}/units/{escala.unidade}/schedules/{passada}",
        1,
        [
            *abre,
            {
                "op": "assign_employee",
                "assignment_id": str(uuid4()),
                "demand_id": demanda,
                "employee_id": escala.ana_id,
            },
        ],
    )

    sid = await criar_escala(client, gerente, escala.unidade)
    url = f"{API}/units/{escala.unidade}/schedules/{sid}"
    segunda, abre_segunda = _faixa(SEGUNDA, 18, 23, escala.funcao, 2)
    almoco, abre_almoco = _faixa(_SABADO, 11, 15, escala.funcao, 1)
    bar, abre_bar = _faixa(SEGUNDA, 11, 15, barman, 1)
    montada = await _publicar(client, gerente, url, 1, [*abre_segunda, *abre_almoco, *abre_bar])
    versao = montada["summary"]["version"]

    # Gerar.
    resposta = await client.post(
        f"{url}/autofill-preview", json={"expected_version": versao}, headers=gerente
    )
    assert resposta.status_code == HTTPStatus.OK, resposta.text
    previa = resposta.json()
    assert {(o["demand_id"], o["employee_id"]) for o in previa["operations"]} == {
        (segunda, escala.ana_id),
        (almoco, escala.bruno_id),  # não contraria a preferência dele e o rodízio o favorece
    }
    assert {u["demand_id"]: (u["missing"], u["reason"]) for u in previa["unfilled"]} == {
        segunda: (1, "holders_impeded"),
        bar: (1, "no_active_holder"),
    }
    (impedido,) = next(u for u in previa["unfilled"] if u["demand_id"] == segunda)["impediments"]
    assert impedido == {
        "employee_id": escala.bruno_id,
        "already_in_band": False,
        "policies": ["unavailability"],
    }
    assert [
        (f["display_name"], f["proposed_minutes"], f["contracted_minutes"], f["weekend_shifts"])
        for f in previa["fairness"]
    ] == [("Ana", 300, None, 0), ("Bruno", 240, None, 1)]

    # Revisar: nada foi gravado.
    lida = await client.get(url, headers=gerente)
    assert lida.json() == montada

    # Aplicar: as operações como vieram, sem aceite.
    aplicada = await _publicar(client, gerente, url, versao, previa["operations"])
    assert aplicada["summary"]["version"] == versao + len(previa["operations"])
    assert {
        (d["demand_id"], a["employee_id"])
        for f in aplicada["bands"]
        for d in f["demands"]
        for a in d["assignments"]
    } == {(segunda, escala.ana_id), (almoco, escala.bruno_id)}

    # A versão usada na prévia venceu.
    vencida = await client.post(
        f"{url}/autofill-preview", json={"expected_version": versao}, headers=gerente
    )
    assert vencida.status_code == HTTPStatus.CONFLICT
    assert vencida.json()["code"] == "schedule_version_conflict"


async def test_a_escala_de_outra_unidade_nao_se_distingue_da_que_nao_existe(
    client: AsyncClient, escala: Escala
) -> None:
    """O dono alcança as duas unidades; a escala da A, pedida pela B, é a mesma 404 da ausente.
    O gerente de A e B não ganha nada sondando uma unidade que não existe: 403 constante."""
    dono = auth(escala.base.owner)
    sid = await criar_escala(client, dono, escala.unidade)
    corpos = []
    for pedida in (sid, str(uuid4())):
        resposta = await client.post(
            f"{API}/units/{escala.base.unidade_b}/schedules/{pedida}/autofill-preview",
            json={"expected_version": 1},
            headers=dono,
        )
        assert resposta.status_code == HTTPStatus.NOT_FOUND, resposta.text
        corpos.append(resposta.text.replace(pedida, "<id>"))
    assert corpos[0] == corpos[1]

    for unidade in (escala.unidade, str(uuid4())):
        negada = await client.post(
            f"{API}/units/{unidade}/schedules/{sid}/autofill-preview",
            json={"expected_version": 1},
            headers=auth(escala.caio),
        )
        assert negada.status_code == HTTPStatus.FORBIDDEN
        assert negada.json() == _CORPO_403
